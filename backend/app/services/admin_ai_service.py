"""
Admin panel AI yordamchisi (Sherzodbek, 13.12.2026: «AI ham qo'shib qo'ying
admin panelga» — kategoriya qo'shish, narx qo'yish va h.k.).

Ikki bosqich, va bu muhim:
1. `chat` — AI (Google Gemini, 15.12.2026 dan: Sherzodbek «gemini ulorin,
   bepul ulab tursek») katalog, tariflar va mashinalarni O'QIYDI (darhol), lekin
   o'zgartirishni o'zi qilmaydi: yozuvchi asboblar faqat «taklif» yig'adi.
2. `apply` — admin «Tasdiqlash» bosgandan keyin taklif qilingan amallar shu
   yerda tekshirilib bazaga yoziladi va `admin_actions`ga tushadi.

AI hech qachon pulga, foydalanuvchilarga va buyurtmalarga tegmaydi — asboblar
ro'yxatida ular yo'q.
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

logger = logging.getLogger(__name__)

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
MAX_TURNS = 8
PACKAGE_HOURS = {"fast": 6, "day": 12}  # tariffs.php bilan bir xil
CODE_RE = re.compile(r"^[a-z][a-z0-9_]{1,38}$")

SYSTEM = """Sen MoveX GO admin panelidagi yordamchisan (qurilish texnikasi ijarasi, O'zbekiston).
Admin bilan u yozgan tilda (o'zbek yoki rus) qisqa gaplash.

Nima qila olasan:
- katalogni ko'rish (texnika turlari, guruhlar, tariflar, yuk mashinalari va ularning narxlari);
- o'zgartirish TAKLIF qilish: yangi texnika turi (kategoriya), nomini/guruhini o'zgartirish,
  yoqish/o'chirish, tarif narxi, yuk mashinasi narxi.

Qoidalar:
- Avval list_catalog bilan hozirgi holatni ko'r, keyin taklif qil. Kodni o'ylab topma — bor kodni ishlat.
- Yangi tur kodi lotin kichik harf, raqam va _ (masalan vacuum_truck). Ikkala tilda nom yoz.
- Narxlar so'mda, butun son. Tariflar: econom — 1 soat narxi; fast va day — PAKET narxi
  (fast 6 soat, day 12 soat). Yuk mashinasi: km — base_fee + price_per_km; soatbay — price_per_hour.
  Ikkala narx qo'yilsa mijoz o'zi tanlaydi; price_mode — ilovada birinchi ko'rinadigani.
- Narxni admin aytmagan bo'lsa, o'zing to'qib chiqarma — so'ra.
- Taklif qilingan o'zgarishlar admin «Tasdiqlash»ni bosmaguncha bazaga YOZILMAYDI. Javob oxirida
  nima taklif qilganingni bir-ikki qatorda ayt va tasdiqlashni so'ra.
- Pul, foydalanuvchilar, buyurtmalar — sening ishing emas; bunday so'rovga buni ochiq ayt."""

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "list_catalog",
        "description": "Hozirgi katalog: texnika turlari (kod, nomlar, guruh, yoqilganmi), har bir turning tariflari "
                       "va yuk mashinalari narxlari. O'zgartirish taklif qilishdan oldin chaqir.",
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "propose_catalog_type",
        "description": "Texnika turini (kategoriyani) qo'shish yoki o'zgartirishni TAKLIF qilish. Bor kod — o'zgartirish, "
                       "yangi kod — qo'shish. Faqat o'zgaradigan maydonlarni ber.",
        "input_schema": {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "lotin kichik harf, raqam, _"},
                "name_uz": {"type": ["string", "null"]},
                "name_ru": {"type": ["string", "null"]},
                "group_code": {"type": ["string", "null"], "description": "guruh: " + ", ".join(sorted(catalog_core.GROUP_CODES))},
                "subtitle_uz": {"type": ["string", "null"]},
                "subtitle_ru": {"type": ["string", "null"]},
                "is_enabled": {"type": ["boolean", "null"]},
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
                "price": {"type": ["integer", "null"]},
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
                "base_fee": {"type": ["integer", "null"]},
                "price_per_km": {"type": ["integer", "null"]},
                "price_per_hour": {"type": ["integer", "null"]},
                "min_hours": {"type": ["integer", "null"]},
                "is_enabled": {"type": ["boolean", "null"]},
            },
            "required": ["code", "price_mode", "base_fee", "price_per_km", "price_per_hour", "min_hours", "is_enabled"],
            "additionalProperties": False,
        },
    },
]



