"""
Go bonus: ball, vazifalar, sovg'alar, reyting (ТЗ Шерзодбека 31.12.2026).

Три правила, на которых всё держится:
  * Go начисляет ТОЛЬКО сервер, и каждое движение — строка go_transactions.
    UNIQUE(user, reason, ref_key) не даёт начислить за одно событие дважды,
    сколько бы раз и откуда ни вызвали.
  * Списание — под FOR UPDATE: balance → gift, всегда в этом порядке.
  * Приглашение даёт Go после РЕГИСТРАЦИИ приглашённого, не за кнопку.

Начисления за события (заказ, документы, регистрация) делает sync(): его
зовёт экран Go и раз в минуту фоновая задача. Поэтому в коде заказов нет ни
строчки про Go — бонус не может сломать завершение заказа.
"""
import logging
import re
import secrets
import threading
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Callable, Dict, Iterable, List, Optional, Set
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import func, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models.admin_action import AdminAction
from app.models.app_settings import AppSettings
from app.models.go import (
    Gift, GiftRedemption, GoBalance, GoDevice, GoHeadStart, GoMonth, GoMonthResult, GoOnlineDay, GoPerk,
    GoSubmission, GoTask, GoTransaction,
)
from app.models.user import User

logger = logging.getLogger(__name__)

TZ = ZoneInfo("Asia/Tashkent")
AUDIENCE = {"client": "client", "owner": "driver"}
CATEGORIES = ("free", "fuel", "paynet", "clothes", "priority", "other")
#: Сколько секунд заказ видят только водители с приоритетом
HEAD_START_SEC = 15
#: Сигнал «онлайн» приходит раз в 10 с; дыра длиннее — человек был офлайн
ONLINE_GAP_SEC = 90
#: Не входят в рейтинг: возврат, ручное начисление, приз за прошлый месяц
NOT_EARNED = ("redeem", "refund", "admin", "prize")

#: Выполненные заказы водителя: (uid, at)
DONE_ORDERS = """
    SELECT e.owner_id AS uid, COALESCE(o.finished_at, o.updated_at, o.created_at) AS at
      FROM orders o JOIN equipment e ON e.id = o.equipment_id WHERE o.status = 'completed'
    UNION ALL
    SELECT driver_id, COALESCE(updated_at, created_at) FROM material_orders
     WHERE status = 'delivered' AND driver_id IS NOT NULL
    UNION ALL
    SELECT driver_id, COALESCE(finished_at, created_at) FROM freight_orders
     WHERE status = 'done' AND driver_id IS NOT NULL
"""
LIVE_USER = "NOT u.is_blocked AND u.phone NOT LIKE 'deleted-%'"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def today() -> date:
    return datetime.now(TZ).date()


def month_start(d: Optional[date] = None) -> date:
    return (d or today()).replace(day=1)


def _next_month(m: date) -> date:
    return (m + timedelta(days=32)).replace(day=1)


def _bounds(m: date):
    """Границы месяца по Ташкенту."""
    n = _next_month(m)
    return datetime(m.year, m.month, 1, tzinfo=TZ), datetime(n.year, n.month, 1, tzinfo=TZ)


# ------------------------------------------------------------- настройки

def setting(db: Session, key: str, default: str = "") -> str:
    row = db.query(AppSettings.value).filter(AppSettings.key == key).first()
    return default if row is None or row[0] is None else str(row[0])


def _int(db: Session, key: str, default: int) -> int:
    try:
        return max(0, int(Decimal(setting(db, key, str(default)))))
    except (ArithmeticError, ValueError):
        return default


def enabled(db: Session) -> bool:
    return setting(db, "go_enabled", "1") == "1"


def regions(db: Session) -> List[str]:
    return [r.strip() for r in re.split(r"[,\n]", setting(db, "go_regions")) if r.strip()]


def audience_of(user: User) -> str:
    aud = AUDIENCE.get(user.role)
    if aud is None:
        raise HTTPException(403, "Go faqat mijoz va haydovchilar uchun")
    return aud


def _require_enabled(db: Session) -> None:
    if not enabled(db):
        raise HTTPException(403, "Go bonus hozircha o'chirilgan")


# ---------------------------------------------------------------- баланс

def _wallet(db: Session, user_id: int, lock: bool = False) -> GoBalance:
    db.execute(pg_insert(GoBalance).values(user_id=user_id).on_conflict_do_nothing())
    q = db.query(GoBalance).filter(GoBalance.user_id == user_id).populate_existing()
    return (q.with_for_update() if lock else q).one()


def balance_of(db: Session, user_id: int) -> int:
    row = db.query(GoBalance.balance).filter(GoBalance.user_id == user_id).first()
    return int(row[0]) if row else 0


def _move(db: Session, user_id: int, amount: int, reason: str, ref_key: str,
          note: Optional[str] = None, admin_id: Optional[int] = None) -> bool:
    """Движение Go без commit. False — за это событие уже записано."""
    w = _wallet(db, user_id, lock=True)
    if w.balance + amount < 0:
        raise HTTPException(400, f"Go yetarli emas: {w.balance}")
    done = db.execute(
        pg_insert(GoTransaction).values(user_id=user_id, amount=amount, reason=reason, ref_key=ref_key,
                                        note=note, admin_id=admin_id)
        .on_conflict_do_nothing(constraint="uq_go_tx").returning(GoTransaction.id)).first()
    if done is None:
        return False
    w.balance += amount
    db.flush()
    return True


def month_earned(db: Session, user_id: int) -> int:
    a, b = _bounds(month_start())
    return int(db.query(func.coalesce(func.sum(GoTransaction.amount), 0)).filter(
        GoTransaction.user_id == user_id, GoTransaction.amount > 0, GoTransaction.reason.notin_(NOT_EARNED),
        GoTransaction.created_at >= a, GoTransaction.created_at < b).scalar())


def _task(db: Session, code: str) -> Optional[GoTask]:
    return db.query(GoTask).filter(GoTask.code == code, GoTask.is_active.is_(True)).first()


def _award(db: Session, user_id: int, task: GoTask, ref_key: str, push: bool = True,
           admin_id: Optional[int] = None) -> bool:
    ok = _move(db, user_id, task.amount, task.code, ref_key, admin_id=admin_id)
    db.commit()
    if ok and push:
        from app.services import notification_service
        lang = notification_service.user_language(db, user_id)
        notification_service.create_localized(
            db, user_id, "go_award", "go_award.title", "go_award.body", language=lang, screen="go",
            amount=task.amount, task=task.title_ru if lang == "ru" else task.title_uz)
    return ok


