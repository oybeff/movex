"""
Админ-бот в Telegram (Шерзодбек 16.12.2026: «nechta mijoz ro'yxatdan
o'tganini bot orqali ko'rib, hujjatlarni ham bot orqali tasdiqlash —
ofis va operator olguncha»).

Свой бот @movexgo_bot (TELEGRAM_ADMIN_BOT_TOKEN; пусто — тот же
TELEGRAM_BOT_TOKEN, что пишет уведомления в группу). Отвечает ТОЛЬКО людям из TELEGRAM_ADMINS («tg_id:user_id,…»: Telegram ID
→ id админа в users, от его имени пишется admin_actions). Остальным —
«ruxsat yo'q» и их ID, чтобы было что вписать.

Обновления приходят вебхуком `/telegram/admin-webhook` с секретом в
заголовке X-Telegram-Bot-Api-Secret-Token (`webhook_secret()`); без
TELEGRAM_ADMINS адреса нет вовсе (404). Поллинга нет: два воркера
читали бы одни и те же обновления.

Что умеет:
* «📊 Statistika» — регистрации (сегодня / 7 дней / всего) по ролям,
  водители на проверке и одобренные, заказы за сегодня.
* «📄 Hujjatlar» — водители с документами «pending», самые старые
  сверху. Карточка: фото документов альбомом + кнопки «Tasdiqlash»
  (все ждущие документы), «Rad etish» (один документ или все → причина
  из того же списка, что в drivers.php).

Решение проходит через `driver_service.review` — уведомление водителю,
подарок и билет акции работают так же, как из панели. Срок прав и
техпаспорта бот не спрашивает: его ставят в панели (drivers.php).
"""
import hashlib
import json
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

import requests
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.admin_action import AdminAction
from app.models.driver_document import DriverDocument
from app.models.user import User
from app.services import driver_service

logger = logging.getLogger(__name__)

#: Тот же список, что REJECT_REASONS в admin/drivers.php.
REJECT_REASONS = {
    "blurry": "Rasm xira — o'qib bo'lmaydi",
    "cropped": "Hujjat to'liq ko'rinmaydi (cheti kesilgan)",
    "wrong": "Boshqa hujjat yuklangan",
    "expired": "Hujjat muddati o'tgan",
    "mismatch": "Ma'lumot mos emas (ism yoki raqam)",
    "plate": "Davlat raqami ko'rinmaydi",
    "glare": "Yaltirash / soya ma'lumotni yopgan",
}

DOC_NAMES = {
    "id_front": "Pasport (old)", "id_back": "Pasport (orqa)",
    "license_front": "Prava (old)", "license_back": "Prava (orqa)",
    "tech_front": "Texpasport (old)", "tech_back": "Texpasport (orqa)",
    "car_front": "Mashina (old)", "car_back": "Mashina (orqa)",
    "car_left": "Mashina (chap)", "car_right": "Mashina (o'ng)",
    "passport": "Pasport", "driver_license": "Prava", "tech_passport": "Texpasport",
    "equipment_photo": "Texnika rasmi", "insurance": "Sug'urta",
}

BTN_STATS = "📊 Statistika"
BTN_DOCS = "📄 Hujjatlar"
KEYBOARD = {"keyboard": [[{"text": BTN_STATS}, {"text": BTN_DOCS}]], "resize_keyboard": True}


# ---------------------------------------------------------------- настройка

def admins() -> dict[int, int]:
    """TELEGRAM_ADMINS «tg_id:user_id,…» → {tg_id: user_id}."""
    out: dict[int, int] = {}
    for part in (settings.TELEGRAM_ADMINS or "").split(","):
        part = part.strip()
        if not part or ":" not in part:
            continue
        tg, uid = part.split(":", 1)
        try:
            out[int(tg)] = int(uid)
        except ValueError:
            logger.warning("TELEGRAM_ADMINS: noto'g'ri qism %r", part)
    return out


def _token() -> str:
    return settings.TELEGRAM_ADMIN_BOT_TOKEN or settings.TELEGRAM_BOT_TOKEN


def enabled() -> bool:
    return bool(_token() and admins() and settings.ADMIN_INTERNAL_SECRET)


def webhook_secret() -> str:
    """Секрет вебхука — из ADMIN_INTERNAL_SECRET, отдельной настройки не нужно."""
    return hashlib.sha256(f"tg-admin:{settings.ADMIN_INTERNAL_SECRET}".encode()).hexdigest()[:48]


# ---------------------------------------------------------------- Telegram API

