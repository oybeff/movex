"""
Admin AI yordamchi (admin_ai_service, /admin-ai/internal/*).

Modelni chaqirmaydi (kalit bo'lmasligi mumkin, pul ketadi) — tekshiradi:
- maxfiy kalitsiz ikkala manzil yopiq;
- kalit yo'q bo'lsa chat 503 beradi, yiqilmaydi;
- apply: noto'g'ri taklif (yo'q mashina, manfiy narx, yomon kod) 400 va
  bazaga HECH NARSA yozilmaydi (bittasi yomon — hammasi rad);
- apply: yangi tur qo'shiladi, tarif paket narxi to'g'ri saqlanadi
  (fast — 6 soatlik paket), mashina narxi yoziladi, admin_actions'ga tushadi;
- validatsiya chat asboblari bilan bir xil (_validate).
Test o'zi yaratgan narsani oxirida o'chiradi, mashina narxini qaytaradi.
"""
import os
import sys

import requests

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)

from sqlalchemy import text  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402

API = os.environ.get("API", "http://127.0.0.1:8000")
SECRET = {"X-Admin-Secret": settings.ADMIN_INTERNAL_SECRET}
CODE = "ai_test_vacuum"

ok_count = fail_count = 0


def check(name, cond, extra=""):
    global ok_count, fail_count
    if cond:
        ok_count += 1
        print(f"  OK   {name}")
    else:
        fail_count += 1
        print(f"  FAIL {name} {extra}")


def q(sql, **kw):
    with SessionLocal() as db:
        r = db.execute(text(sql), kw)
        try:
            rows = r.fetchall()
        except Exception:
            rows = None
        db.commit()
        return rows


def cleanup():
    q("DELETE FROM tariffs WHERE equipment_type = :c", c=CODE)
    q("DELETE FROM equipment_catalog WHERE code = :c", c=CODE)
    q("DELETE FROM admin_actions WHERE action LIKE 'ai_%' AND payload::text LIKE :p", p=f"%{CODE}%")


admin_id = q("SELECT id FROM users WHERE role = 'admin' ORDER BY id LIMIT 1")[0][0]
veh = q("SELECT code, price_per_km, base_fee FROM delivery_vehicles ORDER BY sort_order LIMIT 1")[0]
cleanup()

print("1. Kalitsiz yopiq")
r = requests.post(f"{API}/admin-ai/internal/chat", json={"admin_id": admin_id, "history": []})
check("chat kalitsiz 401/403/404", r.status_code in (401, 403, 404), r.status_code)
r = requests.post(f"{API}/admin-ai/internal/apply", json={"admin_id": admin_id, "proposals": []})
check("apply kalitsiz 401/403/404", r.status_code in (401, 403, 404), r.status_code)

print("2. Chat")
r = requests.post(f"{API}/admin-ai/internal/chat", headers=SECRET,
                  json={"admin_id": admin_id, "history": [{"role": "user", "text": "salom"}]})
if settings.GEMINI_API_KEY:
    check("kalit bor — chat javob berdi", r.status_code == 200 and "reply" in r.json(), r.text[:200])
else:
    check("kalit yo'q — 503", r.status_code == 503, r.status_code)

print("3. Yomon taklif — hech narsa yozilmaydi")
bad = [
    {"kind": "catalog_type", "data": {"code": CODE, "name_uz": "Vakuum", "name_ru": "Вакуум", "group_code": "other"}},
    {"kind": "vehicle", "data": {"code": "no_such_truck", "price_per_km": 1000}},
]
r = requests.post(f"{API}/admin-ai/internal/apply", headers=SECRET, json={"admin_id": admin_id, "proposals": bad})
check("yo'q mashina — 400", r.status_code == 400, r.status_code)
check("tur ham yozilmadi", not q("SELECT 1 FROM equipment_catalog WHERE code = :c", c=CODE))
for data, name in (({"code": veh[0], "price_per_km": -5}, "manfiy narx"),
                   ({"code": veh[0]}, "o'zgarishsiz")):
    r = requests.post(f"{API}/admin-ai/internal/apply", headers=SECRET,
                      json={"admin_id": admin_id, "proposals": [{"kind": "vehicle", "data": data}]})
    check(f"{name} — 400", r.status_code == 400, r.status_code)
