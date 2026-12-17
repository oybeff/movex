"""
Admin panel AI yordamchisi (Sherzodbek, 13.12.2026: «AI ham qo'shib qo'ying
admin panelga»; 17.12.2026: «gemini ni keng funksiyali qib qoya qolin push
xabar yuborish sms yuborish mijozlarga aksiyalarni yaratishda yordam»,
«depozitlarni ham boshqarishni»).

Model — **Claude Haiku 5.5** (Anthropic API, 17.12.2026 — Gemini o'rniga,
egasining qarori: arzon model). Kalit `ANTHROPIC_API_KEY`, model
`ANTHROPIC_MODEL` — faqat backend/.env da.

Ikki bosqich, va bu muhim:
1. `chat` — AI katalog, tariflar, mashinalar, promokodlar va statistikani
   O'QIYDI (darhol), lekin hech narsani o'zi o'zgartirmaydi va yubormaydi:
   yozuvchi asboblar faqat «taklif» yig'adi.
2. `apply` — admin «Tasdiqlash» bosgandan keyin taklif shu yerda QAYTA
   tekshirilib bajariladi (bazaga yozish, push, SMS) va `admin_actions`ga
   tushadi.

AI hech qachon foydalanuvchi balansi, buyurtmalar va to'lovlarga tegmaydi.
"""
from __future__ import annotations

import json
import logging
import re
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core import catalog as catalog_core
from app.core.config import settings
from app.models.admin_action import AdminAction
from app.models.catalog import DeliveryVehicleRow, EquipmentCatalogType
from app.models.tariff import TARIFF_TIERS, Tariff

from app.models.catalog import EquipmentService
from app.models.promo import Blogger, PromoCode

logger = logging.getLogger(__name__)

MAX_TURNS = 10
PACKAGE_HOURS = {"fast": 6, "day": 12}  # tariffs.php bilan bir xil
CODE_RE = re.compile(r"^[a-z][a-z0-9_]{1,38}$")
SMS_MAX_RECIPIENTS = 1000
SERVICE_UNITS = ("fixed", "meter", "hour", "piece", "km")

SYSTEM = """Sen MoveX GO admin panelidagi yordamchisan (qurilish texnikasi ijarasi va yuk tashish, O'zbekiston).
Admin bilan u yozgan tilda (o'zbek yoki rus) qisqa va aniq gaplash.

Nima qila olasan (o'qish — darhol, o'zgartirish — faqat TAKLIF):
- katalog: texnika turlari (kategoriyalar), guruhlar, tariflar, yuk mashinalari narxlari;
- naqd buyurtma garovi (depozit): har bir texnika turi uchun alohida yoki umumiy;
- qo'shimcha xizmatlar: masalan assenizator — 3 m shlanka standart (included_qty=3), har ortiq metr 15 000 (unit=meter, price=15000);
- promokodlar va blogerlar: promokod kiritgan mijozga bonus tushadi (yechib bo'lmaydigan bonus balans);
- push xabarlar (mijozlar/haydovchilarga) va SMS xabarlar;
- statistika: foydalanuvchilar, buyurtmalar, promokodlar.

Qoidalar:
- Avval tegishli list_* yoki get_stats asbobi bilan hozirgi holatni ko'r, keyin taklif qil. Kodni o'ylab topma — bor kodni ishlat.
- Yangi tur kodi lotin kichik harf, raqam va _ (masalan vacuum_truck). Ikkala tilda nom yoz.
- Narxlar so'mda, butun son. Tariflar: econom — 1 soat narxi; fast va day — PAKET narxi (fast 6 soat, day 12 soat).
  Yuk mashinasi: km — base_fee + price_per_km; soatbay — price_per_hour.
- Narx, bonus summasi yoki matnni admin aytmagan bo'lsa — o'zing to'qib chiqarma, so'ra.
  Push/SMS/aksiya matnini esa admin so'rasa chiroyli qilib o'zing yozib ber (o'zbek lotin va rus tilida).
- Push: sarlavha 65, matn 240 belgigacha. SMS: Eskiz faqat oldindan tasdiqlangan shablonga mos matnni yuboradi —
  buni adminga eslat; SMS pullik, shuning uchun auditoriyani aniq so'ra.
- Taklif qilingan amallar admin «Tasdiqlash»ni bosmaguncha bajarilMAYDI. Javob oxirida nima taklif qilganingni
  bir-ikki qatorda ayt va tasdiqlashni so'ra.
- Foydalanuvchi balansi, buyurtmalar, to'lovlar, bloklash — sening ishing emas; bunday so'rovga buni ochiq ayt.
- Javobni ODDIY MATNDA yoz: markdown (**, #, jadval) ishlatma — admin panel uni ko'rsatmaydi.
- O'zgarmaydigan maydonga JSON null ber (\"null\" matnini emas). Texnik tafsilotlar (null, kodlar) haqida adminga gapirma."""


def _nullable(t: str) -> Dict[str, Any]:
    return {"type": [t, "null"]}


