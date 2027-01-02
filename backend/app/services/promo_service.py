"""
Sovrinli o'yin — referallar, chiptalar va RANDOM qur'a (Шерзодбек 08.12.2026).

Две независимые акции: клиенты (audience='client', роль client) и
водители ('driver', роль owner). Правила, которые нельзя нарушать:

1. ПРИГЛАШЕНИЕ СЧИТАЕТСЯ ТОЛЬКО ВНУТРИ СВОЕЙ ГРУППЫ. Клиент привёл
   водителя — билета нет никому: цель акции «клиенты приводят клиентов,
   водители — водителей». Себя пригласить нельзя (и CHECK в базе).
   Привязка — только при регистрации нового человека: существующий
   аккаунт «пригласить» нельзя, иначе билеты раздавались бы за старых.
2. БИЛЕТ — ЗА ВЫПОЛНЕННОЕ УСЛОВИЕ, а не за установку. Условие задаёт
   админ в акции: клиенты — «зарегистрировался» или «первый выполненный
   заказ», водители — «документы одобрены» или «первый выполненный
   заказ». Проверяется лениво (экран в приложении, панель, перед
   жеребьёвкой) и сразу — при регистрации и одобрении документов.
3. В КАКУЮ АКЦИЮ ИДЁТ БИЛЕТ. В ту, во время которой человека пригласили;
   если между акциями — в следующую; если эта уже разыграна — тоже в
   следующую. Акции нет совсем — билет ждёт (campaign_id NULL) и уходит в
   первую созданную. Билет не теряется никогда.
4. ЖЕРЕБЬЁВКУ ПРОВОДИТ ТОЛЬКО СЕРВЕР и только после окончания акции.
   Сначала фиксируется снимок «билет → человек» и его sha256, потом из
   secrets берётся seed (32 байта), и победители выбираются HMAC-SHA256
   от seed без смещения по модулю. Человек выигрывает один раз: после
   победы все его билеты выбывают. Снимок, хеш и seed хранятся, так что
   результат пересчитывается и проверяется (`verify`). Таблицы
   результатов база менять не даёт (триггеры в миграции b8d2f4a6c071).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.admin_action import AdminAction
from app.models.promo import (
    PromoCampaign, PromoDraw, PromoPrize, PromoSmsInvite, PromoTicket, PromoWinner, Referral,
)
from app.models.user import User

logger = logging.getLogger(__name__)

ALGORITHM = "hmac-sha256-rejection-v1"
#: Режим «eng ko'p ball» (12.12.2026): балл = билеты человека в акции,
#: места — по баллам, при равенстве — кто раньше набрал этот балл, потом
#: меньший user_id. Случайности нет, seed не нужен.
LEADERBOARD_ALGORITHM = "leaderboard-points-v1"
MODES = ("draw", "leaderboard")

AUDIENCE_OF_ROLE = {"client": "client", "owner": "driver"}
CONDITIONS = {
    "client": ("registered", "first_order"),
    "driver": ("docs_approved", "first_order"),
}
DEFAULT_CONDITION = {"client": "registered", "driver": "docs_approved"}

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # без 0/O, 1/I
CODE_LEN = 7

SMS_PER_DAY = 5
SMS_SAME_PHONE_DAYS = 7

PLAY_IDS = {"client": "uz.movexgo.app", "driver": "uz.movexgo.driver"}
PUBLIC_BASE = "https://movexgo.uz"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def audience_of(user: Optional[User]) -> Optional[str]:
    if user is None:
        return None
    return AUDIENCE_OF_ROLE.get(user.role)


def _active_user(user: Optional[User]) -> bool:
    return (
        user is not None
        and not user.is_blocked
        and not (user.phone or "").startswith("deleted-")
    )


# ------------------------------------------------------------------ код

def normalize_code(code: Optional[str]) -> Optional[str]:
    if not code:
        return None
    c = "".join(ch for ch in code.strip().upper() if ch.isalnum())
    return c if 4 <= len(c) <= 12 else None


def ensure_code(db: Session, user: User) -> str:
    """Личный код приглашения. Создаётся при первом обращении."""
    if user.referral_code:
        return user.referral_code
    for _ in range(20):
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LEN))
        if db.query(User.id).filter(User.referral_code == code).first() is None:
            user.referral_code = code
            db.commit()
            return code
    raise HTTPException(500, "Taklif kodini yaratib bo'lmadi")


def invite_link(code: str) -> str:
    return f"{PUBLIC_BASE}/r/{code}"


def play_url(audience: str, code: Optional[str], channel: Optional[str] = None) -> str:
    """Ссылка на Google Play; код уходит в приложение через Install Referrer."""
    url = f"https://play.google.com/store/apps/details?id={PLAY_IDS.get(audience, PLAY_IDS['client'])}"
    if code:
        url += f"&referrer=ref%3D{code}%26utm_source%3Dreferral%26utm_medium%3Dinvite"
        if channel in ("tg", "sms"):  # Go bonus: SMS va Telegram uchun har xil Go
            url += f"%26ch%3D{channel}"
    return url


def inviter_by_code(db: Session, code: Optional[str]) -> Optional[User]:
    c = normalize_code(code)
    if not c:
        return None
    return db.query(User).filter(User.referral_code == c).first()


# ---------------------------------------------------- привязка при регистрации

def link_on_register(db: Session, invitee: User, code: Optional[str], source: Optional[str] = None,
                     channel: Optional[str] = None, headers=None) -> Optional[Referral]:
    """
    Новый пользователь пришёл по коду. Ничего не ломает: неверный, чужой
    группы или свой код просто не засчитывается (регистрация идёт дальше).
    """
    try:
        inviter = inviter_by_code(db, code)
        if inviter is None or inviter.id == invitee.id or not _active_user(inviter):
            return None
        aud = audience_of(invitee)
        if aud is None or audience_of(inviter) != aud:
            return None
        if db.query(Referral.id).filter(Referral.invitee_id == invitee.id).first():
            return None
        ref = Referral(
            inviter_id=inviter.id, invitee_id=invitee.id, audience=aud,
            source="link" if source == "link" else "code",
        )
        db.add(ref)
        from app.services import go_service
        go_service.mark_referral(db, ref, channel, headers)
        db.commit()
        db.refresh(ref)
        rid = ref.id
        evaluate(db, rid)
        go_service.sync(db, db.get(User, inviter.id))
        return ref
    except Exception:  # noqa: BLE001 — регистрация важнее билета
        logger.exception("Referral link failed: invitee=%s", invitee.id)
        db.rollback()
        return None


# -------------------------------------------------------------- условия

def _driver_approved(db: Session, user_id: int) -> bool:
    from app.services import balance_service, driver_service

    if driver_service.status_of(driver_service.documents(db, user_id)) == "approved":
        return True
    # Документ мог истечь позже — но одобрение уже было (подарок выдаётся
    # ровно при одобрении)
    return balance_service.has_signup_bonus(db, user_id)


def _first_order_done(db: Session, user_id: int, audience: str) -> bool:
    from app.models.catalog import FreightOrder
    from app.models.equipment import Equipment
    from app.models.material import MaterialOrder
    from app.models.order import Order

    if audience == "client":
        return bool(
            db.query(Order.id).filter(Order.user_id == user_id, Order.status == "completed").first()
            or db.query(MaterialOrder.id).filter(MaterialOrder.buyer_id == user_id,
                                                 MaterialOrder.status == "delivered").first()
            or db.query(FreightOrder.id).filter(FreightOrder.client_id == user_id,
                                                FreightOrder.status == "done").first()
        )
    return bool(
        db.query(Order.id).join(Equipment, Equipment.id == Order.equipment_id)
        .filter(Equipment.owner_id == user_id, Order.status == "completed").first()
        or db.query(MaterialOrder.id).filter(MaterialOrder.driver_id == user_id,
                                             MaterialOrder.status == "delivered").first()
        or db.query(FreightOrder.id).filter(FreightOrder.driver_id == user_id,
                                            FreightOrder.status == "done").first()
    )


def condition_met(db: Session, invitee_id: int, audience: str, condition: str) -> bool:
    if condition == "registered":
        return True
    if condition == "docs_approved":
        return _driver_approved(db, invitee_id)
    if condition == "first_order":
        return _first_order_done(db, invitee_id, audience)
    return False


# ---------------------------------------------------------------- акции

def target_campaign(db: Session, audience: str, at: datetime) -> Optional[PromoCampaign]:
    """Самая ранняя НЕразыгранная акция группы, которая кончается после `at`."""
    return (
        db.query(PromoCampaign)
        .filter(PromoCampaign.audience == audience, PromoCampaign.status == "active",
                PromoCampaign.ends_at > at)
        .order_by(PromoCampaign.starts_at, PromoCampaign.id)
        .first()
    )


def current_campaign(db: Session, audience: str) -> Optional[PromoCampaign]:
    """Что показывать в приложении: идущая, иначе ближайшая будущая."""
    return target_campaign(db, audience, _now())


def _ticket_code(audience: str) -> str:
    return ("C-" if audience == "client" else "D-") + secrets.token_hex(4).upper()


def evaluate(db: Session, referral_id: int) -> int:
    """
    Выполнил ли приглашённый условие — если да, выдать билеты. Возвращает
    число выданных билетов. Строка приглашения под FOR UPDATE: два
    одновременных вызова не выдадут билеты дважды.
    """
    ref = db.query(Referral).filter(Referral.id == referral_id).with_for_update().first()
    if ref is None or ref.qualified_at is not None:
        db.rollback()
        return 0
    camp = target_campaign(db, ref.audience, ref.created_at)
    condition = camp.condition if camp else DEFAULT_CONDITION[ref.audience]
    invitee = db.query(User).filter(User.id == ref.invitee_id).first()
    if not _active_user(invitee) or not condition_met(db, ref.invitee_id, ref.audience, condition):
        db.rollback()
        return 0
    count = camp.tickets_per_referral if camp else 1
    ref.qualified_at = _now()
    for _ in range(count):
        db.add(PromoTicket(code=_ticket_code(ref.audience), audience=ref.audience,
                           campaign_id=camp.id if camp else None,
                           user_id=ref.inviter_id, referral_id=ref.id))
    db.commit()
    _notify_ticket(db, ref.inviter_id, count, camp)
    return count


def _notify_ticket(db: Session, user_id: int, count: int, camp: Optional[PromoCampaign]) -> None:
    from app.services import notification_service

    try:
        notification_service.create_localized(
            db, user_id, "promo_ticket", "promo_ticket.title",
            "promo_ticket.body" if camp else "promo_ticket.body_next",
            count=count, campaign=camp.title if camp else "",
        )
    except Exception:  # noqa: BLE001
        logger.exception("promo_ticket notification failed: user=%s", user_id)


def attach_orphans(db: Session, audience: str) -> None:
    """Билеты без акции (акции не было) — в ближайшую неразыгранную."""
    camp = target_campaign(db, audience, _now())
    if camp is None:
        return
    db.query(PromoTicket).filter(PromoTicket.audience == audience, PromoTicket.campaign_id.is_(None)) \
        .update({PromoTicket.campaign_id: camp.id}, synchronize_session=False)
    db.commit()


def move_drawn_leftovers(db: Session, audience: str) -> None:
    """
    Билет попал в акцию, а та уже разыграна (не могло случиться при
    правильном порядке, но лучше перенести, чем потерять).
    """
    drawn = [c.id for c in db.query(PromoCampaign.id).filter(
        PromoCampaign.audience == audience, PromoCampaign.status == "drawn")]
    if not drawn:
        return
    drawn_codes = {w.ticket_code for w in db.query(PromoWinner.ticket_code)}
    snap_codes = set()
    for d in db.query(PromoDraw.snapshot).filter(PromoDraw.campaign_id.in_(drawn)):
        snap_codes.update(t[0] for t in (d.snapshot or []))
    late = db.query(PromoTicket).filter(PromoTicket.campaign_id.in_(drawn)).all()
    nxt = target_campaign(db, audience, _now())
    moved = 0
    for t in late:
        if t.code not in snap_codes and t.code not in drawn_codes:
            t.campaign_id = nxt.id if nxt else None
            moved += 1
    if moved:
        db.commit()


def evaluate_pending(db: Session, audience: Optional[str] = None, inviter_id: Optional[int] = None) -> int:
    """Ленивая проверка всех ещё не засчитанных приглашений."""
    q = db.query(Referral.id).filter(Referral.qualified_at.is_(None))
    if audience:
        q = q.filter(Referral.audience == audience)
    if inviter_id:
        q = q.filter(Referral.inviter_id == inviter_id)
    total = 0
    for (rid,) in q.all():
        try:
            total += evaluate(db, rid)
        except Exception:  # noqa: BLE001
            logger.exception("Referral evaluate failed: %s", rid)
            db.rollback()
    for aud in ([audience] if audience else ["client", "driver"]):
        attach_orphans(db, aud)
    return total


def on_invitee_event(db: Session, invitee_id: int) -> None:
    """Хук: документы одобрены и т.п. — проверить приглашение этого человека."""
    try:
        ref = db.query(Referral.id).filter(Referral.invitee_id == invitee_id,
                                           Referral.qualified_at.is_(None)).first()
        if ref:
            evaluate(db, ref[0])
    except Exception:  # noqa: BLE001
        logger.exception("Referral hook failed: invitee=%s", invitee_id)
        db.rollback()


# ------------------------------------------------------- экран приложения

def mask_phone(phone: str) -> str:
    d = "".join(ch for ch in (phone or "") if ch.isdigit())
    if len(d) != 12:
        return "+998 ** *** ** **"
    return f"+{d[:3]} {d[3:5]} *** ** {d[10:12]}"


def short_name(full_name: str) -> str:
    parts = (full_name or "").split()
    if not parts:
        return "—"
    return parts[0] + (f" {parts[1][0]}." if len(parts) > 1 and parts[1] else "")


def prizes_of(db: Session, campaign_id: int) -> List[PromoPrize]:
    return (db.query(PromoPrize).filter(PromoPrize.campaign_id == campaign_id)
            .order_by(PromoPrize.position, PromoPrize.id).all())


def _prize_dict(p: PromoPrize) -> Dict:
    return {"id": p.id, "title": p.title, "image_url": p.image_url, "quantity": p.quantity}


def campaign_dict(db: Session, c: PromoCampaign) -> Dict:
    return {
        "id": c.id, "audience": c.audience, "title": c.title, "description": c.description,
        "starts_at": c.starts_at.isoformat(), "ends_at": c.ends_at.isoformat(),
        "condition": c.condition, "tickets_per_referral": c.tickets_per_referral,
        "winners_count": c.winners_count, "status": c.status,
        "mode": c.mode or "draw",
        "prizes": [_prize_dict(p) for p in prizes_of(db, c.id)],
    }


def me(db: Session, user: User) -> Dict:
    aud = audience_of(user)
    if aud is None:
        raise HTTPException(403, "Aksiya faqat mijoz va haydovchilar uchun")
    evaluate_pending(db, aud, inviter_id=user.id)
    code = ensure_code(db, user)
    camp = current_campaign(db, aud)
    refs = db.query(Referral).filter(Referral.inviter_id == user.id).all()
    my_tickets = []
    if camp:
        my_tickets = [t.code for t in db.query(PromoTicket.code).filter(
            PromoTicket.user_id == user.id, PromoTicket.campaign_id == camp.id).order_by(PromoTicket.id)]
    waiting = db.query(func.count(PromoTicket.id)).filter(
        PromoTicket.user_id == user.id, PromoTicket.campaign_id.is_(None)).scalar() or 0
    rank, leaders = None, []
    if camp and (camp.mode or "draw") == "leaderboard":
        board = leaderboard(db, camp)
        users = {u.id: u for u in db.query(User).filter(User.id.in_({r[0] for r in board[:5]} or {0}))}
        for i, (uid, pts, _, _) in enumerate(board, start=1):
            if uid == user.id:
                rank = i
            if i <= 5 and uid in users:
                leaders.append({"place": i, "name": short_name(users[uid].full_name or ""),
                                "points": pts, "me": uid == user.id})
    return {
        "audience": aud,
        "code": code,
        "link": invite_link(code),
        "invited": len(refs),
        "confirmed": sum(1 for r in refs if r.qualified_at is not None),
        "tickets": my_tickets,
        "tickets_waiting": int(waiting),
        "campaign": campaign_dict(db, camp) if camp else None,
        "sms_left_today": max(0, SMS_PER_DAY - _sms_today(db, user.id)),
        # leaderboard: ball = chiptalar soni, o'rin va top-5 (ism qisqa)
        "points": len(my_tickets),
        "rank": rank,
        "leaders": leaders,
    }


def public_winners(db: Session, audience: str, limit: int = 5) -> List[Dict]:
    """Прошлые розыгрыши группы: имя и скрытый номер (решение 10.12.2026)."""
    draws = (db.query(PromoDraw).filter(PromoDraw.audience == audience)
             .order_by(PromoDraw.drawn_at.desc()).limit(limit).all())
    out = []
    for d in draws:
        camp = db.query(PromoCampaign).filter(PromoCampaign.id == d.campaign_id).first()
        ws = db.query(PromoWinner).filter(PromoWinner.draw_id == d.id).order_by(PromoWinner.place).all()
        lb = d.algorithm == LEADERBOARD_ALGORITHM
        # leaderboard: snimok — [user_id, ball, vaqt, kod]; g'olibga balini ko'rsatamiz
        pts = {int(r[0]): int(r[1]) for r in (d.snapshot or [])} if lb else {}
        out.append({
            "mode": "leaderboard" if lb else "draw",
            "draw_uid": d.uid,
            "campaign": camp.title if camp else "",
            "drawn_at": d.drawn_at.isoformat(),
            "participants": d.participants_count,
            "tickets": d.tickets_count,
            "winners": [{
                "place": w.place, "name": short_name(w.winner_name), "phone": mask_phone(w.winner_phone),
                "prize": w.prize_title, "ticket": w.ticket_code, "points": pts.get(w.user_id),
            } for w in ws],
        })
    return out


# ------------------------------------------------------------ SMS-приглашение

def _sms_today(db: Session, user_id: int) -> int:
    since = _now() - timedelta(hours=24)
    return db.query(func.count(PromoSmsInvite.id)).filter(
        PromoSmsInvite.user_id == user_id, PromoSmsInvite.created_at >= since).scalar() or 0


def sms_text(inviter: User, code: str) -> str:
    """
    Текст SMS. ДОЛЖЕН совпадать с шаблоном, одобренным в Eskiz, иначе
    Eskiz его отклонит. Меняешь — подай новый шаблон.
    """
    return (f"MoveX GO: {short_name(inviter.full_name)} sizni MoveX GO ilovasiga taklif qildi. "
            f"Yuklab oling: {invite_link(code)}")


def send_sms_invite(db: Session, user: User, phone: str) -> Dict:
    from app.core.config import settings
    from app.utils.phone_utils import to_db_phone

    aud = audience_of(user)
    if aud is None:
        raise HTTPException(403, "Aksiya faqat mijoz va haydovchilar uchun")
    if not _active_user(user) or getattr(user, "is_frozen", False):
        raise HTTPException(403, "Hisobingiz cheklangan")
    p = to_db_phone(phone or "")
    if not (len(p) == 12 and p.startswith("998") and p.isdigit()):
        raise HTTPException(400, "Telefon raqam noto'g'ri")
    if p == user.phone:
        raise HTTPException(400, "O'zingizni taklif qila olmaysiz")
    if db.query(User.id).filter(User.phone == p).first():
        raise HTTPException(409, "Bu raqam MoveX GO'da allaqachon ro'yxatdan o'tgan")
    if _sms_today(db, user.id) >= SMS_PER_DAY:
        raise HTTPException(429, f"Kuniga {SMS_PER_DAY} ta SMS taklif yuborish mumkin")
    recent = _now() - timedelta(days=SMS_SAME_PHONE_DAYS)
    if db.query(PromoSmsInvite.id).filter(PromoSmsInvite.phone == p,
                                          PromoSmsInvite.created_at >= recent).first():
        raise HTTPException(409, "Bu raqamga yaqinda taklif yuborilgan")

    code = ensure_code(db, user)
    row = PromoSmsInvite(user_id=user.id, phone=p, sent=False)
    db.add(row)
    db.commit()
    sent = False
    # Тестовый режим — SMS не уходит (номер в тестах случайный, может быть чужим)
    if not settings.OTP_TEST_MODE:
        try:
            import asyncio

            from app.services.eskiz_service import EskizService

            res = asyncio.run(EskizService(db).send_sms(p, sms_text(user, code)))
            sent = bool(res) and res.get("success", True) is not False
        except Exception:  # noqa: BLE001
            logger.exception("Promo SMS failed: user=%s", user.id)
    else:
        sent = True
    row.sent = sent
    db.commit()
    if not sent:
        raise HTTPException(502, "SMS yuborilmadi, keyinroq urinib ko'ring")
    return {"sent": True, "sms_left_today": max(0, SMS_PER_DAY - _sms_today(db, user.id))}


# ----------------------------------------------------------- админ: акции

def _audit(db: Session, admin_id: Optional[int], action: str, entity_id: Optional[int], payload: Dict) -> None:
    db.add(AdminAction(admin_id=admin_id, action=action, entity="promo", entity_id=entity_id, payload=payload))


def _parse_dt(v) -> datetime:
    if isinstance(v, datetime):
        dt = v
    else:
        try:
            dt = datetime.fromisoformat(str(v))
        except ValueError:
            raise HTTPException(400, "Sana noto'g'ri")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone(timedelta(hours=5)))  # Toshkent
    return dt


def save_campaign(db: Session, data: Dict, admin_id: Optional[int]) -> PromoCampaign:
    aud = data.get("audience")
    if aud not in CONDITIONS:
        raise HTTPException(400, "Auditoriya noto'g'ri")
    title = (data.get("title") or "").strip()
    if not title:
        raise HTTPException(400, "Aksiya nomi kerak")
    starts, ends = _parse_dt(data.get("starts_at")), _parse_dt(data.get("ends_at"))
    if ends <= starts:
        raise HTTPException(400, "Tugash sanasi boshlanishdan keyin bo'lishi kerak")
    cond = data.get("condition") or DEFAULT_CONDITION[aud]
    if cond not in CONDITIONS[aud]:
        raise HTTPException(400, "Bu guruh uchun shart noto'g'ri")
    tpr = int(data.get("tickets_per_referral") or 1)
    wc = int(data.get("winners_count") or 1)
    if not 1 <= tpr <= 100 or not 1 <= wc <= 1000:
        raise HTTPException(400, "Chiptalar 1–100, g'oliblar 1–1000")
    mode = data.get("mode") or "draw"
    if mode not in MODES:
        raise HTTPException(400, "Rejim noto'g'ri")

    cid = data.get("id")
    if cid:
        c = db.query(PromoCampaign).filter(PromoCampaign.id == int(cid)).with_for_update().first()
        if c is None:
            raise HTTPException(404, "Aksiya topilmadi")
        if c.status == "drawn":
            raise HTTPException(409, "Qur'a o'tkazilgan aksiyani o'zgartirib bo'lmaydi")
        if c.audience != aud:
            raise HTTPException(400, "Aksiya guruhini o'zgartirib bo'lmaydi")
    else:
        c = PromoCampaign(audience=aud, created_by=admin_id, status="active")
        db.add(c)

    # Bir guruhda aksiyalar vaqt bo'yicha ustma-ust tushmasin — aks holda
    # chipta qaysi qur'aga tegishli ekani noaniq bo'ladi
    clash = db.query(PromoCampaign).filter(
        PromoCampaign.audience == aud, PromoCampaign.status == "active",
        PromoCampaign.starts_at < ends, PromoCampaign.ends_at > starts,
    )
    if c.id:
        clash = clash.filter(PromoCampaign.id != c.id)
    if clash.first():
        db.rollback()
        raise HTTPException(409, "Bu muddatda shu guruh uchun boshqa aksiya bor")

    c.title, c.description = title, (data.get("description") or "").strip() or None
    c.starts_at, c.ends_at, c.condition = starts, ends, cond
    c.tickets_per_referral, c.winners_count = tpr, wc
    c.mode = mode
    db.flush()
    _audit(db, admin_id, "promo_saved", c.id, {
        "audience": aud, "title": title, "starts_at": starts.isoformat(), "ends_at": ends.isoformat(),
        "condition": cond, "tickets_per_referral": tpr, "winners_count": wc, "mode": mode,
    })
    db.commit()
    db.refresh(c)
    attach_orphans(db, aud)
    return c


def _editable(db: Session, campaign_id: int) -> PromoCampaign:
    c = db.query(PromoCampaign).filter(PromoCampaign.id == campaign_id).first()
    if c is None:
        raise HTTPException(404, "Aksiya topilmadi")
    if c.status == "drawn":
        raise HTTPException(409, "Qur'a o'tkazilgan — sovg'alarni o'zgartirib bo'lmaydi")
    return c


def save_prize(db: Session, campaign_id: int, data: Dict, admin_id: Optional[int]) -> PromoPrize:
    _editable(db, campaign_id)
    title = (data.get("title") or "").strip()
    if not title:
        raise HTTPException(400, "Sovg'a nomi kerak")
    qty = int(data.get("quantity") or 1)
    if not 1 <= qty <= 1000:
        raise HTTPException(400, "Soni 1–1000")
    pid = data.get("id")
    if pid:
        p = db.query(PromoPrize).filter(PromoPrize.id == int(pid), PromoPrize.campaign_id == campaign_id).first()
        if p is None:
            raise HTTPException(404, "Sovg'a topilmadi")
    else:
        p = PromoPrize(campaign_id=campaign_id)
        db.add(p)
    p.title, p.quantity = title, qty
    p.position = int(data.get("position") or 0)
    db.flush()
    _audit(db, admin_id, "promo_prize_saved", campaign_id, {"prize_id": p.id, "title": title, "quantity": qty})
    db.commit()
    db.refresh(p)
    return p


def delete_prize(db: Session, prize_id: int, admin_id: Optional[int]) -> None:
    from app.core import media

    p = db.query(PromoPrize).filter(PromoPrize.id == prize_id).first()
    if p is None:
        raise HTTPException(404, "Sovg'a topilmadi")
    _editable(db, p.campaign_id)
    img = p.image_url
    _audit(db, admin_id, "promo_prize_deleted", p.campaign_id, {"prize_id": p.id, "title": p.title})
    db.delete(p)
    db.commit()
    if img and media.is_own_media(img):
        media.delete_by_url(img)


def set_prize_image(db: Session, prize_id: int, file, admin_id: Optional[int] = None) -> str:
    from app.core import media

    p = db.query(PromoPrize).filter(PromoPrize.id == prize_id).first()
    if p is None:
        raise HTTPException(404, "Sovg'a topilmadi")
    _editable(db, p.campaign_id)
    url = media.save_upload(file, "promo")
    old, p.image_url = p.image_url, url
    db.commit()
    if old and media.is_own_media(old):
        media.delete_by_url(old)
    return url


# ---------------------------------------------------------------- qur'a

def _eligible_tickets(db: Session, c: PromoCampaign) -> List[Tuple[str, int]]:
    """Снимок: (код билета, user_id) только у тех, кто вправе выиграть."""
    rows = (db.query(PromoTicket.code, PromoTicket.user_id)
            .filter(PromoTicket.campaign_id == c.id).all())
    users = {u.id: u for u in db.query(User).filter(User.id.in_({r[1] for r in rows} or {0}))}
    ok_user: Dict[int, bool] = {}
    for uid, u in users.items():
        good = _active_user(u) and audience_of(u) == c.audience
        if good and c.audience == "driver":
            good = _driver_approved(db, uid)
        ok_user[uid] = good
    return sorted(((code, uid) for code, uid in rows if ok_user.get(uid)), key=lambda t: t[0])


def leaderboard(db: Session, c: PromoCampaign) -> List[List]:
    """
    Рейтинг акции: [user_id, баллы, когда набрал (iso), код последнего
    билета] — только те, кто вправе выиграть (как в `_eligible_tickets`).
    Сортировка: баллы ↓, время набора ↑, user_id ↑ — её же повторяет
    `pick_leaders`, поэтому снимок проверяется так же, как у qur'a.
    """
    eligible = {code for code, _ in _eligible_tickets(db, c)}
    rows = (db.query(PromoTicket.code, PromoTicket.user_id, PromoTicket.created_at, PromoTicket.id)
            .filter(PromoTicket.campaign_id == c.id)
            .order_by(PromoTicket.created_at, PromoTicket.id).all())
    agg: Dict[int, List] = {}
    for code, uid, at, _ in rows:
        if code not in eligible:
            continue
        a = agg.setdefault(uid, [uid, 0, "", ""])
        a[1] += 1
        a[2] = at.isoformat()
        a[3] = code
    return pick_leaders(list(agg.values()), len(agg))


def pick_leaders(board: List[List], n: int) -> List[List]:
    return sorted(board, key=lambda r: (-int(r[1]), r[2], int(r[0])))[:n]


def _units(db: Session, c: PromoCampaign) -> List[PromoPrize]:
    out: List[PromoPrize] = []
    for p in prizes_of(db, c.id):
        out.extend([p] * p.quantity)
    return out


def preview(db: Session, campaign_id: int) -> Dict:
    c = db.query(PromoCampaign).filter(PromoCampaign.id == campaign_id).first()
    if c is None:
        raise HTTPException(404, "Aksiya topilmadi")
    if c.status == "active":
        evaluate_pending(db, c.audience)
    tickets = _eligible_tickets(db, c)
    users = {u for _, u in tickets}
    units = len(_units(db, c))
    all_tickets = db.query(func.count(PromoTicket.id)).filter(PromoTicket.campaign_id == c.id).scalar() or 0
    return {
        "campaign_id": c.id,
        "status": c.status,
        "participants": len(users),
        "tickets": len(tickets),
        "tickets_excluded": int(all_tickets) - len(tickets),
        "prize_units": units,
        "winners_planned": min(c.winners_count, units, len(users)),
        "can_draw": c.status == "active" and _now() >= c.ends_at and units > 0 and len(users) > 0,
        "ends_at": c.ends_at.isoformat(),
    }


def snapshot_hash(snapshot: List[List]) -> str:
    raw = json.dumps(snapshot, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(raw.encode()).hexdigest()


def pick_winners(snapshot: List[List], seed_hex: str, n: int) -> List[List]:
    """
    Детерминированный выбор по seed — его и повторяет `verify`.

    Для места k берётся HMAC-SHA256(seed, "k:попытка"); число принимается,
    только если оно меньше наибольшего кратного числу оставшихся билетов
    (rejection sampling — без смещения по модулю). Победитель забирает
    место, все его билеты выбывают.
    """
    key = bytes.fromhex(seed_hex)
    remaining = [list(t) for t in snapshot]
    winners: List[List] = []
    space = 1 << 256
    for place in range(1, n + 1):
        if not remaining:
            break
        m = len(remaining)
        limit = (space // m) * m
        attempt = 0
        while True:
            x = int.from_bytes(hmac.new(key, f"{place}:{attempt}".encode(), hashlib.sha256).digest(), "big")
            if x < limit:
                break
            attempt += 1
        code, uid = remaining[x % m]
        winners.append([code, uid])
        remaining = [t for t in remaining if t[1] != uid]
    return winners


def draw(db: Session, campaign_id: int, admin_id: Optional[int]) -> PromoDraw:
    c = db.query(PromoCampaign).filter(PromoCampaign.id == campaign_id).first()
    if c is None:
        raise HTTPException(404, "Aksiya topilmadi")
    if c.status != "active":
        raise HTTPException(409, "Bu aksiyada qur'a allaqachon o'tkazilgan")
    if _now() < c.ends_at:
        raise HTTPException(409, "Aksiya hali tugamagan — qur'a tugash sanasidan keyin")
    # Oxirgi daqiqada shartni bajarganlar ham hisobga kirsin
    evaluate_pending(db, c.audience)

    c = db.query(PromoCampaign).filter(PromoCampaign.id == campaign_id).with_for_update().first()
    if c.status != "active":
        db.rollback()
        raise HTTPException(409, "Bu aksiyada qur'a allaqachon o'tkazilgan")
    units = _units(db, c)
    if not units:
        db.rollback()
        raise HTTPException(400, "Sovg'alar qo'shilmagan")
    tickets = _eligible_tickets(db, c)
    if not tickets:
        db.rollback()
        raise HTTPException(400, "Ishtirokchilar yo'q")

    participants = len({uid for _, uid in tickets})
    n = min(c.winners_count, len(units), participants)
    if (c.mode or "draw") == "leaderboard":
        # Eng ko'p ball: snimok — butun reyting, g'oliblar — tepadagi n ta
        snapshot = leaderboard(db, c)
        chosen = [[r[3], r[0]] for r in pick_leaders(snapshot, n)]
        algorithm, seed = LEADERBOARD_ALGORITHM, "-"
    else:
        snapshot = [[code, uid] for code, uid in tickets]
        seed = secrets.token_hex(32)
        chosen = pick_winners(snapshot, seed, n)
        algorithm = ALGORITHM

    d = PromoDraw(
        uid=str(uuid.uuid4()), campaign_id=c.id, audience=c.audience, drawn_by=admin_id,
        participants_count=participants, tickets_count=len(tickets), winners_count=len(chosen),
        algorithm=algorithm, snapshot_hash=snapshot_hash(snapshot), snapshot=snapshot, seed=seed,
    )
    db.add(d)
    db.flush()
    users = {u.id: u for u in db.query(User).filter(User.id.in_({uid for _, uid in chosen}))}
    for place, (code, uid) in enumerate(chosen, start=1):
        prize = units[place - 1]
        u = users[uid]
        db.add(PromoWinner(
            draw_id=d.id, campaign_id=c.id, place=place, user_id=uid, ticket_code=code,
            prize_id=prize.id, prize_title=prize.title,
            winner_name=u.full_name or "", winner_phone=u.phone or "",
        ))
    c.status = "drawn"
    _audit(db, admin_id, "promo_draw", c.id, {
        "draw_uid": d.uid, "participants": participants, "tickets": len(tickets),
        "winners": len(chosen), "snapshot_hash": d.snapshot_hash, "algorithm": algorithm,
    })
    db.commit()
    db.refresh(d)
    _notify_winners(db, d, c)
    return d


def _notify_winners(db: Session, d: PromoDraw, c: PromoCampaign) -> None:
    from app.services import notification_service

    for w in db.query(PromoWinner).filter(PromoWinner.draw_id == d.id):
        try:
            notification_service.create_localized(
                db, w.user_id, "promo_won", "promo_won.title", "promo_won.body",
                campaign=c.title, prize=w.prize_title, ticket=w.ticket_code,
            )
        except Exception:  # noqa: BLE001
            logger.exception("promo_won notification failed: winner=%s", w.id)


def verify(db: Session, draw_id: int) -> Dict:
    """Пересчитать результат по сохранённым снимку и seed — совпадает ли."""
    d = db.query(PromoDraw).filter(PromoDraw.id == draw_id).first()
    if d is None:
        raise HTTPException(404, "Qur'a topilmadi")
    hash_ok = snapshot_hash(d.snapshot) == d.snapshot_hash
    stored = [[w.ticket_code, w.user_id] for w in
              db.query(PromoWinner).filter(PromoWinner.draw_id == d.id).order_by(PromoWinner.place)]
    if d.algorithm == LEADERBOARD_ALGORITHM:
        recomputed = [[r[3], r[0]] for r in pick_leaders(d.snapshot, d.winners_count)]
    else:
        recomputed = pick_winners(d.snapshot, d.seed, d.winners_count)
    return {"draw_uid": d.uid, "snapshot_ok": hash_ok, "winners_ok": recomputed == stored,
            "ok": hash_ok and recomputed == stored}


def mark_delivered(db: Session, winner_id: int, admin_id: Optional[int], delivered: bool = True) -> PromoWinner:
    w = db.query(PromoWinner).filter(PromoWinner.id == winner_id).first()
    if w is None:
        raise HTTPException(404, "G'olib topilmadi")
    w.delivered_at = _now() if delivered else None
    w.delivered_by = admin_id if delivered else None
    _audit(db, admin_id, "promo_delivered" if delivered else "promo_undelivered", w.campaign_id,
           {"winner_id": w.id, "ticket": w.ticket_code})
    db.commit()
    db.refresh(w)
    return w