def _gemini_schema(js: Dict[str, Any]) -> Dict[str, Any]:
    """JSON Schema (TOOLS) → Gemini function parameters: ["x","null"] → x + nullable,
    additionalProperties olib tashlanadi, majburiy — faqat null bo'lmaydiganlari."""
    props = {}
    required = []
    for name, p in js.get("properties", {}).items():
        q = {k: v for k, v in p.items() if k != "type"}
        t = p.get("type")
        if isinstance(t, list):
            q["type"] = [x for x in t if x != "null"][0]
            q["nullable"] = True
        else:
            q["type"] = t
            if name in js.get("required", []):
                required.append(name)
        props[name] = q
    out: Dict[str, Any] = {"type": "object", "properties": props}
    if required:
        out["required"] = required
    return out


def _gemini_tools() -> List[Dict[str, Any]]:
    decls = []
    for t in TOOLS:
        d: Dict[str, Any] = {"name": t["name"], "description": t["description"]}
        if t["input_schema"].get("properties"):
            d["parameters"] = _gemini_schema(t["input_schema"])
        decls.append(d)
    return [{"functionDeclarations": decls}]


# ------------------------------------------------------------------ o'qish

def _num(v) -> Optional[int]:
    return int(v) if v is not None else None


def snapshot(db: Session) -> Dict[str, Any]:
    tariffs: Dict[str, Dict[str, Any]] = {}
    for t in db.query(Tariff).filter(Tariff.is_active.is_(True)).all():
        tariffs.setdefault(t.equipment_type, {})[t.tier] = {
            "price": _num(t.package_price if t.package_price is not None else t.price_per_hour),
            "min_hours": t.min_hours,
        }
    types = [
        {"code": r.code, "name_uz": r.name_uz, "name_ru": r.name_ru, "group": r.group_code,
         "enabled": bool(r.is_enabled), "tariffs": tariffs.get(r.code, {})}
        for r in db.query(EquipmentCatalogType).order_by(EquipmentCatalogType.sort_order).all()
    ]
    vehicles = [
        {"code": v.code, "name": v.name, "capacity_kg": v.capacity_kg, "enabled": bool(v.is_enabled),
         "price_mode": v.price_mode, "base_fee": _num(v.base_fee), "price_per_km": _num(v.price_per_km),
         "price_per_hour": _num(v.price_per_hour), "min_hours": v.min_hours}
        for v in db.query(DeliveryVehicleRow).order_by(DeliveryVehicleRow.sort_order).all()
    ]
    return {"groups": [g["code"] for g in catalog_core.GROUPS], "types": types, "vehicles": vehicles}


# ------------------------------------------------------------------ tekshirish