TOOLS: List[Dict[str, Any]] = [
    {
        "name": "list_catalog",
        "description": "Hozirgi katalog: texnika turlari (kod, nomlar, guruh, yoqilganmi, garov), tariflar, "
                       "qo'shimcha xizmatlar va yuk mashinalari narxlari. O'zgartirish taklif qilishdan oldin chaqir.",
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "list_promo",
        "description": "Promokodlar (bonus, limit, muddat, bloger, nechta odam ishlatgani, buyurtmalar) va blogerlar ro'yxati.",
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "get_stats",
        "description": "Statistika: mijozlar va haydovchilar soni, bugungi/7 kunlik ro'yxatdan o'tganlar, "
                       "tekshiruvdagi hujjatlar, bugungi buyurtmalar, push qurilmasi borlar soni.",
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "propose_catalog_type",
        "description": "Texnika turini (kategoriyani) qo'shish yoki o'zgartirishni TAKLIF qilish. Bor kod — o'zgartirish, "
                       "yangi kod — qo'shish. Faqat o'zgaradigan maydonlarni ber, qolganlari null.",
        "input_schema": {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "lotin kichik harf, raqam, _"},
                "name_uz": _nullable("string"),
                "name_ru": _nullable("string"),
                "group_code": {"type": ["string", "null"], "description": "guruh: " + ", ".join(sorted(catalog_core.GROUP_CODES))},
                "subtitle_uz": _nullable("string"),
                "subtitle_ru": _nullable("string"),
                "is_enabled": _nullable("boolean"),
            },
            "required": ["code", "name_uz", "name_ru", "group_code", "subtitle_uz", "subtitle_ru", "is_enabled"],
            "additionalProperties": False,
        },
    },
    {
        "name": "propose_tariff",
        "description": "Texnika turi uchun tarif narxini TAKLIF qilish. econom — 1 soat narxi; fast/day — paket narxi. "
                       "price null — shu tarifni o'chirish.",
        "input_schema": {
            "type": "object",
            "properties": {
                "equipment_type": {"type": "string"},
                "tier": {"type": "string", "enum": list(TARIFF_TIERS)},
                "price": _nullable("integer"),
                "min_hours": {"type": ["integer", "null"], "description": "faqat econom, 1–24"},
            },
            "required": ["equipment_type", "tier", "price", "min_hours"],
            "additionalProperties": False,
        },
    },
    {
        "name": "propose_vehicle_price",
        "description": "Yuk mashinasi (Labo, Porter, Gazel…) narxini yoki yoqilganini TAKLIF qilish. "
                       "Faqat o'zgaradigan maydonlarni ber, qolganlari null.",
        "input_schema": {
            "type": "object",
            "properties": {
                "code": {"type": "string"},
                "price_mode": {"type": ["string", "null"], "description": "km yoki hour"},
                "base_fee": _nullable("integer"),
                "price_per_km": _nullable("integer"),
                "price_per_hour": _nullable("integer"),
                "min_hours": _nullable("integer"),
                "is_enabled": _nullable("boolean"),
            },
            "required": ["code", "price_mode", "base_fee", "price_per_km", "price_per_hour", "min_hours", "is_enabled"],
            "additionalProperties": False,
        },
    },
    {
        "name": "propose_deposit",
        "description": "Naqd buyurtma garovini (depozit) TAKLIF qilish. equipment_types — texnika turi kodlari; "
                       "[\"default\"] — umumiy garov (alohida qo'yilmagan turlar uchun). amount — so'm (0 = garovsiz); "
                       "null — turdan alohida garovni olib tashlab, umumiyga qaytarish.",
        "input_schema": {
            "type": "object",
            "properties": {
                "equipment_types": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 60},
                "amount": _nullable("integer"),
            },
            "required": ["equipment_types", "amount"],
            "additionalProperties": False,
        },
    },
    {
        "name": "propose_service",
        "description": "Qo'shimcha xizmatni qo'shish yoki o'zgartirishni TAKLIF qilish (id null — yangi). "
                       "unit: fixed (bir martalik), meter, hour, piece, km. included_qty — narxga kirgan miqdor "
                       "(masalan 3 m shlanka standart), undan oshgani har birligi price so'm.",
        "input_schema": {
            "type": "object",
            "properties": {
                "id": _nullable("integer"),
                "equipment_type": {"type": "string"},
                "name_uz": {"type": "string"},
                "name_ru": {"type": "string"},
                "unit": {"type": "string", "enum": list(SERVICE_UNITS)},
                "price": {"type": "integer"},
                "included_qty": {"type": "integer"},
                "is_enabled": {"type": "boolean"},
            },
            "required": ["id", "equipment_type", "name_uz", "name_ru", "unit", "price", "included_qty", "is_enabled"],
            "additionalProperties": False,
        },
    },
    {
        "name": "propose_blogger",
        "description": "Yangi blogerni qo'shishni TAKLIF qilish. Tasdiqlangach unga 6 xonali kod beriladi — "
                       "bloger @movexgo_bot ga shu kodni yuborib o'z promokodlari statistikasini ko'radi.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "phone": _nullable("string"),
                "telegram": _nullable("string"),
            },
            "required": ["name", "phone", "telegram"],
            "additionalProperties": False,
        },
    },
    {
        "name": "propose_promo_code",
        "description": "Promokod yaratishni TAKLIF qilish. Mijoz kodni kiritsa bonus_amount so'm bonus balansiga tushadi "
                       "(kartaga yechib bo'lmaydi, faqat buyurtmaga). Bitta odam umrida bitta promokod. "
                       "blogger_name — bor yoki shu taklifda qo'shilayotgan bloger ismi (null — blogersiz).",
        "input_schema": {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "3–20 lotin harf/raqam, masalan ALI50"},
                "bonus_amount": {"type": "integer"},
                "audience": {"type": "string", "enum": ["client", "driver", "all"]},
                "blogger_name": _nullable("string"),
                "max_uses": {"type": ["integer", "null"], "description": "null — cheksiz"},
                "expires_at": {"type": ["string", "null"], "description": "YYYY-MM-DD yoki null"},
            },
            "required": ["code", "bonus_amount", "audience", "blogger_name", "max_uses", "expires_at"],
            "additionalProperties": False,
        },
    },
    {
        "name": "propose_push",
        "description": "Push xabar yuborishni TAKLIF qilish. role: all | client | driver. active_days — oxirgi N kunda "
                       "ilovaga kirganlar (null — hammasi). send_at — 'now' yoki 'YYYY-MM-DD HH:MM' (Toshkent vaqti). "
                       "Tungi 22–08 da yuborilmaydi, 08:00 ga suriladi.",
        "input_schema": {
            "type": "object",
            "properties": {
                "title_uz": {"type": "string"},
                "body_uz": {"type": "string"},
                "title_ru": _nullable("string"),
                "body_ru": _nullable("string"),
                "role": {"type": "string", "enum": ["all", "client", "driver"]},
                "active_days": _nullable("integer"),
                "send_at": {"type": "string"},
            },
            "required": ["title_uz", "body_uz", "title_ru", "body_ru", "role", "active_days", "send_at"],
            "additionalProperties": False,
        },
    },
    {
        "name": "propose_sms",
        "description": "SMS yuborishni TAKLIF qilish (Eskiz orqali, pullik). role: client | driver | all; active_days — "
                       "oxirgi N kunda faol bo'lganlar (null — hammasi); limit — ko'pi bilan nechta odamga (1–1000). "
                       "Matn Eskizda tasdiqlangan shablonga mos bo'lishi shart, aks holda Eskiz rad etadi.",
        "input_schema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "role": {"type": "string", "enum": ["all", "client", "driver"]},
                "active_days": _nullable("integer"),
                "limit": {"type": "integer"},
            },
            "required": ["text", "role", "active_days", "limit"],
            "additionalProperties": False,
        },
    },
]