r = requests.post(f"{API}/admin-ai/internal/apply", headers=SECRET, json={"admin_id": admin_id, "proposals": [
    {"kind": "catalog_type", "data": {"code": "Bad Code!", "name_uz": "x", "name_ru": "x"}}]})
check("yomon kod — 400", r.status_code == 400, r.status_code)
r = requests.post(f"{API}/admin-ai/internal/apply", headers=SECRET, json={"admin_id": admin_id, "proposals": [
    {"kind": "catalog_type", "data": {"code": "ai_test_noname"}}]})
check("yangi tur nomsiz — 400", r.status_code == 400, r.status_code)

print("4. To'g'ri taklif")
good = [
    {"kind": "catalog_type", "data": {"code": CODE, "name_uz": "Vakuum mashina", "name_ru": "Вакуумная машина",
                                      "group_code": "other"}},
    {"kind": "tariff", "data": {"equipment_type": CODE, "tier": "econom", "price": 200000, "min_hours": 2}},
    {"kind": "tariff", "data": {"equipment_type": CODE, "tier": "fast", "price": 1200000, "min_hours": None}},
    {"kind": "vehicle", "data": {"code": veh[0], "price_mode": "km", "price_per_km": 3100, "base_fee": 15000}},
]
r = requests.post(f"{API}/admin-ai/internal/apply", headers=SECRET, json={"admin_id": admin_id, "proposals": good})
check("apply 200", r.status_code == 200, r.text[:300])
check("4 ta amal qaytdi", r.status_code == 200 and len(r.json().get("applied", [])) == 4)
row = q("SELECT name_uz, group_code, is_enabled FROM equipment_catalog WHERE code = :c", c=CODE)
check("tur qo'shildi", row and row[0][0] == "Vakuum mashina" and row[0][1] == "other")
t = {x[0]: x for x in q("SELECT tier, price_per_hour, min_hours, package_hours, package_price FROM tariffs WHERE equipment_type = :c", c=CODE)}
check("econom: soat 200 000, min 2", "econom" in t and int(t["econom"][1]) == 200000 and t["econom"][2] == 2)
check("fast: paket 6 soat, 1 200 000", "fast" in t and t["fast"][3] == 6 and int(t["fast"][4]) == 1200000
      and int(t["fast"][1]) == 200000)
v = q("SELECT price_per_km, base_fee FROM delivery_vehicles WHERE code = :c", c=veh[0])[0]
check("mashina narxi yozildi", int(v[0]) == 3100 and int(v[1]) == 15000)
n = q("SELECT count(*) FROM admin_actions WHERE action LIKE 'ai_%' AND admin_id = :a AND created_at > now() - interval '1 minute'", a=admin_id)[0][0]
check("admin_actions'ga yozildi", n >= 4, n)

print("5. Tarifni o'chirish")
r = requests.post(f"{API}/admin-ai/internal/apply", headers=SECRET, json={"admin_id": admin_id, "proposals": [
    {"kind": "tariff", "data": {"equipment_type": CODE, "tier": "fast", "price": None, "min_hours": None}}]})
check("price null — tarif o'chdi", r.status_code == 200 and not q(
    "SELECT 1 FROM tariffs WHERE equipment_type = :c AND tier = 'fast'", c=CODE))

q("UPDATE delivery_vehicles SET price_per_km = :p, base_fee = :b WHERE code = :c", p=veh[1], b=veh[2], c=veh[0])
q("DELETE FROM admin_actions WHERE action LIKE 'ai_%' AND admin_id = :a AND created_at > now() - interval '5 minutes'", a=admin_id)
cleanup()

print("=" * 66)
print(f"ИТОГ: {ok_count} пройдено, {fail_count} провалено")
print("=" * 66)
sys.exit(1 if fail_count else 0)
