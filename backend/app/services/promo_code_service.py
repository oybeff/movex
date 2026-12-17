"""
Promokod va blogerlar (Sherzodbek, 17.12.2026):
«buyurtma berayotganda promokod kiritsa 50 000 beriladi … haqiqiy pul va
bonus admin panel orqali ajrata olishi kerak»; «promokod qaysi blogerga
berilishi va statistikani ko'rib turishi uchun botga kod beramiz».

- Promokod = BONUS: `balance_service.credit_bonus` orqali, ya'ni
  `bonus_balance` ga tushadi — kartaga yechib bo'lmaydi, buyurtmaga
  sarflanadi. Haqiqiy pul va bonus balansda alohida turadi.
- Bitta odam umrida bitta promokod (`promo_code_uses.user_id` UNIQUE).
- Bloger botda 6 xonali kod bilan kiradi va faqat O'Z kodlari
  statistikasini ko'radi (`blogger_stats`).
"""
from __future__ import annotations

import re
import secrets
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.models.admin_action import AdminAction
from app.models.promo import Blogger, PromoCode, PromoCodeUse
from app.models.user import User

CODE_RE = re.compile(r"^[A-Z0-9]{3,20}$")
MAX_BONUS = Decimal("10000000")


def normalize(code: Optional[str]) -> str:
    return re.sub(r"\s+", "", (code or "")).upper()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aud_of(user: User) -> str:
    return "driver" if user.role == "owner" else "client"


def uses_count(db: Session, code_id: int) -> int:
    return int(db.query(func.count(PromoCodeUse.id)).filter(PromoCodeUse.code_id == code_id).scalar() or 0)


def _check_usable(db: Session, pc: Optional[PromoCode], user: Optional[User]) -> PromoCode:
    if pc is None or not pc.is_active:
        raise HTTPException(404, "Promokod topilmadi")
    if pc.expires_at is not None and pc.expires_at < _now():
        raise HTTPException(410, "Promokod muddati tugagan")
    if pc.max_uses is not None and uses_count(db, pc.id) >= pc.max_uses:
        raise HTTPException(410, "Promokod limiti tugagan")
    if user is not None:
        if pc.audience != "all" and pc.audience != _aud_of(user):
            raise HTTPException(400, "Bu promokod sizning ilovangiz uchun emas")
        if db.query(PromoCodeUse.id).filter(PromoCodeUse.user_id == user.id).first():
            raise HTTPException(409, "Siz promokoddan allaqachon foydalangansiz")
    return pc


def check(db: Session, user: User, code: str) -> Dict[str, Any]:
    """Ilova: kiritilgan kod ishlaydimi va qancha beradi (hali bermaydi)."""
    pc = _check_usable(db, db.query(PromoCode).filter(PromoCode.code == normalize(code)).first(), user)
    return {"code": pc.code, "bonus_amount": float(pc.bonus_amount)}


def redeem(db: Session, user: User, code: str) -> Dict[str, Any]:
    """Bonus balansga tushadi. Ikki marta bosilsa ham bir marta (UNIQUE + FOR UPDATE)."""
    from app.services import balance_service

    if user.role not in ("client", "owner"):
        raise HTTPException(403, "Faqat mijoz yoki haydovchi")
    pc = (db.query(PromoCode).filter(PromoCode.code == normalize(code)).with_for_update().first())
    _check_usable(db, pc, user)
    use = PromoCodeUse(code_id=pc.id, user_id=user.id, amount=pc.bonus_amount)
    db.add(use)
    try:
        db.flush()
    except Exception:
        db.rollback()
        raise HTTPException(409, "Siz promokoddan allaqachon foydalangansiz")
    lang = (user.language or "uz")
    desc = (f"Promokod {pc.code}" if lang == "uz" else f"Промокод {pc.code}")
    # credit_bonus o'zi commit qiladi — promo_code_uses bilan BITTA tranzaksiyada
    tx = balance_service.credit_bonus(db, user, Decimal(pc.bonus_amount), description=desc, payment_method="promo")
    use.transaction_id = tx.id
    db.commit()
    return {"code": pc.code, "bonus_amount": float(pc.bonus_amount)}


# ------------------------------------------------------------------ admin

def _gen_access_code(db: Session) -> str:
    for _ in range(50):
        c = f"{secrets.randbelow(900000) + 100000}"
        if not db.query(Blogger.id).filter(Blogger.access_code == c).first():
            return c
    raise HTTPException(500, "Kod yaratib bo'lmadi")


def validate_code(d: Dict[str, Any], db: Session, existing_id: Optional[int] = None) -> Dict[str, Any]:
    code = normalize(d.get("code"))
    if not CODE_RE.match(code):
        raise ValueError("Kod: 3–20 ta lotin harf/raqam (masalan ALI50)")
    other = db.query(PromoCode).filter(PromoCode.code == code).first()
    if other is not None and other.id != existing_id:
        raise ValueError(f"{code} kodi allaqachon bor")
    try:
        bonus = Decimal(str(d.get("bonus_amount")))
    except Exception:
        raise ValueError("Bonus summasi son bo'lsin")
    if bonus <= 0 or bonus > MAX_BONUS:
        raise ValueError("Bonus 1 – 10 000 000 so'm")
    aud = d.get("audience") or "client"
    if aud not in ("client", "driver", "all"):
        raise ValueError("Auditoriya: client, driver yoki all")
    mu = d.get("max_uses")
    mu = int(mu) if mu not in (None, "", 0, "0") else None
    if mu is not None and mu < 1:
        raise ValueError("Limit musbat bo'lsin")
    exp = d.get("expires_at")
    if exp in (None, ""):
        exp = None
    else:
        try:
            exp = datetime.fromisoformat(str(exp))
        except ValueError:
            raise ValueError("Muddat sanasi noto'g'ri (YYYY-MM-DD)")
        if exp.tzinfo is None:
            # Sana — Toshkent kuni oxirigacha (UTC da yozilsa, panelda ertangi sana ko'rinardi)
            from zoneinfo import ZoneInfo
            tz = ZoneInfo("Asia/Tashkent")
            exp = exp.replace(hour=23, minute=59, second=59, tzinfo=tz) if exp.hour == 0 and exp.minute == 0 else exp.replace(tzinfo=tz)
    bid = d.get("blogger_id")
    bid = int(bid) if bid not in (None, "", 0, "0") else None
    if bid is not None and db.get(Blogger, bid) is None:
        raise ValueError("Bunday bloger yo'q")
    return {"code": code, "bonus_amount": bonus, "audience": aud, "max_uses": mu, "expires_at": exp,
            "blogger_id": bid, "note": (str(d.get("note")).strip()[:500] if d.get("note") else None),
            "is_active": bool(d.get("is_active", True))}