# ------------------------------------------------------------------ o'qish

def _num(v) -> Optional[int]:
    return int(v) if v is not None else None


def _default_deposit(db: Session) -> int:
    from app.services.request_service import CASH_DEPOSIT_KEY
    from app.models.app_settings import AppSettings

    row = db.query(AppSettings).filter(AppSettings.key == CASH_DEPOSIT_KEY).first()
    try:
        return int(Decimal(str(row.value))) if row is not None and row.value is not None else 0
    except Exception:
        return 0


def snapshot(db: Session) -> Dict[str, Any]:
    tariffs: Dict[str, Dict[str, Any]] = {}
    for t in db.query(Tariff).filter(Tariff.is_active.is_(True)).all():
        tariffs.setdefault(t.equipment_type, {})[t.tier] = {
            "price": _num(t.package_price if t.package_price is not None else t.price_per_hour),
            "min_hours": t.min_hours,
        }
    services: Dict[str, List[Dict[str, Any]]] = {}
    for sv in db.query(EquipmentService).order_by(EquipmentService.sort_order, EquipmentService.id).all():
        services.setdefault(sv.equipment_type, []).append(
            {"id": sv.id, "name_uz": sv.name_uz, "name_ru": sv.name_ru, "unit": sv.unit, "price": _num(sv.price),
             "included_qty": sv.included_qty, "enabled": bool(sv.is_enabled)})
    types = [
        {"code": r.code, "name_uz": r.name_uz, "name_ru": r.name_ru, "group": r.group_code,
         "enabled": bool(r.is_enabled), "cash_deposit": _num(r.cash_deposit),
         "tariffs": tariffs.get(r.code, {}), "services": services.get(r.code, [])}
        for r in db.query(EquipmentCatalogType).order_by(EquipmentCatalogType.sort_order).all()
    ]
    vehicles = [
        {"code": v.code, "name": v.name, "capacity_kg": v.capacity_kg, "enabled": bool(v.is_enabled),
         "price_mode": v.price_mode, "base_fee": _num(v.base_fee), "price_per_km": _num(v.price_per_km),
         "price_per_hour": _num(v.price_per_hour), "min_hours": v.min_hours}
        for v in db.query(DeliveryVehicleRow).order_by(DeliveryVehicleRow.sort_order).all()
    ]
    return {"groups": [g["code"] for g in catalog_core.GROUPS], "default_cash_deposit": _default_deposit(db),
            "types": types, "vehicles": vehicles,
            "note": "cash_deposit null — umumiy garov (default_cash_deposit) ishlaydi"}


def promo_snapshot(db: Session) -> Dict[str, Any]:
    from app.services import promo_code_service

    codes = db.query(PromoCode).order_by(PromoCode.id.desc()).limit(100).all()
    st = promo_code_service.code_stats(db, [c.id for c in codes])
    bl = {b.id: b for b in db.query(Blogger).all()}
    return {
        "promo_codes": [
            {"code": c.code, "bonus": _num(c.bonus_amount), "audience": c.audience, "active": bool(c.is_active),
             "max_uses": c.max_uses, "expires_at": c.expires_at.date().isoformat() if c.expires_at else None,
             "blogger": bl[c.blogger_id].name if c.blogger_id in bl else None, **st[c.id]}
            for c in codes],
        "bloggers": [{"name": b.name, "telegram": b.telegram, "active": bool(b.is_active),
                      "bot_connected": b.tg_chat_id is not None} for b in bl.values()],
    }


