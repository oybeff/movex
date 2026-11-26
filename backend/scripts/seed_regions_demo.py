#!/usr/bin/env python3
"""
Toshkent + Andijon: narx zonalari, tariflar va 18 ta demo texnika (26.11.2026).

Nega. Prodda tariflar yo'q edi — «Qanday texnika kerak?» ekrani «Hozircha
tariflar sozlanmagan» deb turardi, Andijon esa xizmat hududidan tashqarida
(400). Bu skript ko'rsatish uchun hammasini bir yo'la to'ldiradi:

  1. tariffs — har bir yoqilgan tur × econom / fast (6 soat paket) /
     day (12 soat paket). BOR tarif ustidan yozilmaydi (admin qo'ygan narx
     muqaddas).
  2. price_zones — «Toshkent shahri» (0%) va «Andijon viloyati». Andijon
     ARZONROQ: ustama faqat yuqoriga ishlaydi, shuning uchun arzonlik
     zone_tariffs orqali — har bir narx −15%.
  3. 6 demo ega (telefon 99890770000x) va 18 texnika: 12 tasi Toshkent
     tumanlarida, 6 tasi Andijon viloyatida. Tavsifida «DEMO».

Idempotent: qayta ishga tushirilsa nusxa ko'paymaydi.

    venv/bin/python scripts/seed_regions_demo.py --yes        # qo'shish
    venv/bin/python scripts/seed_regions_demo.py --remove --yes  # demo texnika va egalarni olib tashlash

--remove zonalar va tariflarga TEGMAYDI: ular endi haqiqiy sozlama, admin
tariffs.php / zones.php da o'zgartiradi.
"""
import argparse
import os
import random
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text  # noqa: E402

from app.core.security import hash_password    # noqa: E402
from app.db.session import SessionLocal        # noqa: E402
from app.models.balance import Balance         # noqa: E402
from app.models.equipment import Equipment     # noqa: E402
from app.models.user import User               # noqa: E402

ANDIJAN_DISCOUNT = Decimal("0.85")   # Andijon −15%

# Ekonom — so'm/soat. Tezkor = 6 soat × 1.15, Kun davomida = 12 soat × 0.85.
ECONOM_PER_HOUR = {
    "excavator": 350_000, "backhoe_loader": 250_000, "mini_excavator": 180_000,
    "bulldozer": 400_000, "front_loader": 280_000, "truck_crane": 450_000,
    "manipulator": 250_000, "aerial_platform": 220_000, "dump_truck": 200_000,
    "concrete_mixer": 250_000, "concrete_pump": 500_000, "grader": 350_000,
    "roller": 200_000, "auger_drill": 300_000, "tow_truck": 300_000,
    "compressor": 120_000,
}
DEFAULT_PER_HOUR = 250_000

ZONES = [
    ("Toshkent shahri", 0, 1, [
        [41.392, 69.130], [41.432, 69.220], [41.425, 69.330], [41.372, 69.405],
        [41.300, 69.435], [41.220, 69.400], [41.170, 69.330], [41.178, 69.200],
        [41.230, 69.125], [41.310, 69.100],
    ]),
    ("Andijon viloyati", 0, 2, [
        [40.980, 71.780], [41.050, 72.100], [41.000, 72.450], [40.920, 72.800],
        [40.780, 73.100], [40.600, 73.100], [40.500, 72.850], [40.480, 72.450],
        [40.550, 72.100], [40.720, 71.850],
    ]),
]

OWNERS = [
    ("998907700001", "Rustam Aliyev (demo)"),
    ("998907700002", "Jahongir Yusupov (demo)"),
    ("998907700003", "Otabek Sharipov (demo)"),
    ("998907700004", "Kamol Ergashev (demo)"),
    ("998907700005", "Doniyor Xolmatov (demo)"),   # Andijon
    ("998907700006", "Bekzod Islomov (demo)"),     # Andijon
]

TASHKENT = [
    ("Chilonzor", 41.2755, 69.2033), ("Yunusobod", 41.3647, 69.2897),
    ("Mirzo Ulug'bek", 41.3253, 69.3348), ("Sergeli", 41.2237, 69.2203),
    ("Yakkasaroy", 41.2833, 69.2500), ("Olmazor", 41.3600, 69.2200),
]
ANDIJAN = [
    ("Andijon shahri", 40.7821, 72.3442), ("Asaka", 40.6415, 72.2387),
    ("Xonobod", 40.8040, 73.0060), ("Shahrixon", 40.7130, 72.0570),
]