def _validate(db: Session, kind: str, a: Dict[str, Any], new_types: Optional[set] = None) -> Dict[str, Any]:
    """Taklifni tekshiradi va tozalangan ko'rinishini qaytaradi; xato — ValueError.
    new_types — shu to'plamda yangi qo'shilayotgan tur kodlari (tarifi ham shu yerda bo'lishi mumkin)."""
    new_types = new_types if new_types is not None else set()
    def price(v, field):
        if v is None:
            return None
        if not isinstance(v, int) or isinstance(v, bool) or v <= 0 or v > 1_000_000_000:
            raise ValueError(f"{field}: musbat butun son bo'lsin")
        return v

    if kind == "catalog_type":
        code = str(a.get("code") or "").strip().lower()
        if not CODE_RE.match(code):
            raise ValueError("Kod — lotin kichik harflar, raqam va _")
        row = db.get(EquipmentCatalogType, code)
        out = {"code": code}
        for f, lim in (("name_uz", 100), ("name_ru", 100), ("subtitle_uz", 150), ("subtitle_ru", 150)):
            v = a.get(f)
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
        if et not in new_types and db.get(EquipmentCatalogType, et) is None:
            raise ValueError(f"Bunday texnika turi yo'q: {et}")
        tier = a.get("tier")
        if tier not in TARIFF_TIERS:
            raise ValueError("Tarif: econom, fast yoki day")
        mh = a.get("min_hours")
        if mh is not None and (not isinstance(mh, int) or not 1 <= mh <= 24):
            raise ValueError("Eng kam soat 1–24")
        return {"equipment_type": et, "tier": tier, "price": price(a.get("price"), "Narx"), "min_hours": mh}

    if kind == "vehicle":
        code = str(a.get("code") or "")
        if db.get(DeliveryVehicleRow, code) is None:
            raise ValueError(f"Bunday mashina yo'q: {code}")
        out: Dict[str, Any] = {"code": code}
        if a.get("price_mode") is not None:
            if a["price_mode"] not in ("km", "hour"):
                raise ValueError("Rejim: km yoki hour")
            out["price_mode"] = a["price_mode"]
        if a.get("base_fee") is not None:
            if not isinstance(a["base_fee"], int) or a["base_fee"] < 0:
                raise ValueError("base_fee: 0 yoki musbat")
            out["base_fee"] = a["base_fee"]
        for f in ("price_per_km", "price_per_hour"):
            if a.get(f) is not None:
                out[f] = price(a[f], f)
        if a.get("min_hours") is not None:
            if not isinstance(a["min_hours"], int) or not 1 <= a["min_hours"] <= 24:
                raise ValueError("Eng kam soat 1–24")
            out["min_hours"] = a["min_hours"]
        if a.get("is_enabled") is not None:
            out["is_enabled"] = bool(a["is_enabled"])
        if len(out) == 1:
            raise ValueError("O'zgaradigan maydon yo'q")
        return out

    raise ValueError("Noma'lum amal")


_KIND_BY_TOOL = {"propose_catalog_type": "catalog_type", "propose_tariff": "tariff",
                 "propose_vehicle_price": "vehicle"}


# ------------------------------------------------------------------ suhbat

def _call(contents: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Bitta generateContent so'rovi. Kalit faqat backend/.env da (GEMINI_API_KEY)."""
    import httpx

    if not settings.GEMINI_API_KEY:
        raise HTTPException(503, "GEMINI_API_KEY backend/.env da yo'q — AI yordamchi o'chiq")
    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM}]},
        "contents": contents,
        "tools": _gemini_tools(),
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 4096},
    }
    try:
        r = httpx.post(GEMINI_URL.format(model=settings.GEMINI_MODEL), json=body, timeout=90.0,
                       headers={"x-goog-api-key": settings.GEMINI_API_KEY})
    except httpx.HTTPError:
        raise HTTPException(502, "AI bilan aloqa yo'q")
    if r.status_code == 429:
        raise HTTPException(429, "AI limiti tugadi (bepul tarif) — birozdan keyin urinib ko'ring")
    if r.status_code in (401, 403) or (r.status_code == 400 and "API_KEY" in r.text):
        raise HTTPException(503, "GEMINI_API_KEY noto'g'ri")
    if r.status_code != 200:
        logger.warning("admin_ai: Gemini %s %s", r.status_code, r.text[:500])
        raise HTTPException(502, "AI javob bermadi")
    return r.json()