# ------------------------------------------------------------ начисления

def _sync_invites(db: Session, uid: Optional[int]) -> None:
    started = setting(db, "go_started_at") or _now().isoformat()
    who = "AND r.inviter_id = :uid" if uid else ""
    for code, cond in (("invite_sms", "r.channel = 'sms'"), ("invite_tg", "COALESCE(r.channel,'') <> 'sms'")):
        task = _task(db, code)
        if task is None:
            continue
        # Дневной лимит — по дню регистрации приглашённого: номер в очереди
        # за день не меняется, и «лишние» не догоняются на следующий день.
        rows = db.execute(text(f"""
            WITH q AS (
                SELECT r.id, r.inviter_id, ROW_NUMBER() OVER (
                    PARTITION BY r.inviter_id, (r.created_at AT TIME ZONE 'Asia/Tashkent')::date ORDER BY r.id) AS n
                  FROM referrals r
                 WHERE {cond} AND r.go_block IS NULL AND r.created_at >= CAST(:started AS timestamptz) {who})
            SELECT q.id, q.inviter_id FROM q JOIN users u ON u.id = q.inviter_id
             WHERE q.n <= :lim AND {LIVE_USER} AND NOT EXISTS (
                SELECT 1 FROM go_transactions t WHERE t.user_id = q.inviter_id
                   AND t.reason IN ('invite_sms','invite_tg') AND t.ref_key = q.id::text)
             ORDER BY q.id LIMIT 200"""),
            {"started": started, "lim": task.limit_value, **({"uid": uid} if uid else {})}).all()
        for rid, inviter in rows:
            _award(db, inviter, task, str(rid))

    task = _task(db, "invite_first_order")
    if task is not None:
        rows = db.execute(text(f"""
            SELECT r.id, r.inviter_id FROM referrals r JOIN users u ON u.id = r.inviter_id
             WHERE r.audience = 'driver' AND r.go_block IS NULL AND r.created_at >= CAST(:started AS timestamptz) {who}
               AND {LIVE_USER}
               AND EXISTS (SELECT 1 FROM ({DONE_ORDERS}) d WHERE d.uid = r.invitee_id)
               AND NOT EXISTS (SELECT 1 FROM go_transactions t WHERE t.user_id = r.inviter_id
                               AND t.reason = 'invite_first_order' AND t.ref_key = r.id::text)
             LIMIT 200"""), {"started": started, **({"uid": uid} if uid else {})}).all()
        for rid, inviter in rows:
            _award(db, inviter, task, str(rid))


def _sync_driver(db: Session, uid: Optional[int]) -> None:
    from app.services import driver_service

    who = "AND u.id = :uid" if uid else ""
    p = {"uid": uid} if uid else {}
    fresh = "NOT EXISTS (SELECT 1 FROM go_transactions t WHERE t.user_id = u.id AND t.reason = :code)"

    task = _task(db, "first_order")
    if task is not None:
        for (u,) in db.execute(text(f"""
            SELECT u.id FROM users u WHERE u.role = 'owner' AND {LIVE_USER} {who} AND {fresh}
               AND EXISTS (SELECT 1 FROM ({DONE_ORDERS}) d WHERE d.uid = u.id) LIMIT 200"""),
                {**p, "code": task.code}).all():
            _award(db, u, task, "once")

    task = _task(db, "profile_full")
    if task is not None:
        # Фото техники — часть обязательных документов (car_front…)
        for (u,) in db.execute(text(f"""
            SELECT u.id FROM users u WHERE u.role = 'owner' AND {LIVE_USER} {who} AND {fresh}
               AND COALESCE(u.avatar_url, '') <> ''
               AND EXISTS (SELECT 1 FROM driver_documents d WHERE d.user_id = u.id AND d.status = 'approved')
             LIMIT 200"""), {**p, "code": task.code}).all():
            if driver_service.status_of(driver_service.documents(db, u)) == "approved":
                _award(db, u, task, "once")

    task = _task(db, "online_7days")
    if task is not None:
        ids = [uid] if uid else [r[0] for r in db.execute(text(f"""
            SELECT o.user_id FROM go_online_days o JOIN users u ON u.id = o.user_id
             WHERE o.day >= :d AND o.seconds >= :s AND {LIVE_USER}
             GROUP BY o.user_id HAVING COUNT(*) >= 7"""),
            {"d": today() - timedelta(days=7), "s": _need_seconds(db)}).all()]
        for u in ids:
            n, last = online_streak(db, u)
            if n >= 7:
                _award(db, u, task, last.isoformat())


def _need_seconds(db: Session) -> int:
    return max(1, _int(db, "go_online_hours", 2)) * 3600


def online_streak(db: Session, user_id: int):
    """(дней подряд, последний день). Дни, за которые Go уже выдан, не считаются снова."""
    last = db.query(func.max(GoTransaction.ref_key)).filter(
        GoTransaction.user_id == user_id, GoTransaction.reason == "online_7days").scalar()
    days = {d for (d,) in db.query(GoOnlineDay.day).filter(
        GoOnlineDay.user_id == user_id, GoOnlineDay.seconds >= _need_seconds(db),
        GoOnlineDay.day > (date.fromisoformat(last) if last else date(2000, 1, 1)))}
    end = today() if today() in days else today() - timedelta(days=1)
    n = 0
    while end - timedelta(days=n) in days:
        n += 1
    return n, end


def track_online(db: Session, user_id: int, was_online: bool, prev_at: Optional[datetime]) -> None:
    """Сигнал водителя пришёл: сколько прошло с прошлого — столько и был онлайн. Без commit."""
    if not was_online or prev_at is None:
        return
    sec = int((_now() - prev_at).total_seconds())
    if 0 < sec <= ONLINE_GAP_SEC:
        db.execute(text("""INSERT INTO go_online_days (user_id, day, seconds) VALUES (:u, :d, :s)
            ON CONFLICT (user_id, day) DO UPDATE SET seconds = go_online_days.seconds + :s"""),
                   {"u": user_id, "d": today(), "s": sec})