def stats(db: Session) -> Dict[str, Any]:
    from sqlalchemy import text

    row = db.execute(text("""
        SELECT COUNT(*) FILTER (WHERE role = 'client'),
               COUNT(*) FILTER (WHERE role = 'owner'),
               COUNT(*) FILTER (WHERE role = 'client' AND created_at >= CURRENT_DATE),
               COUNT(*) FILTER (WHERE role = 'owner' AND created_at >= CURRENT_DATE),
               COUNT(*) FILTER (WHERE role = 'client' AND created_at >= CURRENT_DATE - INTERVAL '6 days'),
               COUNT(*) FILTER (WHERE role = 'owner' AND created_at >= CURRENT_DATE - INTERVAL '6 days')
        FROM users WHERE phone NOT LIKE 'deleted-%'""")).first()
    orders_today = db.execute(text(
        "SELECT (SELECT COUNT(*) FROM orders WHERE created_at >= CURRENT_DATE)"
        " + (SELECT COUNT(*) FROM freight_orders WHERE created_at >= CURRENT_DATE)"
        " + (SELECT COUNT(*) FROM material_orders WHERE created_at >= CURRENT_DATE)")).scalar() or 0
    pending_docs = db.execute(text(
        "SELECT COUNT(DISTINCT user_id) FROM driver_documents WHERE status = 'pending'")).scalar() or 0
    devices = db.execute(text("SELECT COUNT(DISTINCT user_id) FROM device_tokens")).scalar() or 0
    return {"clients": row[0], "drivers": row[1], "clients_today": row[2], "drivers_today": row[3],
            "clients_7d": row[4], "drivers_7d": row[5], "orders_today": int(orders_today),
            "drivers_docs_pending": int(pending_docs), "users_with_push_device": int(devices)}


# ------------------------------------------------------------------ tekshirish

def _int(v, field: str, lo: int = 0, hi: int = 1_000_000_000, allow_none: bool = False) -> Optional[int]:
    if v is None:
        if allow_none:
            return None
        raise ValueError(f"{field} kerak")
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if not isinstance(v, int) or isinstance(v, bool) or not lo <= v <= hi:
        raise ValueError(f"{field}: {lo}–{hi} oralig'idagi butun son bo'lsin")
    return v