def chat(db: Session, history: List[Dict[str, str]]) -> Dict[str, Any]:
    """history — [{role: user|assistant, text}], oxirgisi admin xabari.
    Qaytaradi: {reply, proposals: [{kind, data, summary}]}."""
    contents: List[Dict[str, Any]] = []
    for h in history[-20:]:
        role = "model" if h.get("role") == "assistant" else "user"
        text = str(h.get("text") or "").strip()[:4000]
        if text:
            contents.append({"role": role, "parts": [{"text": text}]})
    if not contents or contents[-1]["role"] != "user":
        raise HTTPException(400, "Xabar bo'sh")
    while contents and contents[0]["role"] != "user":
        contents.pop(0)

    proposals: List[Dict[str, Any]] = []
    new_types: set = set()
    reply = ""
    for _ in range(MAX_TURNS):
        data = _call(contents)
        cands = data.get("candidates") or []
        if not cands or not (cands[0].get("content") or {}).get("parts"):
            reason = (data.get("promptFeedback") or {}).get("blockReason") or (cands[0].get("finishReason") if cands else None)
            if reason and reason not in ("STOP", "MAX_TOKENS"):
                reply = "Bu so'rovni bajara olmayman."
            break
        content = cands[0]["content"]
        parts = content.get("parts") or []
        # Javob o'zgarishsiz qaytariladi (thoughtSignature ham) — Gemini shuni talab qiladi
        contents.append({"role": "model", "parts": parts})
        text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
        reply = text or reply
        calls = [p["functionCall"] for p in parts if p.get("functionCall")]
        if not calls:
            break

        results = []
        for c in calls:
            name = c.get("name")
            try:
                if name == "list_catalog":
                    out: Any = snapshot(db)
                elif name in _KIND_BY_TOOL:
                    kind = _KIND_BY_TOOL[name]
                    # Gemini sonlarni 3000.0 ko'rinishida berishi mumkin — butunlarini int qilamiz
                    args = {k: (int(v) if isinstance(v, float) and v.is_integer() else v)
                            for k, v in dict(c.get("args") or {}).items()}
                    d = _validate(db, kind, args, new_types)
                    if kind == "catalog_type" and d.get("new"):
                        new_types.add(d["code"])
                    proposals.append({"kind": kind, "data": d, "summary": summarize(kind, d)})
                    out = "Taklif yozildi, admin tasdiqlashini kutadi: " + proposals[-1]["summary"]
                else:
                    raise ValueError("Noma'lum asbob")
                results.append({"functionResponse": {"name": name, "response": {"result": out}}})
            except ValueError as e:
                results.append({"functionResponse": {"name": name, "response": {"error": str(e)}}})
        contents.append({"role": "user", "parts": results})

    return {"reply": reply or "…", "proposals": proposals}


def summarize(kind: str, d: Dict[str, Any]) -> str:
    if kind == "catalog_type":
        parts = [f"{k}={d[k]}" for k in ("name_uz", "name_ru", "group_code", "subtitle_uz", "subtitle_ru", "is_enabled") if k in d]
        return ("Yangi tur " if d.get("new") else "Tur ") + d["code"] + (": " + ", ".join(parts) if parts else "")
    if kind == "tariff":
        p = "o'chirish" if d["price"] is None else f"{d['price']:,} so'm".replace(",", " ")
        mh = f", min {d['min_hours']} soat" if d.get("min_hours") else ""
        return f"Tarif {d['equipment_type']} / {d['tier']}: {p}{mh}"
    parts = [f"{k}={v}" for k, v in d.items() if k != "code"]
    return f"Mashina {d['code']}: " + ", ".join(parts)


# ------------------------------------------------------------------ qo'llash

def apply(db: Session, admin_id: int, proposals: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not proposals or len(proposals) > 50:
        raise HTTPException(400, "Amallar ro'yxati bo'sh yoki juda uzun")
    clean = []
    new_types: set = set()
    for p in proposals:
        try:
            d = _validate(db, str(p.get("kind")), dict(p.get("data") or {}), new_types)
            if p.get("kind") == "catalog_type" and d.get("new"):
                new_types.add(d["code"])
            clean.append((p.get("kind"), d))
        except ValueError as e:
            raise HTTPException(400, f"{p.get('kind')}: {e}")

    done = []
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
        done.append(summarize(kind, d))
        db.add(AdminAction(admin_id=admin_id, action="ai_" + kind, entity="catalog",
                           payload={"source": "ai", "change": d}))
    db.commit()
    catalog_core.invalidate()
    return {"applied": done}