def _api(method: str, data: Optional[dict] = None, files=None) -> Optional[dict]:
    url = f"https://api.telegram.org/bot{_token()}/{method}"
    try:
        if files:
            r = requests.post(url, data=data, files=files, timeout=30)
        else:
            r = requests.post(url, json=data or {}, timeout=15)
        body = r.json()
        if not body.get("ok"):
            logger.warning("Telegram %s: %s", method, body.get("description"))
        return body
    except Exception as e:  # сеть — бот просто промолчит, вебхук не падает
        logger.warning("Telegram %s xato: %s", method, e)
        return None


_username: Optional[str] = None


def bot_username() -> Optional[str]:
    global _username
    if _username is None and enabled():
        _username = ((_api("getMe") or {}).get("result") or {}).get("username")
    return _username


def chat_member(channel: str, tg_user_id: int) -> Optional[bool]:
    """A'zomi. None — bilib bo'lmadi (bot kanalda admin emas yoki tarmoq yo'q)."""
    r = _api("getChatMember", {"chat_id": channel, "user_id": tg_user_id})
    if not r or not r.get("ok"):
        # Kanalda hech qachon bo'lmagan odam — Telegram xato qaytaradi
        d = ((r or {}).get("description") or "").lower()
        return False if "user not found" in d or "participant_id_invalid" in d else None
    m = r["result"]
    return m.get("status") in ("creator", "administrator", "member") or (
        m.get("status") == "restricted" and bool(m.get("is_member")))


def _send(chat_id: int, text_: str, markup: Optional[dict] = None) -> None:
    data = {"chat_id": chat_id, "text": text_, "parse_mode": "HTML", "disable_web_page_preview": True}
    if markup is not None:
        data["reply_markup"] = markup
    _api("sendMessage", data)


def _edit(chat_id: int, message_id: int, text_: str, markup: Optional[dict] = None) -> None:
    data = {"chat_id": chat_id, "message_id": message_id, "text": text_, "parse_mode": "HTML"}
    if markup is not None:
        data["reply_markup"] = markup
    _api("editMessageText", data)


def _esc(s) -> str:
    return (str(s or "")).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ---------------------------------------------------------------- данные

def stats_text(db: Session) -> str:
    row = db.execute(text(
        """
        SELECT
          COUNT(*) FILTER (WHERE role = 'client') AS clients,
          COUNT(*) FILTER (WHERE role = 'owner') AS owners,
          COUNT(*) FILTER (WHERE role = 'client' AND created_at >= CURRENT_DATE) AS clients_today,
          COUNT(*) FILTER (WHERE role = 'owner' AND created_at >= CURRENT_DATE) AS owners_today,
          COUNT(*) FILTER (WHERE role = 'client' AND created_at >= CURRENT_DATE - INTERVAL '6 days') AS clients_7,
          COUNT(*) FILTER (WHERE role = 'owner' AND created_at >= CURRENT_DATE - INTERVAL '6 days') AS owners_7
        FROM users
        WHERE phone NOT LIKE 'deleted-%'
        """
    )).mappings().first()
    pending = db.execute(text(
        "SELECT COUNT(DISTINCT user_id) FROM driver_documents WHERE status = 'pending'"
    )).scalar() or 0
    orders_today = db.execute(text(
        """
        SELECT (SELECT COUNT(*) FROM orders WHERE created_at >= CURRENT_DATE)
             + (SELECT COUNT(*) FROM freight_orders WHERE created_at >= CURRENT_DATE)
             + (SELECT COUNT(*) FROM material_orders WHERE created_at >= CURRENT_DATE)
        """
    )).scalar() or 0
    approved = 0
    owner_ids = [r[0] for r in db.execute(text(
        "SELECT DISTINCT user_id FROM driver_documents"
    )).all()]
    for uid in owner_ids:
        if driver_service.status_of(driver_service.documents(db, uid)) == "approved":
            approved += 1
    return (
        "<b>📊 MoveX GO — statistika</b>\n\n"
        f"<b>Mijozlar:</b> {row['clients']}  (bugun +{row['clients_today']}, 7 kun +{row['clients_7']})\n"
        f"<b>Haydovchilar:</b> {row['owners']}  (bugun +{row['owners_today']}, 7 kun +{row['owners_7']})\n\n"
        f"✅ Hujjatlari tasdiqlangan: {approved}\n"
        f"⏳ Tekshiruvda: {pending}\n\n"
        f"🧾 Bugungi buyurtmalar: {orders_today}"
    )