def sync(db: Session, user: Optional[User] = None) -> None:
    """Начислить всё, что заслужено, но ещё не записано. Ошибка не мешает экрану."""
    if not enabled(db):
        return
    uid = user.id if user is not None else None
    jobs = [_sync_invites]
    if user is None or user.role == "owner":
        jobs.append(_sync_driver)
    for job in jobs:
        try:
            job(db, uid)
        except Exception:  # noqa: BLE001
            logger.exception("Go sync: %s user=%s", job.__name__, uid)
            db.rollback()


def run_due(db: Session) -> None:
    """Фоновая задача (main.py, раз в минуту)."""
    sync(db)
    close_month(db, month_start(month_start() - timedelta(days=1)))
    db.query(GoHeadStart).filter(GoHeadStart.until < _now() - timedelta(hours=1)).delete()
    db.commit()


# ------------------------------------------------------------- приглашения

_DEVICE = re.compile(r"^[A-Za-z0-9_-]{16,80}$")


def device_from(headers) -> Optional[str]:
    """Номер телефона-аппарата: новый заголовок, у старых приложений — номер установки."""
    for h in ("x-device-id", "x-install-id"):
        v = (headers.get(h) or "").strip()
        if _DEVICE.match(v):
            return v
    return None


def remember_device(db: Session, user_id: int, headers) -> None:
    """Без commit."""
    d = device_from(headers)
    if d:
        db.execute(pg_insert(GoDevice).values(device=d, user_id=user_id).on_conflict_do_nothing())


def mark_referral(db: Session, ref, channel: Optional[str], headers) -> None:
    """Канал приглашения и проверка «один телефон — один аккаунт». Без commit."""
    ref.channel = channel if channel in ("tg", "sms") else None
    d = device_from(headers) if headers is not None else None
    if d and db.query(GoDevice.id).filter(
            GoDevice.device == d, func.coalesce(GoDevice.user_id, 0) != ref.invitee_id).first():
        ref.go_block = "device"


# ----------------------------------------------------------------- задания

def _applies(aud: str, user_aud: str) -> bool:
    return aud in ("all", user_aud)


def tasks(db: Session, user: User) -> List[Dict]:
    aud = audience_of(user)
    ru = (user.language or "uz") == "ru"
    got = {}
    for reason, n, total in db.query(GoTransaction.reason, func.count(), func.sum(GoTransaction.amount)).filter(
            GoTransaction.user_id == user.id, GoTransaction.amount > 0).group_by(GoTransaction.reason):
        got[reason] = (n, int(total))
    subs = {}
    for s in db.query(GoSubmission).filter(GoSubmission.user_id == user.id).order_by(GoSubmission.id):
        subs[s.task_code] = s
    out = []
    for t in db.query(GoTask).filter(GoTask.is_active.is_(True)).order_by(GoTask.sort, GoTask.code):
        if not _applies(t.audience, aud):
            continue
        sub = subs.get(t.code)
        state = "open"
        if t.limit_type == "once" and t.code in got:
            state = "done"
        elif sub is not None and sub.status == "pending":
            state = "pending"
        elif sub is not None and sub.status == "rejected":
            state = "rejected"
        row = {
            "code": t.code, "title": t.title_ru if ru else t.title_uz, "subtitle": (t.sub_ru if ru else t.sub_uz) or "",
            "amount": t.amount, "limit_type": t.limit_type, "limit_value": t.limit_value, "state": state,
            "reject_reason": sub.reason if state == "rejected" else None, "url": t.url,
            "times": got.get(t.code, (0, 0))[0], "progress": None, "goal": None,
        }
        if t.code == "online_7days":
            row["progress"], row["goal"] = min(7, online_streak(db, user.id)[0]), 7
        out.append(row)
    return out


def complete_task(db: Session, user: User, code: str, photo=None) -> Dict:
    _require_enabled(db)
    aud = audience_of(user)
    t = _task(db, code)
    if t is None or not _applies(t.audience, aud):
        raise HTTPException(404, "Vazifa topilmadi")
    if code in ("tg_share", "ig_follow"):
        _award(db, user.id, t, "once", push=False)
    elif code == "tg_join":
        _check_channel(db, user.id)
        _award(db, user.id, t, "once", push=False)
    elif t.requires_review:
        _submit(db, user, t, photo)
    else:
        # Остальное сервер видит сам — кнопкой Go не получить
        sync(db, user)
    return next(x for x in tasks(db, user) if x["code"] == code)


def _submit(db: Session, user: User, t: GoTask, photo) -> None:
    from sqlalchemy.exc import IntegrityError

    from app.core import media

    if photo is None:
        raise HTTPException(400, "Rasm yuboring")
    if db.query(GoSubmission.id).filter(GoSubmission.user_id == user.id, GoSubmission.task_code == t.code,
                                        GoSubmission.status != "rejected").first():
        raise HTTPException(409, "Rasm allaqachon yuborilgan")
    url = media.save_upload(photo, "go")
    db.add(GoSubmission(user_id=user.id, task_code=t.code, photo_url=url))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        media.delete_by_url(url)
        raise HTTPException(409, "Rasm allaqachon yuborilgan")


def review(db: Session, submission_id: int, approve: bool, reason: Optional[str], admin_id: Optional[int]) -> None:
    from app.services import notification_service

    s = db.query(GoSubmission).filter(GoSubmission.id == submission_id).with_for_update().first()
    if s is None:
        raise HTTPException(404, "Ariza topilmadi")
    if s.status != "pending":
        raise HTTPException(409, "Bu ariza allaqachon ko'rib chiqilgan")
    if not approve and not (reason or "").strip():
        raise HTTPException(400, "Rad etish sababini yozing")
    s.status = "approved" if approve else "rejected"
    s.reason = None if approve else reason.strip()
    s.reviewed_by, s.reviewed_at = admin_id, _now()
    _audit(db, admin_id, "go_task_" + s.status, s.id, {"task": s.task_code, "user_id": s.user_id, "reason": s.reason})
    t = db.query(GoTask).filter(GoTask.code == s.task_code).one()
    user_id, why = s.user_id, s.reason
    if approve:
        _award(db, user_id, t, "once", admin_id=admin_id)
        return
    db.commit()
    lang = notification_service.user_language(db, user_id)
    notification_service.create_localized(
        db, user_id, "go_review", "go_task_rejected.title", "go_task_rejected.body", language=lang, screen="go",
        task=t.title_ru if lang == "ru" else t.title_uz, reason=why)