# (tur, model, kunlik narx, ot kuchi, region, ega indeksi)
MACHINES = [
    ("excavator",       "CAT 320 (demo)",          2_400_000, 162, "T", 0),
    ("backhoe_loader",  "JCB 3CX (demo)",          1_800_000,  92, "T", 0),
    ("mini_excavator",  "Bobcat E35 (demo)",       1_200_000,  24, "T", 1),
    ("bulldozer",       "Shantui SD16 (demo)",     2_800_000, 160, "T", 1),
    ("front_loader",    "LiuGong 856 (demo)",      2_000_000, 220, "T", 2),
    ("truck_crane",     "Ivanovets 25 t (demo)",   3_200_000, 260, "T", 2),
    ("manipulator",     "Isuzu Forward (demo)",    1_700_000, 240, "T", 3),
    ("aerial_platform", "Genie Z-45 (demo)",       1_500_000, 130, "T", 3),
    ("dump_truck",      "KamAZ 6520 (demo)",       1_500_000, 400, "T", 0),
    ("concrete_mixer",  "Howo 8 m3 (demo)",        1_800_000, 336, "T", 1),
    ("concrete_pump",   "Sany 52 m (demo)",        3_500_000, 350, "T", 2),
    ("grader",          "CAT 140 (demo)",          2_400_000, 180, "T", 3),
    ("excavator",       "Hyundai R220 (demo)",     2_100_000, 168, "A", 4),
    ("backhoe_loader",  "JCB 4CX (demo)",          1_600_000, 109, "A", 4),
    ("truck_crane",     "Zoomlion QY30 (demo)",    2_800_000, 247, "A", 5),
    ("dump_truck",      "Shacman F3000 (demo)",    1_300_000, 380, "A", 5),
    ("roller",          "Hamm 3410 (demo)",        1_300_000, 160, "A", 4),
    ("auger_drill",     "Yamobur BM-302 (demo)",   1_900_000, 220, "A", 5),
]