def _pending_drivers(db: Session, limit: int = 10) -> list[dict]:
    return [dict(r) for r in db.execute(text(
        """
        SELECT u.id, u.full_name, u.phone, COUNT(d.id) AS n, MIN(d.updated_at) AS since
          FROM driver_documents d JOIN users u ON u.id = d.user_id
         WHERE d.status = 'pending' AND COALESCE(u.is_blocked, false) = false
         GROUP BY u.id, u.full_name, u.phone
         ORDER BY MIN(d.updated_at)
         LIMIT :lim
        """
    ), {"lim": limit}).mappings().all()]


def _pending_docs(db: Session, user_id: int) -> list[DriverDocument]:
    return (
        db.query(DriverDocument)
        .filter(DriverDocument.user_id == user_id, DriverDocument.status == "pending")
        .order_by(DriverDocument.id)
        .all()
    )


def _age(dt) -> str:
    if dt is None:
        return ""
    mins = int((datetime.now(timezone.utc) - dt).total_seconds() // 60)
    if mins < 60:
        return f"{mins} daq"
    if mins < 60 * 48:
        return f"{mins // 60} soat"
    return f"{mins // 1440} kun"


# ---------------------------------------------------------------- экраны

def show_queue(db: Session, chat_id: int, message_id: Optional[int] = None) -> None:
    rows = _pending_drivers(db)
    if not rows:
        body = "📄 Tekshiruvda hujjat yo'q ✅"
        (_edit(chat_id, message_id, body) if message_id else _send(chat_id, body))
        return
    buttons = [
        [{"text": f"{r['full_name'] or 'Ismsiz'} · {r['n']} ta · {_age(r['since'])}", "callback_data": f"dv:{r['id']}"}]
        for r in rows
    ]
    body = f"<b>📄 Tekshiruvdagi haydovchilar</b> ({len(rows)})\nEng eskisi tepada."
    markup = {"inline_keyboard": buttons}
    (_edit(chat_id, message_id, body, markup) if message_id else _send(chat_id, body, markup))


def show_driver(db: Session, chat_id: int, user_id: int) -> None:
    user = db.query(User).filter(User.id == user_id).first()
    docs = _pending_docs(db, user_id)
    if user is None or not docs:
        _send(chat_id, "Bu haydovchida tekshiriladigan hujjat qolmadi.")
        return
    # Фото — альбомами по 10 (лимит Telegram), файлы из private_media
    media, files = [], {}
    for d in docs:
        path = driver_service._path(d.file_name)
        if not os.path.isfile(path):
            continue
        key = f"f{d.id}"
        files[key] = open(path, "rb")
        media.append({"type": "photo", "media": f"attach://{key}", "caption": DOC_NAMES.get(d.kind, d.kind)})
    try:
        for i in range(0, len(media), 10):
            chunk = media[i:i + 10]
            names = {m["media"][9:] for m in chunk}
            _api(
                "sendMediaGroup",
                {"chat_id": chat_id, "media": json.dumps(chunk)},
                files={k: v for k, v in files.items() if k in names},
            )
    finally:
        for f in files.values():
            f.close()
    lines = "\n".join(f"• {DOC_NAMES.get(d.kind, d.kind)}" for d in docs)
    phone = user.phone or ""
    body = (
        f"<b>{_esc(user.full_name) or 'Ismsiz'}</b>\n"
        f"📞 +{_esc(phone)}\n"
        f"🆔 {user.id}\n\n"
        f"Tekshiruvda ({len(docs)}):\n{lines}\n\n"
        "<i>Prava/texpasport muddatini panelda (Hujjatlar) kiritish mumkin.</i>"
    )
    _send(chat_id, body, {"inline_keyboard": [
        [{"text": "✅ Hammasini tasdiqlash", "callback_data": f"ok:{user_id}"}],
        [{"text": "❌ Rad etish", "callback_data": f"rj:{user_id}"}],
        [{"text": "⬅️ Ro'yxat", "callback_data": "q"}],
    ]})


def _reject_pick_doc(db: Session, chat_id: int, message_id: int, user_id: int) -> None:
    docs = _pending_docs(db, user_id)
    rows = [[{"text": DOC_NAMES.get(d.kind, d.kind), "callback_data": f"rd:{d.id}"}] for d in docs]
    rows.append([{"text": "Hammasi", "callback_data": f"ra:{user_id}"}])
    rows.append([{"text": "⬅️ Orqaga", "callback_data": f"dv:{user_id}"}])
    _edit(chat_id, message_id, "Qaysi hujjat rad etilsin?", {"inline_keyboard": rows})


def _reject_pick_reason(chat_id: int, message_id: int, target: str) -> None:
    rows = [[{"text": v, "callback_data": f"rx:{target}:{k}"}] for k, v in REJECT_REASONS.items()]
    _edit(chat_id, message_id, "Sababni tanlang (haydovchi shu matnni ko'radi):", {"inline_keyboard": rows})


# ---------------------------------------------------------------- действия

def _log(db: Session, admin_id: int, action: str, user_id: int, payload: dict) -> None:
    db.add(AdminAction(admin_id=admin_id, action=action, entity="driver", entity_id=user_id,
                       payload=payload, user_agent="telegram-bot"))
    db.commit()


def approve_all(db: Session, admin_id: int, user_id: int) -> int:
    n = 0
    for d in _pending_docs(db, user_id):
        driver_service.review(db, d.id, True, admin_id=admin_id)
        n += 1
    if n:
        _log(db, admin_id, "doc_review_bot", user_id, {"approve": True, "count": n})
    return n


def reject(db: Session, admin_id: int, target: str, reason_key: str) -> tuple[int, int]:
    """target: «d<doc_id>» или «u<user_id>» (все ждущие). → (user_id, сколько)."""
    reason = REJECT_REASONS[reason_key]
    if target.startswith("d"):
        doc = db.query(DriverDocument).filter(DriverDocument.id == int(target[1:])).first()
        if doc is None or doc.status != "pending":
            return (doc.user_id if doc else 0, 0)
        docs = [doc]
    else:
        docs = _pending_docs(db, int(target[1:]))
    if not docs:
        return (0, 0)
    user_id = docs[0].user_id
    for d in docs:
        driver_service.review(db, d.id, False, reason=reason, admin_id=admin_id)
    _log(db, admin_id, "doc_review_bot", user_id, {"approve": False, "count": len(docs), "reason": reason})
    return (user_id, len(docs))


# ---------------------------------------------------------------- вход

def handle_update(db: Session, update: dict) -> None:
    mapping = admins()
    if "callback_query" in update:
        cq = update["callback_query"]
        tg_id = cq.get("from", {}).get("id")
        msg = cq.get("message") or {}
        chat_id = msg.get("chat", {}).get("id")
        message_id = msg.get("message_id")
        if tg_id not in mapping or chat_id is None:
            _api("answerCallbackQuery", {"callback_query_id": cq["id"], "text": "Ruxsat yo'q"})
            return
        _api("answerCallbackQuery", {"callback_query_id": cq["id"]})
        _on_callback(db, mapping[tg_id], chat_id, message_id, cq.get("data") or "")
        return

    msg = update.get("message")
    if not msg:
        return
    chat = msg.get("chat", {})
    tg_id = msg.get("from", {}).get("id")
    if chat.get("type") != "private":
        return  # в группе бот только пишет уведомления
    start = (msg.get("text") or "").strip()
    if start.startswith("/start go_"):
        # Go bonus: haydovchi yoki mijoz Telegram'ini ilovaga ulaydi
        from app.services import go_service
        _send(chat["id"], _esc(go_service.telegram_bind(db, start[len("/start go_"):], tg_id)))
        return
    if tg_id not in mapping:
        _blogger_message(db, chat["id"], (msg.get("text") or "").strip())
        return
    t = (msg.get("text") or "").strip()
    if t == BTN_STATS or t.startswith("/stat"):
        _send(chat["id"], stats_text(db), KEYBOARD)
    elif t == BTN_DOCS or t.startswith("/doc") or t.startswith("/hujjat"):
        show_queue(db, chat["id"])
    else:
        _send(chat["id"], "Assalomu alaykum! Kerakli bo'limni tanlang 👇", KEYBOARD)


# ---------------------------------------------------------------- blogerlar

BLOGGER_KB = {"keyboard": [[{"text": "📈 Statistikam"}]], "resize_keyboard": True}


def _money(v) -> str:
    return f"{int(v):,}".replace(",", " ")


def blogger_stats_text(db: Session, blogger) -> str:
    from app.services import promo_code_service

    st = promo_code_service.blogger_stats(db, blogger)
    lines = [f"<b>📈 {_esc(st['blogger'])} — promokodlar</b>\n"]
    if not st["codes"]:
        lines.append("Hali promokod biriktirilmagan.")
    for c in st["codes"]:
        off = "" if c["active"] else " (o'chiq)"
        lines.append(
            f"<b>{_esc(c['code'])}</b>{off} — bonus {_money(c['bonus'])} so'm\n"
            f"   👤 Foydalandi: {c['users']}   🛒 Buyurtma qilgan: {c['ordered']}\n"
            f"   🧾 Buyurtmalar: {c['orders']} ta, {_money(c['revenue'])} so'm")
    t = st["total"]
    if len(st["codes"]) > 1:
        lines.append(f"\n<b>Jami:</b> {t['users']} odam, {t['ordered']} buyurtma qilgan, "
                     f"{t['orders']} buyurtma ({_money(t['revenue'])} so'm)")
    return "\n".join(lines)


def _blogger_message(db: Session, chat_id: int, t: str) -> None:
    """Admin bo'lmaganlar: bloger 6 xonali kod bilan ulanadi va o'z statistikasini ko'radi."""
    from app.models.promo import Blogger
    from app.services import promo_code_service

    b = db.query(Blogger).filter(Blogger.tg_chat_id == chat_id, Blogger.is_active.is_(True)).first()
    if b is None:
        nb = promo_code_service.blogger_by_access_code(db, t)
        if nb is None:
            _send(chat_id, "Assalomu alaykum! Bu MoveX GO boti.\n"
                           "Bloger bo'lsangiz, admin bergan <b>6 xonali kodni</b> yuboring — "
                           "promokodlaringiz statistikasini shu yerda ko'rasiz.")
            return
        db.query(Blogger).filter(Blogger.tg_chat_id == chat_id).update({"tg_chat_id": None})
        nb.tg_chat_id = chat_id
        db.commit()
        _send(chat_id, f"✅ Ulandingiz, {_esc(nb.name)}!", BLOGGER_KB)
        _send(chat_id, blogger_stats_text(db, nb), BLOGGER_KB)
        return
    _send(chat_id, blogger_stats_text(db, b), BLOGGER_KB)


def _on_callback(db: Session, admin_id: int, chat_id: int, message_id: int, data: str) -> None:
    try:
        if data == "q":
            show_queue(db, chat_id)
        elif data.startswith("dv:"):
            show_driver(db, chat_id, int(data[3:]))
        elif data.startswith("ok:"):
            uid = int(data[3:])
            n = approve_all(db, admin_id, uid)
            _edit(chat_id, message_id, f"✅ Tasdiqlandi: {n} ta hujjat (haydovchi #{uid})." if n
                  else "Bu haydovchida tekshiriladigan hujjat qolmadi.")
            show_queue(db, chat_id)
        elif data.startswith("rj:"):
            _reject_pick_doc(db, chat_id, message_id, int(data[3:]))
        elif data.startswith("rd:"):
            _reject_pick_reason(chat_id, message_id, f"d{int(data[3:])}")
        elif data.startswith("ra:"):
            _reject_pick_reason(chat_id, message_id, f"u{int(data[3:])}")
        elif data.startswith("rx:"):
            _, target, key = data.split(":", 2)
            if key not in REJECT_REASONS:
                return
            uid, n = reject(db, admin_id, target, key)
            _edit(chat_id, message_id, f"❌ Rad etildi: {n} ta hujjat — «{REJECT_REASONS[key]}»." if n
                  else "Hujjat allaqachon ko'rib chiqilgan.")
            if uid and _pending_docs(db, uid):
                show_driver(db, chat_id, uid)
            else:
                show_queue(db, chat_id)
    except Exception as e:
        db.rollback()
        logger.exception("telegram admin bot: %s", data)
        detail = getattr(e, "detail", None) or "Xatolik yuz berdi"
        _send(chat_id, f"⚠️ {_esc(detail)}")


def notify_new_documents(db: Session, user: User) -> None:
    """Водитель отправил документы — адмнам в личку (если бот включён)."""
    if not enabled():
        return
    body = (f"🆕 <b>{_esc(user.full_name) or 'Haydovchi'}</b> hujjat yukladi.\n"
            "Ko'rish: «📄 Hujjatlar»")
    markup = {"inline_keyboard": [[{"text": "Ko'rish", "callback_data": f"dv:{user.id}"}]]}
    for tg_id in admins():
        _send(tg_id, body, markup)


def set_webhook(base_url: str) -> Optional[dict]:
    """Один раз после выката: scripts/telegram_admin_webhook.py."""
    res = _api("setWebhook", {
        "url": base_url.rstrip("/") + "/telegram/admin-webhook",
        "secret_token": webhook_secret(),
        "allowed_updates": ["message", "callback_query"],
        "drop_pending_updates": True,
    })
    _api("setMyCommands", {"commands": [
        {"command": "stat", "description": "Statistika"},
        {"command": "hujjat", "description": "Tekshiruvdagi hujjatlar"},
    ]})
    return res