# ---------------------------------------------------------------- Telegram

def telegram_link(db: Session, user: User) -> Dict:
    """Ссылка на бота: «Start» в ней привязывает Telegram к аккаунту."""
    from app.services import telegram_admin_bot

    _require_enabled(db)
    w = _wallet(db, user.id, lock=True)
    if w.tg_user_id is not None:
        db.commit()
        return {"linked": True, "url": None}
    name = telegram_admin_bot.bot_username()
    if not name:
        db.rollback()
        raise HTTPException(503, "Telegram bot hozir ishlamayapti, keyinroq urinib ko'ring")
    w.tg_link_token = secrets.token_urlsafe(16)
    url = f"https://t.me/{name}?start=go_{w.tg_link_token}"
    db.commit()
    return {"linked": False, "url": url}


def telegram_bind(db: Session, token: str, tg_user_id: int) -> str:
    """Бот получил /start go_<token>. Возвращает ответ человеку."""
    w = db.query(GoBalance).filter(GoBalance.tg_link_token == token).with_for_update().first()
    if w is None:
        return "Havola eskirgan. Ilovadagi vazifadan qaytadan o'ting."
    if db.query(GoBalance.user_id).filter(GoBalance.tg_user_id == tg_user_id,
                                          GoBalance.user_id != w.user_id).first():
        db.rollback()
        return "Bu Telegram boshqa MoveX GO hisobiga ulangan."
    w.tg_user_id, w.tg_link_token = tg_user_id, None
    db.commit()
    return ("✅ Telegram ulandi!\n\n1. Kanalga a'zo bo'ling: " + setting(db, "go_channel", "@movexgo_uz")
            + "\n2. MoveX GO ilovasiga qayting va «Tekshirish»ni bosing.")


def _check_channel(db: Session, user_id: int) -> None:
    from app.services import telegram_admin_bot

    w = _wallet(db, user_id)
    tg = w.tg_user_id
    db.commit()
    if tg is None:
        raise HTTPException(409, "Avval Telegram akkauntingizni ulang")
    r = telegram_admin_bot.chat_member(setting(db, "go_channel", "@movexgo_uz"), tg)
    if r is None:
        raise HTTPException(503, "Telegram hozir tekshirib bo'lmadi, keyinroq urinib ko'ring")
    if not r:
        raise HTTPException(400, "Siz hali kanalga a'zo emassiz")


# ------------------------------------------------------------- льготы

def active_perk(db: Session, user_id: Optional[int], kind: str) -> Optional[datetime]:
    """До какого времени действует льгота (с учётом купленных встык)."""
    if user_id is None:
        return None
    now = _now()
    if not db.query(GoPerk.id).filter(GoPerk.user_id == user_id, GoPerk.kind == kind, GoPerk.starts_at <= now,
                                      GoPerk.ends_at > now).first():
        return None
    return db.query(func.max(GoPerk.ends_at)).filter(GoPerk.user_id == user_id, GoPerk.kind == kind).scalar()


def head_start(db: Session, ref: str, user_ids: Iterable[int],
               later: Callable[[Session, Set[int]], None]) -> Set[int]:
    """
    Кому слать заказ сейчас. Есть водители с приоритетом — сначала им,
    остальным через HEAD_START_SEC (later). Сервер перезапустился в эти
    секунды — push остальным не уйдёт, но заказ они увидят в приложении.
    """
    ids = set(user_ids)
    if not ids:
        return ids
    now = _now()
    first = {u for (u,) in db.query(GoPerk.user_id).filter(
        GoPerk.user_id.in_(ids), GoPerk.kind == "priority", GoPerk.starts_at <= now, GoPerk.ends_at > now)}
    rest = ids - first
    if not first or not rest:
        return ids
    until = now + timedelta(seconds=HEAD_START_SEC)
    st = pg_insert(GoHeadStart).values(ref=ref, until=until, user_ids=sorted(first))
    db.execute(st.on_conflict_do_update(index_elements=["ref"], set_={"until": until, "user_ids": sorted(first)}))
    db.commit()

    def run():
        from app.db.session import SessionLocal
        s = SessionLocal()
        try:
            later(s, rest)
        except Exception:  # noqa: BLE001
            logger.exception("Go head start: %s", ref)
        finally:
            s.close()

    t = threading.Timer(HEAD_START_SEC, run)
    t.daemon = True
    t.start()
    return first


def hidden_refs(db: Session, user_id: int) -> Set[str]:
    """Заказы, которые этому водителю пока не показываем (фора приоритетных)."""
    return {h.ref for h in db.query(GoHeadStart).filter(GoHeadStart.until > _now())
            if user_id not in (h.user_ids or [])}


# ---------------------------------------------------------------- подарки

def _spent_this_month(db: Session) -> Decimal:
    a, b = _bounds(month_start())
    return Decimal(str(db.query(func.coalesce(func.sum(GiftRedemption.cost_sum), 0)).filter(
        GiftRedemption.status != "rejected", GiftRedemption.created_at >= a,
        GiftRedemption.created_at < b).scalar()))


def _over_budget(db: Session, g: Gift) -> bool:
    budget = _int(db, "go_monthly_budget", 0)  # 0 — без ограничения
    if g.delivery != "manual" or not budget:
        return False
    spent = _spent_this_month(db)
    return spent >= budget or spent + Decimal(str(g.cost_sum)) > budget


def _visible(g: Gift, aud: str) -> bool:
    now = _now()
    return (g.status == "active" and _applies(g.audience, aud)
            and (g.starts_at is None or g.starts_at <= now) and (g.ends_at is None or g.ends_at > now))


def _taken(db: Session, user_id: int, g: Gift) -> int:
    q = db.query(func.count(GiftRedemption.id)).filter(
        GiftRedemption.user_id == user_id, GiftRedemption.gift_id == g.id, GiftRedemption.status != "rejected")
    if g.limit_period == "month":
        q = q.filter(GiftRedemption.created_at >= _bounds(month_start())[0])
    return int(q.scalar())


def _orders_done(db: Session, user_id: int) -> int:
    return int(db.execute(text(f"SELECT COUNT(*) FROM ({DONE_ORDERS}) d WHERE d.uid = :u"), {"u": user_id}).scalar())