def _validate(db: Session, kind: str, a: Dict[str, Any], ctx: Optional[Dict[str, set]] = None) -> Dict[str, Any]:
    """Taklifni tekshiradi va tozalangan ko'rinishini qaytaradi; xato — ValueError.
    ctx — shu to'plamda yangi qo'shilayotgan narsalar: {"types": kodlar, "bloggers": ismlar}."""
    ctx = ctx if ctx is not None else {"types": set(), "bloggers": set()}
    new_types = ctx.setdefault("types", set())

    def price(v, field):
        if v is None:
            return None
        return _int(v, field, 1)

    def type_exists(code: str) -> bool:
        return code in new_types or db.get(EquipmentCatalogType, code) is not None

    if kind == "catalog_type":
        code = str(a.get("code") or "").strip().lower()
        if not CODE_RE.match(code):
            raise ValueError("Kod — lotin kichik harflar, raqam va _")
        row = db.get(EquipmentCatalogType, code)
        out: Dict[str, Any] = {"code": code}
        for f, lim in (("name_uz", 100), ("name_ru", 100), ("subtitle_uz", 150), ("subtitle_ru", 150)):
            v = a.get(f)
            if isinstance(v, str) and v.strip().lower() in ("null", "none"):
                v = None
            if v is not None:
                v = str(v).strip()
                if len(v) > lim:
                    raise ValueError(f"{f} {lim} belgigacha")
                out[f] = v
        if a.get("group_code") is not None:
            if a["group_code"] not in catalog_core.GROUP_CODES:
                raise ValueError("Noma'lum guruh")
            out["group_code"] = a["group_code"]
        if a.get("is_enabled") is not None:
            out["is_enabled"] = bool(a["is_enabled"])
        if row is None and (not out.get("name_uz") or not out.get("name_ru")):
            raise ValueError("Yangi tur uchun ikkala tilda nom kerak")
        out["new"] = row is None
        return out

    if kind == "tariff":
        et = str(a.get("equipment_type") or "")
        if not type_exists(et):
            raise ValueError(f"Bunday texnika turi yo'q: {et}")
        tier = a.get("tier")
        if tier not in TARIFF_TIERS:
            raise ValueError("Tarif: econom, fast yoki day")
        mh = _int(a.get("min_hours"), "Eng kam soat", 1, 24, allow_none=True)
        return {"equipment_type": et, "tier": tier, "price": price(a.get("price"), "Narx"), "min_hours": mh}

    if kind == "vehicle":
        code = str(a.get("code") or "")
        if db.get(DeliveryVehicleRow, code) is None:
            raise ValueError(f"Bunday mashina yo'q: {code}")
        out = {"code": code}
        if a.get("price_mode") is not None:
            if a["price_mode"] not in ("km", "hour"):
                raise ValueError("Rejim: km yoki hour")
            out["price_mode"] = a["price_mode"]
        if a.get("base_fee") is not None:
            out["base_fee"] = _int(a["base_fee"], "base_fee", 0)
        for f in ("price_per_km", "price_per_hour"):
            if a.get(f) is not None:
                out[f] = price(a[f], f)
        if a.get("min_hours") is not None:
            out["min_hours"] = _int(a["min_hours"], "Eng kam soat", 1, 24)
        if a.get("is_enabled") is not None:
            out["is_enabled"] = bool(a["is_enabled"])
        if len(out) == 1:
            raise ValueError("O'zgaradigan maydon yo'q")
        return out

    if kind == "deposit":
        types = [str(x).strip() for x in (a.get("equipment_types") or []) if str(x).strip()]
        if not types or len(types) > 60:
            raise ValueError("Texnika turlari ro'yxati bo'sh")
        for t in types:
            if t != "default" and not type_exists(t):
                raise ValueError(f"Bunday texnika turi yo'q: {t}")
        amount = _int(a.get("amount"), "Garov", 0, 50_000_000, allow_none=True)
        if amount is None and "default" in types:
            raise ValueError("Umumiy garovga summa kerak (0 — garovsiz)")
        return {"equipment_types": sorted(set(types)), "amount": amount}

    if kind == "service":
        sid = a.get("id")
        sid = _int(sid, "id", 1, allow_none=True) if sid is not None else None
        if sid is not None and db.get(EquipmentService, sid) is None:
            raise ValueError(f"Bunday xizmat yo'q: #{sid}")
        et = str(a.get("equipment_type") or "")
        if not type_exists(et):
            raise ValueError(f"Bunday texnika turi yo'q: {et}")
        nu, nr = str(a.get("name_uz") or "").strip(), str(a.get("name_ru") or "").strip()
        if not nu or not nr or len(nu) > 100 or len(nr) > 100:
            raise ValueError("Xizmat nomi ikkala tilda, 100 belgigacha")
        unit = a.get("unit")
        if unit not in SERVICE_UNITS:
            raise ValueError("Birlik: " + ", ".join(SERVICE_UNITS))
        return {"id": sid, "equipment_type": et, "name_uz": nu, "name_ru": nr, "unit": unit,
                "price": _int(a.get("price"), "Narx", 1), "included_qty": _int(a.get("included_qty") or 0, "Kirgan miqdor", 0, 1000),
                "is_enabled": bool(a.get("is_enabled", True))}

    if kind == "blogger":
        name = str(a.get("name") or "").strip()
        if not name or len(name) > 100:
            raise ValueError("Bloger ismi 1–100 belgi")
        if db.query(Blogger.id).filter(Blogger.name.ilike(name)).first() or name.lower() in ctx.get("bloggers", set()):
            raise ValueError(f"«{name}» nomli bloger allaqachon bor")
        return {"name": name, "phone": (str(a.get("phone") or "").strip()[:20] or None),
                "telegram": (str(a.get("telegram") or "").strip().lstrip("@")[:64] or None)}

    if kind == "promo_code":
        from app.services import promo_code_service

        bname = (str(a.get("blogger_name") or "").strip() or None)
        if bname and not (db.query(Blogger.id).filter(Blogger.name.ilike(bname)).first()
                          or bname.lower() in ctx.get("bloggers", set())):
            raise ValueError(f"«{bname}» nomli bloger yo'q — avval propose_blogger bilan qo'shing")
        clean = promo_code_service.validate_code(
            {"code": a.get("code"), "bonus_amount": a.get("bonus_amount"), "audience": a.get("audience"),
             "max_uses": a.get("max_uses"), "expires_at": a.get("expires_at")}, db)
        if clean["code"] in ctx.setdefault("codes", set()):
            raise ValueError(f"{clean['code']} kodi bu taklifda ikki marta")
        return {"code": clean["code"], "bonus_amount": int(clean["bonus_amount"]), "audience": clean["audience"],
                "max_uses": clean["max_uses"],
                "expires_at": clean["expires_at"].date().isoformat() if clean["expires_at"] else None,
                "blogger_name": bname}

    if kind == "push":
        from app.services import push_campaign_service as pcs

        content = pcs._validate_content(a)  # HTTPException → ValueError pastda
        aud = pcs.normalize_audience({"role": a.get("role") or "all", "active_days": a.get("active_days")})
        send_at = str(a.get("send_at") or "now").strip()
        if send_at != "now":
            from datetime import datetime
            try:
                datetime.fromisoformat(send_at.replace(" ", "T"))
            except ValueError:
                raise ValueError("send_at: 'now' yoki 'YYYY-MM-DD HH:MM'")
        return {**content, "role": aud["role"], "active_days": aud["active_days"], "send_at": send_at}

    if kind == "sms":
        txt = str(a.get("text") or "").strip()
        if not txt or len(txt) > 670:
            raise ValueError("SMS matni 1–670 belgi")
        role = a.get("role") or "client"
        if role not in ("all", "client", "driver"):
            raise ValueError("role: all, client yoki driver")
        days = _int(a.get("active_days"), "Faollik kunlari", 1, 365, allow_none=True)
        limit = _int(a.get("limit"), "Limit", 1, SMS_MAX_RECIPIENTS)
        return {"text": txt, "role": role, "active_days": days, "limit": limit}

    raise ValueError("Noma'lum amal")


