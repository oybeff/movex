"""
Promokod, qo'shimcha xizmatlar va tur bo'yicha garov (Sherzodbek 17.12.2026).

- /promo-codes/check va /redeem: bonus bonus_balance ga tushadi (yechib
  bo'lmaydi), ikkinchi marta — 409, boshqa auditoriya — 400, limit — 410;
- /requests/cash-deposit?equipment_type=: turdagi garov umumiydan ustun;
- /orders/services va set_extras: narx serverda, narxga kirgan miqdor
  ayiriladi, begona xizmat — 400, faqat buyurtma egasi.
Test o'zi yaratganini oxirida o'chiradi.
"""
import os
import sys
import time
from decimal import Decimal

import requests

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)
sys.path.insert(0, os.path.join(BACKEND, "tests"))

from sqlalchemy import text  # noqa: E402

from app.db.session import SessionLocal  # noqa: E402

API = os.environ.get("API", "http://127.0.0.1:8000")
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


def register(role="client"):
    from _auth import otp_code

    phone = f"9989{int(time.time() * 1000) % 100000000:08d}"[:12]
    requests.post(f"{API}/auth/verify-otp", json={"phone": phone, "otp_code": otp_code(phone, API)})
    r = requests.post(f"{API}/auth/register", json={"full_name": "Promo Test", "phone": phone, "role": role})
    body = r.json()
    time.sleep(0.01)
    return body["user_id"], {"Authorization": f"Bearer {body['access_token']}"}


def cleanup():
    q("DELETE FROM promo_codes WHERE code IN ('PTEST50', 'PTESTDRV', 'PTESTLIM')")
    q("DELETE FROM equipment_services WHERE name_uz = 'Test shlanka'")


cleanup()
q("INSERT INTO promo_codes (code, bonus_amount, audience) VALUES ('PTEST50', 50000, 'client')")
q("INSERT INTO promo_codes (code, bonus_amount, audience) VALUES ('PTESTDRV', 30000, 'driver')")
q("INSERT INTO promo_codes (code, bonus_amount, audience, max_uses) VALUES ('PTESTLIM', 1000, 'client', 1)")

print("1. Promokod")
uid, H = register()
r = requests.post(f"{API}/promo-codes/check", headers=H, json={"code": "ptest 50"})
check("check: kichik harf va probel bilan ham topiladi", r.status_code == 200 and r.json()["bonus_amount"] == 50000, r.text[:200])
r = requests.post(f"{API}/promo-codes/check", headers=H, json={"code": "NOPE123"})
check("yo'q kod — 404", r.status_code == 404, r.status_code)
r = requests.post(f"{API}/promo-codes/redeem", headers=H, json={"code": "PTESTDRV"})
check("haydovchi kodi mijozga — 400", r.status_code == 400, r.status_code)
r = requests.post(f"{API}/promo-codes/redeem", headers=H, json={"code": "PTEST50"})
check("redeem 200", r.status_code == 200, r.text[:200])
b = q("SELECT balance, bonus_balance FROM balances WHERE user_id = :u", u=uid)[0]
check("balans +50 000, hammasi bonus (yechilmaydi)", Decimal(b[0]) >= 50000 and Decimal(b[1]) >= 50000, b)
tx = q("SELECT type, payment_method FROM balance_transactions WHERE user_id = :u ORDER BY id DESC LIMIT 1", u=uid)[0]
check("tranzaksiya bonus/promo", tx[0] == "bonus" and tx[1] == "promo", tx)
r = requests.post(f"{API}/promo-codes/redeem", headers=H, json={"code": "PTEST50"})
check("ikkinchi marta — 409", r.status_code == 409, r.status_code)
r = requests.post(f"{API}/promo-codes/redeem", headers=H, json={"code": "PTESTLIM"})
check("boshqa kod ham — 409 (bitta odam bitta kod)", r.status_code == 409, r.status_code)
uid2, H2 = register()
requests.post(f"{API}/promo-codes/redeem", headers=H2, json={"code": "PTESTLIM"})
uid3, H3 = register()
r = requests.post(f"{API}/promo-codes/redeem", headers=H3, json={"code": "PTESTLIM"})
check("limit tugadi — 410", r.status_code == 410, r.status_code)