def gifts(db: Session, user: User) -> List[Dict]:
    aud = audience_of(user)
    out = []
    for g in db.query(Gift).filter(Gift.status == "active").order_by(Gift.sort, Gift.id):
        if _visible(g, aud):
            out.append({
                "id": g.id, "title": g.title, "description": g.description or "", "image_url": g.image_url,
                "category": g.category, "price_go": g.price_go, "stock": g.stock, "delivery": g.delivery,
                "sold_out": g.stock == 0 or _over_budget(db, g),
                "limit_reached": bool(g.per_user_limit) and _taken(db, user.id, g) >= g.per_user_limit,
            })
    return out


def redeem(db: Session, user: User, gift_id: int, request_key: Optional[str] = None) -> Dict:
    _require_enabled(db)
    aud = audience_of(user)
    if user.is_frozen or user.is_blocked:
        raise HTTPException(403, "Hisobingiz cheklangan")
    need = _int(db, "go_min_orders", 1)
    if aud == "driver" and need and _orders_done(db, user.id) < need:
        raise HTTPException(403, f"Sovg'a olish uchun kamida {need} ta buyurtma bajaring")

    w = _wallet(db, user.id, lock=True)
    g = db.query(Gift).filter(Gift.id == gift_id).populate_existing().with_for_update().first()
    if g is None or not _visible(g, aud):
        db.rollback()
        raise HTTPException(404, "Sovg'a topilmadi")
    # Второе нажатие: тот же ключ — та же заявка, Go второй раз не списываем
    key = f"{user.id}:{request_key}"[:40] if request_key else None
    if key:
        old = db.query(GoTransaction).filter(GoTransaction.user_id == user.id, GoTransaction.reason == "redeem",
                                             GoTransaction.note == key).first()
        if old is not None:
            db.rollback()
            r = db.query(GiftRedemption).filter(GiftRedemption.id == int(old.ref_key)).one()
            return {**redemption_dict(r), "balance": balance_of(db, user.id)}
    problem = None
    if g.stock == 0 or _over_budget(db, g):
        problem = (409, "Sovg'a tugadi")
    elif g.per_user_limit and _taken(db, user.id, g) >= g.per_user_limit:
        problem = (409, "Bu sovg'ani olish limiti tugagan")
    elif w.balance < g.price_go:
        problem = (400, f"Yana {g.price_go - w.balance} Go kerak")
    if problem:
        db.rollback()
        raise HTTPException(*problem)

    auto = g.delivery == "auto"
    r = GiftRedemption(user_id=user.id, gift_id=g.id, gift_title=g.title, price_go=g.price_go, cost_sum=g.cost_sum,
                       status="done" if auto else "new", handled_at=_now() if auto else None)
    db.add(r)
    db.flush()
    _move(db, user.id, -g.price_go, "redeem", str(r.id), note=key)
    if g.stock is not None:
        g.stock -= 1
    if auto:
        now = _now()
        last = db.query(func.max(GoPerk.ends_at)).filter(GoPerk.user_id == user.id,
                                                         GoPerk.kind == g.auto_action).scalar()
        start = max(now, last) if last else now
        db.add(GoPerk(user_id=user.id, kind=g.auto_action, starts_at=start,
                      ends_at=start + timedelta(days=g.auto_value), redemption_id=r.id))
    db.commit()
    _notify_gift(db, r)
    if not auto:
        _tell_admins(db, r)
    return {**redemption_dict(r), "balance": balance_of(db, user.id)}


def _notify_gift(db: Session, r: GiftRedemption) -> None:
    from app.services import notification_service

    notification_service.create_localized(
        db, r.user_id, "go_gift", f"go_gift_{r.status}.title", f"go_gift_{r.status}.body", screen="go",
        gift=r.gift_title, go=r.price_go, reason=r.reject_reason or "")


def _tell_admins(db: Session, r: GiftRedemption) -> None:
    """В Telegram-группу: новая заявка; бюджет месяца исчерпан."""
    from app.core.config import settings
    from app.services.telegram_service import TelegramService

    if settings.OTP_TEST_MODE:
        return
    budget = _int(db, "go_monthly_budget", 0)
    text_ = f"🎁 Go sovg'a arizasi #{r.id}: {r.gift_title} ({r.price_go} Go). Admin panel → Go bonus → Arizalar"
    if budget and _spent_this_month(db) >= budget:
        text_ += f"\n⚠️ Oylik sovg'a byudjeti ({budget:,} so'm) tugadi.".replace(",", " ")
    try:
        threading.Thread(target=TelegramService().send_message, args=(text_,), daemon=True).start()
    except Exception:  # noqa: BLE001
        logger.exception("Go: admin xabari")


def handle_redemption(db: Session, redemption_id: int, done: bool, note: Optional[str],
                      admin_id: Optional[int]) -> Dict:
    row = db.query(GiftRedemption.user_id, GiftRedemption.gift_id).filter(GiftRedemption.id == redemption_id).first()
    if row is None:
        raise HTTPException(404, "Ariza topilmadi")
    note = (note or "").strip()
    if not done and not note:
        raise HTTPException(400, "Rad etish sababini yozing")
    _wallet(db, row.user_id, lock=True)
    g = db.query(Gift).filter(Gift.id == row.gift_id).populate_existing().with_for_update().one()
    r = db.query(GiftRedemption).filter(GiftRedemption.id == redemption_id).populate_existing().with_for_update().one()
    if r.status != "new":
        db.rollback()
        raise HTTPException(409, "Ariza allaqachon yopilgan")
    r.status = "done" if done else "rejected"
    r.handled_by, r.handled_at = admin_id, _now()
    if done:
        r.admin_note = note or None
    else:
        r.reject_reason = note
        _move(db, r.user_id, r.price_go, "refund", str(r.id), admin_id=admin_id)
        if g.stock is not None:
            g.stock += 1
    _audit(db, admin_id, "go_gift_" + r.status, r.id, {"user_id": r.user_id, "gift": r.gift_title, "note": note})
    db.commit()
    _notify_gift(db, r)
    return redemption_dict(r)


def redemption_dict(r: GiftRedemption) -> Dict:
    return {"id": r.id, "gift_id": r.gift_id, "title": r.gift_title, "price_go": r.price_go, "status": r.status,
            "note": r.admin_note, "reject_reason": r.reject_reason, "created_at": r.created_at.isoformat()}