def _validate_safe(db: Session, kind: str, a: Dict[str, Any], ctx: Dict[str, set]) -> Dict[str, Any]:
    try:
        d = _validate(db, kind, a, ctx)
    except HTTPException as e:  # push/promo validatorlari HTTPException tashlaydi
        raise ValueError(str(e.detail))
    if kind == "catalog_type" and d.get("new"):
        ctx.setdefault("types", set()).add(d["code"])
    if kind == "blogger":
        ctx.setdefault("bloggers", set()).add(d["name"].lower())
    if kind == "promo_code":
        ctx.setdefault("codes", set()).add(d["code"])
    return d


_KIND_BY_TOOL = {"propose_catalog_type": "catalog_type", "propose_tariff": "tariff",
                 "propose_vehicle_price": "vehicle", "propose_deposit": "deposit", "propose_service": "service",
                 "propose_blogger": "blogger", "propose_promo_code": "promo_code", "propose_push": "push",
                 "propose_sms": "sms"}


# ------------------------------------------------------------------ suhbat

def _client():
    if not settings.ANTHROPIC_API_KEY:
        raise HTTPException(503, "ANTHROPIC_API_KEY backend/.env da yo'q — AI yordamchi o'chiq")
    import anthropic

    return anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY, timeout=90.0, max_retries=2)


def _call(client, messages: List[Dict[str, Any]]):
    import anthropic

    try:
        return client.messages.create(
            model=settings.ANTHROPIC_MODEL,
            max_tokens=8000,
            system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
            tools=TOOLS,
            messages=messages,
            output_config={"effort": "low"},
        )
    except anthropic.AuthenticationError:
        raise HTTPException(503, "ANTHROPIC_API_KEY noto'g'ri")
    except anthropic.RateLimitError:
        raise HTTPException(429, "AI limiti — birozdan keyin urinib ko'ring")
    except anthropic.APIStatusError as e:
        logger.warning("admin_ai: Claude %s %s", e.status_code, str(e)[:500])
        if "credit balance" in str(e).lower():
            raise HTTPException(402, "Claude API hisobida mablag' tugagan")
        raise HTTPException(502, "AI javob bermadi")
    except anthropic.APIConnectionError:
        raise HTTPException(502, "AI bilan aloqa yo'q")


def _run_tool(db: Session, name: str, args: Dict[str, Any], proposals: List[Dict[str, Any]],
              ctx: Dict[str, set]) -> Any:
    if name == "list_catalog":
        return snapshot(db)
    if name == "list_promo":
        return promo_snapshot(db)
    if name == "get_stats":
        return stats(db)
    if name in _KIND_BY_TOOL:
        kind = _KIND_BY_TOOL[name]
        d = _validate_safe(db, kind, dict(args or {}), ctx)
        proposals.append({"kind": kind, "data": d, "summary": summarize(kind, d)})
        return "Taklif yozildi, admin tasdiqlashini kutadi: " + proposals[-1]["summary"]
    raise ValueError("Noma'lum asbob")


def chat(db: Session, history: List[Dict[str, str]]) -> Dict[str, Any]:
    """history — [{role: user|assistant, text}], oxirgisi admin xabari.
    Qaytaradi: {reply, proposals: [{kind, data, summary}]}."""
    messages: List[Dict[str, Any]] = []
    for h in history[-20:]:
        role = "assistant" if h.get("role") == "assistant" else "user"
        txt = str(h.get("text") or "").strip()[:4000]
        if not txt:
            continue
        if messages and messages[-1]["role"] == role:
            messages[-1]["content"] += "\n\n" + txt
        else:
            messages.append({"role": role, "content": txt})
    while messages and messages[0]["role"] != "user":
        messages.pop(0)
    if not messages or messages[-1]["role"] != "user":
        raise HTTPException(400, "Xabar bo'sh")

    client = _client()
    proposals: List[Dict[str, Any]] = []
    ctx: Dict[str, set] = {"types": set(), "bloggers": set(), "codes": set()}
    reply = ""
    for _ in range(MAX_TURNS):
        resp = _call(client, messages)
        if resp.stop_reason == "refusal":
            reply = "Bu so'rovni bajara olmayman."
            break
        text_out = "".join(b.text for b in resp.content if b.type == "text").strip()
        reply = text_out or reply
        calls = [b for b in resp.content if b.type == "tool_use"]
        if resp.stop_reason != "tool_use" or not calls:
            break
        # Javob o'zgarishsiz qaytariladi (thinking bloklari ham)
        messages.append({"role": "assistant", "content": resp.content})
        results = []
        for c in calls:
            try:
                out = _run_tool(db, c.name, c.input, proposals, ctx)
                results.append({"type": "tool_result", "tool_use_id": c.id,
                                "content": out if isinstance(out, str) else json.dumps(out, ensure_ascii=False, default=str)})
            except ValueError as e:
                results.append({"type": "tool_result", "tool_use_id": c.id, "content": str(e), "is_error": True})
        messages.append({"role": "user", "content": results})

    return {"reply": reply or "…", "proposals": proposals}


def _fmt(n) -> str:
    return f"{int(n):,}".replace(",", " ")