def r1000(x) -> Decimal:
    return Decimal(int((Decimal(x) + 999) // 1000 * 1000))


def jitter(v, spread=0.015):
    return round(v + random.uniform(-spread, spread), 6)


def enabled_types(db):
    try:
        rows = db.execute(text(
            "SELECT code FROM equipment_catalog WHERE is_enabled AND code <> 'other' ORDER BY sort_order, code"
        )).fetchall()
        if rows:
            return [r[0] for r in rows]
    except Exception:
        db.rollback()
    return list(ECONOM_PER_HOUR)


def tier_prices(code):
    h = ECONOM_PER_HOUR.get(code, DEFAULT_PER_HOUR)
    return {
        "econom": (Decimal(h), None, None, 1, 45),
        "fast":   (None, 6, r1000(h * 6 * 1.15), 6, 25),
        "day":    (None, 12, r1000(h * 12 * 0.85), 12, None),
    }


def seed(db):
    stats = {"tariffs": 0, "zones": 0, "zone_tariffs": 0, "owners": 0, "equipment": 0}
    types = enabled_types(db)

    # 1. Tariflar (admin tariffs.php bilan bir xil shaklda)
    for code in types:
        for tier, (ph, pkg_h, pkg_p, min_h, eta) in tier_prices(code).items():
            per_hour = ph if ph is not None else Decimal(int(round(pkg_p / pkg_h)))
            res = db.execute(text("""
                INSERT INTO tariffs (equipment_type, tier, price_per_hour, min_hours, eta_minutes,
                                     is_active, package_hours, package_price)
                VALUES (:t, :tier, :ph, :mh, :eta, true, :pkh, :pkp)
                ON CONFLICT (equipment_type, tier) DO NOTHING
            """), dict(t=code, tier=tier, ph=per_hour, mh=min_h, eta=eta, pkh=pkg_h, pkp=pkg_p))
            stats["tariffs"] += res.rowcount

    # 2. Zonalar
    import json
    zone_ids = {}
    for name, surcharge, order, poly in ZONES:
        row = db.execute(text("SELECT id FROM price_zones WHERE name = :n"), {"n": name}).first()
        if row:
            zone_ids[name] = row[0]
            continue
        zid = db.execute(text("""
            INSERT INTO price_zones (name, polygon, surcharge_percent, is_enabled, sort_order)
            VALUES (:n, CAST(:p AS json), :s, true, :o) RETURNING id
        """), dict(n=name, p=json.dumps(poly), s=surcharge, o=order)).scalar()
        zone_ids[name] = zid
        stats["zones"] += 1

    # Andijon arzonroq: har bir (tur × tarif) narxi −15%
    aid = zone_ids["Andijon viloyati"]
    for code in types:
        for tier, (ph, pkg_h, pkg_p, _mh, _eta) in tier_prices(code).items():
            base = db.execute(text(
                "SELECT COALESCE(package_price, price_per_hour) FROM tariffs WHERE equipment_type=:t AND tier=:tier"
            ), dict(t=code, tier=tier)).scalar()
            if base is None:
                continue
            price = r1000(Decimal(base) * ANDIJAN_DISCOUNT)
            res = db.execute(text("""
                INSERT INTO zone_tariffs (zone_id, equipment_type, tier, price)
                VALUES (:z, :t, :tier, :p)
                ON CONFLICT (zone_id, equipment_type, tier) DO NOTHING
            """), dict(z=aid, t=code, tier=tier, p=price))
            stats["zone_tariffs"] += res.rowcount

    # 3. Demo egalar va texnika
    owners = []
    for phone, name in OWNERS:
        u = db.query(User).filter(User.phone == phone).first()
        if u is None:
            u = User(full_name=name, phone=phone,
                     password_hash=hash_password(os.urandom(16).hex()), role="owner")
            db.add(u)
            db.flush()
            db.add(Balance(user_id=u.id, balance=Decimal("0"), frozen_balance=Decimal("0")))
            stats["owners"] += 1
        owners.append(u)

    random.seed(20261126)
    t_i = a_i = 0
    for code, model, day_price, hp, region, oi in MACHINES:
        owner = owners[oi]
        if db.query(Equipment).filter(Equipment.owner_id == owner.id, Equipment.model == model).first():
            continue
        if region == "T":
            place, lat, lon = TASHKENT[t_i % len(TASHKENT)]; t_i += 1
            addr = f"Toshkent, {place} tumani"
        else:
            place, lat, lon = ANDIJAN[a_i % len(ANDIJAN)]; a_i += 1
            addr = f"Andijon viloyati, {place}"
        db.add(Equipment(
            owner_id=owner.id, type=code, model=model,
            year=random.randint(2016, 2024), power_hp=hp,
            price_per_day=Decimal(day_price), price_per_hour=Decimal(day_price // 8),
            delivery_price_per_km=Decimal(12_000), address=addr,
            latitude=Decimal(str(jitter(lat))), longitude=Decimal(str(jitter(lon))),
            status="available", available=True,
            description="DEMO — namoyish uchun, buyurtma qabul qilinmaydi.",
        ))
        stats["equipment"] += 1

    db.commit()
    return stats


def remove(db):
    phones = [p for p, _ in OWNERS]
    ids = [u.id for u in db.query(User).filter(User.phone.in_(phones)).all()]
    if not ids:
        return {"equipment": 0, "owners": 0}
    busy = db.execute(text(
        "SELECT count(*) FROM orders o JOIN equipment e ON e.id=o.equipment_id WHERE e.owner_id = ANY(:ids)"
    ), {"ids": ids}).scalar()
    if busy:
        # Buyurtma bor — o'chirmaymiz (CASCADE mijozning buyurtmasini ham olib ketadi), faqat yashiramiz.
        n = db.execute(text(
            "UPDATE equipment SET deleted_at = NOW() WHERE owner_id = ANY(:ids) AND deleted_at IS NULL"
        ), {"ids": ids}).rowcount
        db.execute(text("UPDATE users SET is_blocked = true WHERE id = ANY(:ids)"), {"ids": ids})
        db.commit()
        return {"equipment_hidden": n, "owners_blocked": len(ids), "orders_kept": busy}
    n = db.execute(text("DELETE FROM equipment WHERE owner_id = ANY(:ids)"), {"ids": ids}).rowcount
    db.execute(text("DELETE FROM users WHERE id = ANY(:ids)"), {"ids": ids})
    db.commit()
    return {"equipment": n, "owners": len(ids)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--remove", action="store_true")
    ap.add_argument("--yes", action="store_true", help="haqiqatan bazaga yozish")
    a = ap.parse_args()
    if not a.yes:
        print("--yes kerak (bazaga yozadi).")
        return 1
    db = SessionLocal()
    try:
        print(remove(db) if a.remove else seed(db))
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