def my_gifts(db: Session, user: User) -> List[Dict]:
    rows = db.query(GiftRedemption, Gift.image_url).join(Gift, Gift.id == GiftRedemption.gift_id).filter(
        GiftRedemption.user_id == user.id).order_by(GiftRedemption.id.desc()).limit(100)
    return [{**redemption_dict(r), "image_url": img} for r, img in rows]


# ----------------------------------------------------------- экраны

def summary(db: Session, user: User) -> Dict:
    from app.services import promo_service

    aud = audience_of(user)
    on = enabled(db)
    if on:
        sync(db, user)
    w = _wallet(db, user.id)
    code = promo_service.ensure_code(db, user)
    amounts = {t.code: t.amount for t in db.query(GoTask).filter(GoTask.is_active.is_(True))
               if _applies(t.audience, aud)}
    w = _wallet(db, user.id)
    out = {
        "enabled": on, "audience": aud, "balance": w.balance, "month_earned": month_earned(db, user.id),
        "day_price": _int(db, "go_day_price", 500), "channel": setting(db, "go_channel", "@movexgo_uz"),
        "code": code,
        "link_tg": promo_service.invite_link(code) + "?c=tg", "link_sms": promo_service.invite_link(code) + "?c=sms",
        "amounts": amounts, "region": w.region, "regions": regions(db) if aud == "driver" else [],
        "min_orders": _int(db, "go_min_orders", 1) if aud == "driver" else 0,
        "points_per_order": _int(db, "go_points_per_order", 2), "tg_linked": w.tg_user_id is not None,
        "commission_free_until": None, "priority_until": None,
    }
    if aud == "driver":
        for k, kind in (("commission_free_until", "commission_free"), ("priority_until", "priority")):
            v = active_perk(db, user.id, kind)
            out[k] = v.isoformat() if v else None
    db.commit()
    return out


def history(db: Session, user: User, limit: int = 100, before: Optional[int] = None) -> List[Dict]:
    from app.services.promo_service import short_name

    ru = (user.language or "uz") == "ru"
    names = {t.code: (t.title_ru if ru else t.title_uz) for t in db.query(GoTask)}
    q = db.query(GoTransaction).filter(GoTransaction.user_id == user.id)
    if before:
        q = q.filter(GoTransaction.id < before)
    rows = q.order_by(GoTransaction.id.desc()).limit(min(limit, 200)).all()
    refs = [int(r.ref_key) for r in rows if r.reason.startswith("invite_")]
    people = {}
    if refs:
        people = {i: n for i, n in db.execute(text(
            "SELECT r.id, u.full_name FROM referrals r JOIN users u ON u.id = r.invitee_id WHERE r.id = ANY(:ids)"),
            {"ids": refs})}
    red = {r.id: r.gift_title for r in db.query(GiftRedemption).filter(
        GiftRedemption.user_id == user.id)} if any(r.reason in ("redeem", "refund") for r in rows) else {}
    out = []
    for r in rows:
        title = names.get(r.reason) or (r.note if r.reason in ("admin", "prize") else None) or r.reason
        who = None
        if r.reason.startswith("invite_"):
            who = short_name(people.get(int(r.ref_key)) or "")
        elif r.reason in ("redeem", "refund"):
            title = red.get(int(r.ref_key), "")
        out.append({"id": r.id, "amount": r.amount, "reason": r.reason, "title": title, "who": who,
                    "created_at": r.created_at.isoformat()})
    return out


def set_region(db: Session, user: User, region: str) -> None:
    if audience_of(user) != "driver":
        raise HTTPException(403, "Hudud faqat haydovchilar uchun")
    if region not in regions(db):
        raise HTTPException(400, "Hudud ro'yxatda yo'q")
    _wallet(db, user.id, lock=True).region = region
    db.commit()


# ---------------------------------------------------------------- рейтинг

def scores(db: Session, m: date, region: Optional[str] = None) -> List[Dict]:
    """Балл = Go, заработанные за месяц, + N за каждый выполненный заказ."""
    a, b = _bounds(m)
    rows = db.execute(text(f"""
        WITH g AS (SELECT user_id AS uid, SUM(amount) AS s FROM go_transactions
                    WHERE amount > 0 AND reason <> ALL(:skip) AND created_at >= :a AND created_at < :b GROUP BY 1),
             o AS (SELECT uid, COUNT(*) AS n FROM ({DONE_ORDERS}) d WHERE at >= :a AND at < :b GROUP BY 1)
        SELECT u.id, u.full_name, w.region, COALESCE(g.s, 0) + COALESCE(o.n, 0) * :k AS score, COALESCE(o.n, 0) AS n
          FROM users u LEFT JOIN g ON g.uid = u.id LEFT JOIN o ON o.uid = u.id LEFT JOIN go_balances w ON w.user_id = u.id
         WHERE u.role = 'owner' AND {LIVE_USER} AND COALESCE(g.s, 0) + COALESCE(o.n, 0) * :k > 0
           AND (CAST(:region AS text) IS NULL OR w.region = :region)
         ORDER BY score DESC, n DESC, u.id"""),
        {"skip": list(NOT_EARNED), "a": a, "b": b, "k": _int(db, "go_points_per_order", 2), "region": region}).all()
    return [{"place": i, "user_id": r.id, "name": r.full_name or "", "region": r.region, "score": int(r.score),
             "orders": int(r.n)} for i, r in enumerate(rows, 1)]


def region_scores(db: Session, m: date) -> List[Dict]:
    """Новые за месяц водители, выполнившие в нём хотя бы один заказ, — по районам."""
    a, b = _bounds(m)
    rows = db.execute(text(f"""
        SELECT w.region, COUNT(*) AS n FROM users u JOIN go_balances w ON w.user_id = u.id
         WHERE u.role = 'owner' AND {LIVE_USER} AND w.region IS NOT NULL AND u.created_at >= :a AND u.created_at < :b
           AND EXISTS (SELECT 1 FROM ({DONE_ORDERS}) d WHERE d.uid = u.id AND d.at >= :a AND d.at < :b)
         GROUP BY 1 ORDER BY 2 DESC, 1"""), {"a": a, "b": b}).all()
    return [{"place": i, "name": r.region, "score": int(r.n)} for i, r in enumerate(rows, 1)]