def save_code(db: Session, admin_id: Optional[int], d: Dict[str, Any], code_id: Optional[int] = None) -> PromoCode:
    try:
        clean = validate_code(d, db, code_id)
    except ValueError as e:
        raise HTTPException(400, str(e))
    pc = db.get(PromoCode, code_id) if code_id else None
    if code_id and pc is None:
        raise HTTPException(404, "Promokod topilmadi")
    if pc is None:
        pc = PromoCode(created_by=admin_id)
        db.add(pc)
    for k, v in clean.items():
        setattr(pc, k, v)
    db.flush()
    db.add(AdminAction(admin_id=admin_id, action="promo_code_save", entity="promo_code", entity_id=pc.id,
                       payload={k: (str(v) if isinstance(v, (Decimal, datetime)) else v) for k, v in clean.items()}))
    db.commit()
    return pc


def save_blogger(db: Session, admin_id: Optional[int], d: Dict[str, Any], blogger_id: Optional[int] = None) -> Blogger:
    name = (d.get("name") or "").strip()
    if not name or len(name) > 100:
        raise HTTPException(400, "Bloger ismi 1–100 belgi")
    b = db.get(Blogger, blogger_id) if blogger_id else None
    if blogger_id and b is None:
        raise HTTPException(404, "Bloger topilmadi")
    if b is None:
        b = Blogger(access_code=_gen_access_code(db))
        db.add(b)
    b.name = name
    b.phone = (d.get("phone") or "").strip()[:20] or None
    b.telegram = (d.get("telegram") or "").strip().lstrip("@")[:64] or None
    b.note = (d.get("note") or "").strip()[:500] or None
    if "is_active" in d:
        b.is_active = bool(d["is_active"])
    db.flush()
    db.add(AdminAction(admin_id=admin_id, action="blogger_save", entity="blogger", entity_id=b.id,
                       payload={"name": b.name}))
    db.commit()
    return b


def code_stats(db: Session, code_ids: List[int]) -> Dict[int, Dict[str, Any]]:
    """Har bir kod: nechta odam oldi, nechtasi buyurtma qildi, buyurtmalar summasi."""
    if not code_ids:
        return {}
    rows = db.execute(text("""
        SELECT u.code_id,
               COUNT(*) AS users,
               COALESCE(SUM(u.amount), 0) AS bonus,
               COUNT(*) FILTER (WHERE COALESCE(o.cnt, 0) + COALESCE(f.cnt, 0) > 0) AS ordered,
               COALESCE(SUM(o.cnt), 0) + COALESCE(SUM(f.cnt), 0) AS orders,
               COALESCE(SUM(o.total), 0) + COALESCE(SUM(f.total), 0) AS revenue
        FROM promo_code_uses u
        LEFT JOIN (SELECT user_id, COUNT(*) cnt, SUM(total_amount) total FROM orders
                   WHERE status = 'completed' GROUP BY user_id) o ON o.user_id = u.user_id
        LEFT JOIN (SELECT client_id, COUNT(*) cnt, SUM(price) total FROM freight_orders
                   WHERE status = 'done' GROUP BY client_id) f ON f.client_id = u.user_id
        WHERE u.code_id = ANY(:ids)
        GROUP BY u.code_id
    """), {"ids": list(code_ids)}).fetchall()
    out = {cid: {"users": 0, "bonus": 0.0, "ordered": 0, "orders": 0, "revenue": 0.0} for cid in code_ids}
    for r in rows:
        out[r[0]] = {"users": int(r[1]), "bonus": float(r[2]), "ordered": int(r[3]),
                     "orders": int(r[4]), "revenue": float(r[5])}
    return out


def blogger_stats(db: Session, blogger: Blogger) -> Dict[str, Any]:
    codes = db.query(PromoCode).filter(PromoCode.blogger_id == blogger.id).order_by(PromoCode.id).all()
    st = code_stats(db, [c.id for c in codes])
    items = [{"code": c.code, "bonus": float(c.bonus_amount), "active": bool(c.is_active), **st[c.id]} for c in codes]
    total = {k: sum(i[k] for i in items) for k in ("users", "ordered", "orders", "revenue", "bonus")}
    return {"blogger": blogger.name, "codes": items, "total": total}


def blogger_by_access_code(db: Session, code: str) -> Optional[Blogger]:
    code = (code or "").strip()
    if not re.fullmatch(r"\d{6}", code):
        return None
    return db.query(Blogger).filter(Blogger.access_code == code, Blogger.is_active.is_(True)).first()