print("2. Garov turi bo'yicha")
et = q("SELECT code FROM equipment_catalog ORDER BY sort_order LIMIT 1")[0][0]
old = q("SELECT cash_deposit FROM equipment_catalog WHERE code = :c", c=et)[0][0]
q("UPDATE equipment_catalog SET cash_deposit = 123000 WHERE code = :c", c=et)
r = requests.get(f"{API}/requests/cash-deposit", headers=H, params={"equipment_type": et})
check("turdagi garov 123 000", r.status_code == 200 and r.json()["amount"] == 123000, r.text[:200])
q("UPDATE equipment_catalog SET cash_deposit = 0 WHERE code = :c", c=et)
r = requests.get(f"{API}/requests/cash-deposit", headers=H, params={"equipment_type": et})
check("0 — garovsiz", r.json()["amount"] == 0, r.text[:200])
q("UPDATE equipment_catalog SET cash_deposit = :v WHERE code = :c", v=old, c=et)

print("3. Qo'shimcha xizmatlar")
order = q("SELECT o.id, o.status, e.type, e.owner_id, o.user_id FROM orders o JOIN equipment e ON e.id = o.equipment_id "
          "ORDER BY o.id DESC LIMIT 1")
if not order:
    check("bazada buyurtma bor", False)
else:
    oid, ost, otype, owner_id, client_id = order[0]
    q("INSERT INTO equipment_services (equipment_type, name_uz, name_ru, unit, price, included_qty) "
      "VALUES (:t, 'Test shlanka', 'Тест шланг', 'meter', 15000, 3)", t=otype)
    sid = q("SELECT id FROM equipment_services WHERE name_uz = 'Test shlanka'")[0][0]
    r = requests.get(f"{API}/orders/services", headers=H, params={"equipment_type": otype})
    check("/orders/services ro'yxat", r.status_code == 200 and any(s["id"] == sid for s in r.json()), r.text[:200])
    from app.models.user import User
    from app.services import order_flow_service
    from fastapi import HTTPException

    q("UPDATE orders SET status = 'confirmed' WHERE id = :o", o=oid)
    with SessionLocal() as db:
        owner = db.get(User, owner_id)
        o = order_flow_service.set_extras(db, oid, owner, [{"service_id": sid, "qty": 5}])
        check("5 m − 3 kirgan = 2 × 15 000 = 30 000", float(o.extra_amount) == 30000 and o.extra_services[0]["paid_qty"] == 2,
              (o.extra_amount, o.extra_services))
        o = order_flow_service.set_extras(db, oid, owner, [{"service_id": sid, "qty": 2}])
        check("kirgan miqdordan kam — 0", float(o.extra_amount) == 0)
        try:
            order_flow_service.set_extras(db, oid, owner, [{"service_id": 999999, "qty": 1}])
            check("begona xizmat — 400", False)
        except HTTPException as e:
            check("begona xizmat — 400", e.status_code == 400, e.status_code)
            db.rollback()
        try:
            order_flow_service.set_extras(db, oid, db.get(User, client_id), [{"service_id": sid, "qty": 1}])
            check("mijoz kirita olmaydi", False)
        except HTTPException as e:
            check("mijoz kirita olmaydi", e.status_code in (403, 404), e.status_code)
            db.rollback()
    q("UPDATE orders SET status = :s, extra_services = NULL, extra_amount = 0 WHERE id = :o", s=ost, o=oid)

cleanup()
print("=" * 66)
print(f"ИТОГ: {ok_count} пройдено, {fail_count} провалено")
print("=" * 66)
sys.exit(1 if fail_count else 0)