def close_month(db: Session, m: date) -> bool:
    """Зафиксировать итоги прошедшего месяца. Один раз: потом они не меняются."""
    if _next_month(m) > month_start():
        raise HTTPException(400, "Oy hali tugamagan")
    if db.query(GoMonth.month).filter(GoMonth.month == m).first():
        return False
    started = setting(db, "go_started_at")
    if started and datetime.fromisoformat(started) >= _bounds(m)[1]:
        return False  # oy Go ishga tushishidan oldin tugagan — reyting bo'lmagan
    if db.execute(pg_insert(GoMonth).values(month=m).on_conflict_do_nothing().returning(GoMonth.month)).first() is None:
        db.rollback()
        return False
    for r in scores(db, m)[:10]:
        db.add(GoMonthResult(month=m, kind="driver", place=r["place"], user_id=r["user_id"], name=r["name"][:100],
                             score=r["score"]))
    for r in region_scores(db, m):
        db.add(GoMonthResult(month=m, kind="region", place=r["place"], name=r["name"], score=r["score"]))
    db.commit()
    return True


def leaderboard(db: Session, user: User, month: str = "current", region: Optional[str] = None) -> Dict:
    from app.services.promo_service import short_name

    if audience_of(user) != "driver":
        raise HTTPException(403, "Reyting faqat haydovchilar uchun")
    cur = month_start()
    if month == "last":
        m = month_start(cur - timedelta(days=1))
        close_month(db, m)
        rows = db.query(GoMonthResult).filter(GoMonthResult.month == m).order_by(GoMonthResult.place).all()
        top = [{"place": r.place, "name": short_name(r.name), "score": r.score, "me": r.user_id == user.id,
                "prize": r.prize} for r in rows if r.kind == "driver"]
        regs = [{"place": r.place, "name": r.name, "score": r.score, "prize": r.prize} for r in rows
                if r.kind == "region"]
        return {"month": m.isoformat(), "top": top, "regions": regs, "me": None}
    board = scores(db, cur, region)
    mine = next((r for r in board if r["user_id"] == user.id), None)
    tenth = board[9]["score"] if len(board) >= 10 else 0
    score = mine["score"] if mine else 0
    return {
        "month": cur.isoformat(),
        "top": [{"place": r["place"], "name": short_name(r["name"]), "score": r["score"],
                 "me": r["user_id"] == user.id, "prize": None} for r in board[:10]],
        "regions": region_scores(db, cur),
        "me": {"place": mine["place"] if mine else None, "score": score,
               "to_top10": 0 if mine and mine["place"] <= 10 else max(1, tenth - score + 1)},
    }


# ------------------------------------------------------------------ админ

def _audit(db: Session, admin_id: Optional[int], action: str, entity_id: Optional[int], payload: Dict) -> None:
    db.add(AdminAction(admin_id=admin_id, action=action, entity="go", entity_id=entity_id, payload=payload))


def _dt(v) -> Optional[datetime]:
    if not v:
        return None
    try:
        d = datetime.fromisoformat(str(v))
    except ValueError:
        raise HTTPException(400, "Sana noto'g'ri")
    return d if d.tzinfo else d.replace(tzinfo=TZ)


def save_gift(db: Session, data: Dict, admin_id: Optional[int]) -> Gift:
    if data.get("id"):
        g = db.query(Gift).filter(Gift.id == data["id"]).with_for_update().first()
        if g is None:
            raise HTTPException(404, "Sovg'a topilmadi")
    else:
        g = Gift()
        db.add(g)
    title = (data.get("title") or "").strip()
    if not 1 <= len(title) <= 60:
        raise HTTPException(400, "Nomi 1–60 belgi bo'lsin")
    if len(data.get("description") or "") > 300:
        raise HTTPException(400, "Tavsif 300 belgidan oshmasin")
    if data["category"] not in CATEGORIES or data["audience"] not in ("driver", "client", "all"):
        raise HTTPException(400, "Turkum yoki «Kimga» noto'g'ri")
    if data["price_go"] < 2:
        raise HTTPException(400, "Narxi 1 Go dan katta bo'lsin")
    if data.get("stock") is not None and data["stock"] < 0:
        raise HTTPException(400, "Qoldiq manfiy bo'lmaydi")
    if data["cost_sum"] < 0 or data["status"] not in ("active", "hidden", "archived"):
        raise HTTPException(400, "Tannarx yoki holat noto'g'ri")
    if data["limit_period"] not in ("total", "month") or (data.get("per_user_limit") or 1) < 1:
        raise HTTPException(400, "Limit noto'g'ri")
    auto = data["delivery"] == "auto"
    if auto:
        if data.get("auto_action") not in ("commission_free", "priority") or not 1 <= (data.get("auto_value") or 0) <= 365:
            raise HTTPException(400, "Avtomatik amal va kun sonini (1–365) tanlang")
        if data["audience"] != "driver":
            raise HTTPException(400, "Avtomatik sovg'a faqat haydovchilar uchun")
    elif data["status"] == "active" and not g.image_url:
        raise HTTPException(400, "Avval «Yashirin» holatda saqlab, rasm yuklang")
    starts, ends = _dt(data.get("starts_at")), _dt(data.get("ends_at"))
    if starts and ends and ends <= starts:
        raise HTTPException(400, "Tugash sanasi boshlanishdan keyin bo'lsin")
    g.title, g.description = title, (data.get("description") or "").strip() or None
    for k in ("category", "price_go", "cost_sum", "stock", "audience", "delivery", "per_user_limit", "limit_period",
              "sort", "status"):
        setattr(g, k, data.get(k))
    g.auto_action = data["auto_action"] if auto else None
    g.auto_value = data["auto_value"] if auto else None
    g.starts_at, g.ends_at = starts, ends
    db.flush()
    _audit(db, admin_id, "go_gift_saved", g.id, {"title": title, "price": g.price_go, "stock": g.stock, "status": g.status})
    db.commit()
    return g


def set_gift_image(db: Session, gift_id: int, file) -> str:
    from app.core import media

    g = db.query(Gift).filter(Gift.id == gift_id).first()
    if g is None:
        raise HTTPException(404, "Sovg'a topilmadi")
    url = media.save_upload(file, "gifts")
    old, g.image_url = g.image_url, url
    db.commit()
    if old:
        media.delete_by_url(old)
    return url