def summarize(kind: str, d: Dict[str, Any]) -> str:
    if kind == "catalog_type":
        parts = [f"{k}={d[k]}" for k in ("name_uz", "name_ru", "group_code", "subtitle_uz", "subtitle_ru", "is_enabled") if k in d]
        return ("Yangi tur " if d.get("new") else "Tur ") + d["code"] + (": " + ", ".join(parts) if parts else "")
    if kind == "tariff":
        p = "o'chirish" if d["price"] is None else f"{_fmt(d['price'])} so'm"
        mh = f", min {d['min_hours']} soat" if d.get("min_hours") else ""
        return f"Tarif {d['equipment_type']} / {d['tier']}: {p}{mh}"
    if kind == "vehicle":
        parts = [f"{k}={v}" for k, v in d.items() if k != "code"]
        return f"Mashina {d['code']}: " + ", ".join(parts)
    if kind == "deposit":
        a = "umumiyga qaytarish" if d["amount"] is None else (f"{_fmt(d['amount'])} so'm" if d["amount"] else "garovsiz (0)")
        return f"Garov ({', '.join(d['equipment_types'])}): {a}"
    if kind == "service":
        inc = f", {d['included_qty']} {d['unit']} narxga kirgan" if d["included_qty"] else ""
        return (("Xizmat #%s: " % d["id"]) if d["id"] else "Yangi xizmat: ") + \
            f"{d['equipment_type']} — {d['name_uz']} / {d['name_ru']}, {_fmt(d['price'])} so'm/{d['unit']}{inc}" + \
            ("" if d["is_enabled"] else " (o'chiq)")
    if kind == "blogger":
        return f"Yangi bloger: {d['name']}" + (f" (@{d['telegram']})" if d.get("telegram") else "")
    if kind == "promo_code":
        lim = f", limit {d['max_uses']}" if d.get("max_uses") else ""
        exp = f", {d['expires_at']} gacha" if d.get("expires_at") else ""
        bl = f", bloger {d['blogger_name']}" if d.get("blogger_name") else ""
        return f"Promokod {d['code']}: {_fmt(d['bonus_amount'])} so'm bonus ({d['audience']}){lim}{exp}{bl}"
    if kind == "push":
        when = "hozir" if d["send_at"] == "now" else d["send_at"]
        act = f", oxirgi {d['active_days']} kun faollar" if d.get("active_days") else ""
        return f"Push ({d['role']}{act}, {when}): «{d['title_uz']}» — {d['body_uz']}"
    if kind == "sms":
        act = f", oxirgi {d['active_days']} kun faollar" if d.get("active_days") else ""
        return f"SMS ({d['role']}{act}, ko'pi bilan {d['limit']} ta): {d['text']}"
    return kind


# ------------------------------------------------------------------ qo'llash

def _sms_recipients(db: Session, d: Dict[str, Any]) -> List[str]:
    from sqlalchemy import text

    where = ["role IN ('client','owner')", "COALESCE(is_blocked,false) = false", "phone NOT LIKE 'deleted-%'"]
    params: Dict[str, Any] = {"lim": d["limit"]}
    if d["role"] == "client":
        where.append("role = 'client'")
    elif d["role"] == "driver":
        where.append("role = 'owner'")
    if d.get("active_days"):
        where.append("last_seen_at >= NOW() - make_interval(days => :days)")
        params["days"] = d["active_days"]
    sql = "SELECT phone FROM users WHERE " + " AND ".join(where) + " ORDER BY last_seen_at DESC NULLS LAST LIMIT :lim"
    return [r[0] for r in db.execute(text(sql), params).fetchall() if r[0]]


def _send_sms_bulk(phones: List[str], message: str, admin_id: int) -> None:
    """Fon oqimida: har biri alohida, xato bo'lsa keyingisiga o'tadi. Natija admin_actions ga."""
    import asyncio

    from app.db.session import SessionLocal
    from app.services.eskiz_service import EskizService

    db = SessionLocal()
    ok = fail = 0
    try:
        svc = EskizService(db)

        async def run():
            nonlocal ok, fail
            for p in phones:
                try:
                    r = await svc.send_sms(p, message)
                    if (r or {}).get("success", True) is False:
                        fail += 1
                    else:
                        ok += 1
                except Exception:
                    fail += 1
                await asyncio.sleep(0.1)

        asyncio.run(run())
        db.add(AdminAction(admin_id=admin_id, action="ai_sms_result", entity="sms",
                           payload={"sent": ok, "failed": fail}))
        db.commit()
    except Exception:
        logger.exception("admin_ai: bulk sms")
    finally:
        db.close()