def save_task(db: Session, code: str, amount: int, limit_value: int, active: bool, admin_id: Optional[int]) -> None:
    t = db.query(GoTask).filter(GoTask.code == code).first()
    if t is None:
        raise HTTPException(404, "Vazifa topilmadi")
    if not 1 <= amount <= 10000 or not 1 <= limit_value <= 1000:
        raise HTTPException(400, "Go 1–10 000, limit 1–1000 oralig'ida bo'lsin")
    t.amount, t.is_active = amount, active
    if t.limit_type == "day":
        t.limit_value = limit_value
    _audit(db, admin_id, "go_task_saved", None, {"code": code, "amount": amount, "limit": t.limit_value, "active": active})
    db.commit()


SETTING_RANGES = {"go_enabled": (0, 1), "go_day_price": (1, 1000000), "go_min_orders": (0, 1000),
                  "go_online_hours": (1, 24), "go_points_per_order": (0, 1000), "go_monthly_budget": (0, 10 ** 11)}


def save_settings(db: Session, data: Dict, admin_id: Optional[int]) -> None:
    clean = {}
    for k, (lo, hi) in SETTING_RANGES.items():
        if k in data:
            try:
                v = int(data[k])
            except (TypeError, ValueError):
                raise HTTPException(400, f"{k}: son kiriting")
            if not lo <= v <= hi:
                raise HTTPException(400, f"{k}: {lo}–{hi} oralig'ida bo'lsin")
            clean[k] = str(v)
    if "go_channel" in data:
        ch = str(data["go_channel"]).strip()
        if not re.match(r"^@[A-Za-z0-9_]{4,32}$", ch):
            raise HTTPException(400, "Kanal @nom ko'rinishida bo'lsin")
        clean["go_channel"] = ch
    if "go_regions" in data:
        names = [r.strip() for r in re.split(r"[,\n]", str(data["go_regions"])) if r.strip()]
        if not names or any(len(n) > 60 for n in names):
            raise HTTPException(400, "Hududlar ro'yxati noto'g'ri")
        clean["go_regions"] = ", ".join(dict.fromkeys(names))
    for k, v in clean.items():
        row = db.query(AppSettings).filter(AppSettings.key == k).first()
        if row is None:
            db.add(AppSettings(key=k, value=v))
        else:
            row.value = v
    _audit(db, admin_id, "go_settings", None, clean)
    db.commit()


def adjust(db: Session, user_id: int, amount: int, reason: str, admin_id: Optional[int], kind: str = "admin") -> int:
    """Ручное движение Go: только super admin (проверяет и панель, и этот код)."""
    from app.services import notification_service

    admin = db.query(User).filter(User.id == admin_id).first() if admin_id else None
    if admin is None or admin.role != "admin" or (admin.admin_role or "super_admin") != "super_admin":
        raise HTTPException(403, "Go qo'shish va yechish faqat super admin uchun")
    u = db.query(User).filter(User.id == user_id).first()
    if u is None or u.role not in AUDIENCE:
        raise HTTPException(404, "Foydalanuvchi topilmadi")
    reason = (reason or "").strip()
    if not reason:
        raise HTTPException(400, "Sababini yozing")
    if amount == 0 or abs(amount) > 100000:
        raise HTTPException(400, "Go miqdori noto'g'ri")
    _move(db, user_id, amount, kind, secrets.token_hex(8), note=reason, admin_id=admin_id)
    _audit(db, admin_id, "go_adjust", user_id, {"amount": amount, "reason": reason})
    db.commit()
    notification_service.create_localized(
        db, user_id, "go_award", "go_adjust.title", "go_adjust.body", screen="go",
        amount=f"{amount:+d}", reason=reason)
    return balance_of(db, user_id)


def give_prize(db: Session, result_id: int, prize: str, go: int, admin_id: Optional[int]) -> None:
    r = db.query(GoMonthResult).filter(GoMonthResult.id == result_id).with_for_update().first()
    if r is None:
        raise HTTPException(404, "G'olib topilmadi")
    if r.prize_at is not None:
        raise HTTPException(409, "Sovg'a allaqachon berilgan")
    prize = (prize or "").strip()
    if not prize and go <= 0:
        raise HTTPException(400, "Sovg'a nomini yoki Go miqdorini yozing")
    if go < 0 or (go and r.user_id is None):
        raise HTTPException(400, "Go faqat haydovchiga beriladi")
    r.prize = prize or f"{go} Go"
    r.prize_by, r.prize_at = admin_id, _now()
    _audit(db, admin_id, "go_prize", r.id, {"name": r.name, "prize": r.prize, "go": go})
    if go:
        # Одна транзакция с отметкой: adjust делает commit сам
        adjust(db, r.user_id, go, f"Reyting {r.month:%m.%Y}: {r.place}-o'rin", admin_id, kind="prize")
    db.commit()


# ---------------------------------------------------------- удаление аккаунта

def forget_user(db: Session, user_id: int) -> List[str]:
    """Без commit. Возвращает фото, которые надо стереть с диска."""
    photos = [s.photo_url for s in db.query(GoSubmission).filter(GoSubmission.user_id == user_id) if s.photo_url]
    db.query(GoSubmission).filter(GoSubmission.user_id == user_id).delete()
    for r in db.query(GiftRedemption).filter(GiftRedemption.user_id == user_id, GiftRedemption.status == "new"):
        r.status, r.reject_reason, r.handled_at = "rejected", "Hisob o'chirildi", _now()
        db.query(Gift).filter(Gift.id == r.gift_id, Gift.stock.isnot(None)).update({Gift.stock: Gift.stock + 1})
    db.query(GoPerk).filter(GoPerk.user_id == user_id).delete()
    db.query(GoOnlineDay).filter(GoOnlineDay.user_id == user_id).delete()
    db.query(GoBalance).filter(GoBalance.user_id == user_id).update(
        {"balance": 0, "region": None, "tg_user_id": None, "tg_link_token": None})
    db.query(GoMonthResult).filter(GoMonthResult.user_id == user_id).update({"name": "—", "user_id": None})
    # Номер аппарата остаётся без владельца: иначе «удалил — зарегистрировался
    # снова по приглашению» давало бы Go бесконечно.
    db.query(GoDevice).filter(GoDevice.user_id == user_id).update({"user_id": None})
    return photos