def apply(db: Session, admin_id: int, proposals: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not proposals or len(proposals) > 50:
        raise HTTPException(400, "Amallar ro'yxati bo'sh yoki juda uzun")
    clean = []
    ctx: Dict[str, set] = {"types": set(), "bloggers": set(), "codes": set()}
    for p in proposals:
        kind = str(p.get("kind"))
        data = dict(p.get("data") or {})
        try:
            if kind == "catalog_type" and data.get("new") is not None:
                data.pop("new")
            d = _validate_safe(db, kind, data, ctx)
            clean.append((kind, d))
        except ValueError as e:
            raise HTTPException(400, f"{kind}: {e}")

    done: List[str] = []
    after_commit: List[Any] = []
    extra: List[str] = []
    for kind, d in clean:
        if kind == "catalog_type":
            row = db.get(EquipmentCatalogType, d["code"])
            if row is None:
                row = EquipmentCatalogType(code=d["code"], name_uz=d["name_uz"], name_ru=d["name_ru"],
                                           group_code=d.get("group_code") or "other", sort_order=999)
                db.add(row)
                db.flush()
            for f in ("name_uz", "name_ru", "group_code", "subtitle_uz", "subtitle_ru", "is_enabled"):
                if f in d:
                    setattr(row, f, (d[f] or None) if f.startswith("subtitle") else d[f])
        elif kind == "tariff":
            t = db.query(Tariff).filter(Tariff.equipment_type == d["equipment_type"], Tariff.tier == d["tier"]).first()
            if d["price"] is None:
                if t is not None:
                    db.delete(t)
            else:
                ph = PACKAGE_HOURS.get(d["tier"])
                if t is None:
                    t = Tariff(equipment_type=d["equipment_type"], tier=d["tier"])
                    db.add(t)
                t.is_active = True
                t.price_per_hour = Decimal(round(d["price"] / ph)) if ph else Decimal(d["price"])
                t.package_hours = ph
                t.package_price = Decimal(d["price"]) if ph else None
                t.min_hours = ph or d.get("min_hours") or t.min_hours or 1
        elif kind == "vehicle":
            v = db.get(DeliveryVehicleRow, d["code"])
            for f in ("price_mode", "base_fee", "price_per_km", "price_per_hour", "min_hours", "is_enabled"):
                if f in d:
                    setattr(v, f, Decimal(d[f]) if f in ("base_fee", "price_per_km", "price_per_hour") else d[f])
        elif kind == "deposit":
            from app.models.app_settings import AppSettings
            from app.services.request_service import CASH_DEPOSIT_KEY

            for t in d["equipment_types"]:
                if t == "default":
                    row = db.query(AppSettings).filter(AppSettings.key == CASH_DEPOSIT_KEY).first()
                    if row is None:
                        db.add(AppSettings(key=CASH_DEPOSIT_KEY, value=d["amount"]))
                    else:
                        row.value = d["amount"]
                else:
                    db.flush()
                    db.get(EquipmentCatalogType, t).cash_deposit = (None if d["amount"] is None else Decimal(d["amount"]))
        elif kind == "service":
            sv = db.get(EquipmentService, d["id"]) if d["id"] else None
            if sv is None:
                db.flush()
                sv = EquipmentService(sort_order=0)
                db.add(sv)
            for f in ("equipment_type", "name_uz", "name_ru", "unit", "included_qty", "is_enabled"):
                setattr(sv, f, d[f])
            sv.price = Decimal(d["price"])
        elif kind == "blogger":
            from app.services import promo_code_service

            b = Blogger(name=d["name"], phone=d["phone"], telegram=d["telegram"],
                        access_code=promo_code_service._gen_access_code(db))
            db.add(b)
            db.flush()
            extra.append(f"🔑 {b.name} uchun bot kodi: {b.access_code} (bloger @movexgo_bot ga shu kodni yuboradi)")
        elif kind == "promo_code":
            bid = None
            if d.get("blogger_name"):
                db.flush()
                b = db.query(Blogger).filter(Blogger.name.ilike(d["blogger_name"])).first()
                bid = b.id if b else None
            from datetime import datetime, timezone
            from zoneinfo import ZoneInfo
            exp = (datetime.fromisoformat(d["expires_at"]).replace(hour=23, minute=59, second=59,
                                                                    tzinfo=ZoneInfo("Asia/Tashkent"))
                   if d.get("expires_at") else None)
            db.add(PromoCode(code=d["code"], bonus_amount=Decimal(d["bonus_amount"]), audience=d["audience"],
                             max_uses=d.get("max_uses"), expires_at=exp, blogger_id=bid, created_by=admin_id or None))
        elif kind == "push":
            after_commit.append(("push", d))
        elif kind == "sms":
            after_commit.append(("sms", d))
        done.append(summarize(kind, d))
        db.add(AdminAction(admin_id=admin_id or None, action="ai_" + kind,
                           entity="catalog" if kind in ("catalog_type", "tariff", "vehicle", "deposit", "service") else kind,
                           payload={"source": "ai", "change": d}))
    db.commit()
    catalog_core.invalidate()

    for what, d in after_commit:
        if what == "push":
            from app.services import push_campaign_service as pcs

            data = {k: d.get(k) for k in ("title_uz", "body_uz", "title_ru", "body_ru")}
            data["audience"] = {"role": d["role"], "active_days": d.get("active_days")}
            if d["send_at"] == "now":
                data["mode"] = "now"
            else:
                data["mode"] = "schedule"
                data["scheduled_at"] = d["send_at"].replace(" ", "T")
            try:
                c = pcs.create(db, admin_id, data)
                extra.append(f"📣 Push #{c.get('id')}: {c.get('status')}")
            except HTTPException as e:
                db.rollback()
                extra.append(f"⚠️ Push yuborilmadi: {e.detail}")
        elif what == "sms":
            phones = _sms_recipients(db, d)
            if not phones:
                extra.append("⚠️ SMS: mos foydalanuvchi topilmadi")
                continue
            import threading

            threading.Thread(target=_send_sms_bulk, args=(phones, d["text"], admin_id), daemon=True).start()
            extra.append(f"✉️ SMS {len(phones)} ta raqamga yuborilmoqda (natija — Audit jurnalida)")
    return {"applied": done + extra}
