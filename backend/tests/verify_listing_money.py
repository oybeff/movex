"""
E'lonlarda pul — ZALOG sxemasi (23.11.2026 dan, egasining qarori:
"e'lon berish bepul bo'lsin").

    joylash      -> BEPUL, hech narsa muzlatilmaydi
    olish/taklif -> ijrochining balansi faol (> 0) bo'lishi shart
    tasdiqlash   -> muallifda kamida 100 000 bo'sh pul; 100 000 ZALOG muzlaydi
    yakunlash    -> zalog qaytadi, ulush IJROCHIDAN yechiladi
                    (pulni muallif ijrochiga qo'lda beradi)
    bekor / muddat -> faqat bor zalog qaytadi

Eng muhim tekshiruvlar (11.12.2026 dagi xatolar):
  * zalogsiz e'lonni bekor qilish/muddati tugashi muallifning BOSHQA
    muzlatmasiga (buyurtma eskrou) tegmaydi;
  * yakunlashda ulush haqiqatan yechiladi va budjetga yoziladi.

Ishga tushirish (server ishlab turgan holda):
    venv/bin/python tests/verify_listing_money.py
"""
import os
import sys
import time
from datetime import datetime, timedelta
from decimal import Decimal

import requests

from _topup import topup as _rahmat_topup

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _auth import otp_code  # noqa: E402

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)

API = __import__("os").environ.get("API", "http://127.0.0.1:8000")

ok_count = 0
fail_count = 0
created_phones = []


def check(label, condition, detail=""):
    global ok_count, fail_count
    if condition:
        ok_count += 1
        print(f"  [OK]   {label}")
    else:
        fail_count += 1
        print(f"  [FAIL] {label}  {detail}")


def head(t):
    print(f"\n{'=' * 66}\n{t}\n{'=' * 66}")


def set_commission(mode, fixed=None, percent=None):
    from app.db.session import SessionLocal
    from app.models.app_settings import AppSettings

    db = SessionLocal()
    try:
        values = {"commission_mode": mode}
        if fixed is not None:
            values["commission_fixed"] = str(fixed)
        if percent is not None:
            values["commission_percent"] = str(percent)
        for key, value in values.items():
            row = db.query(AppSettings).filter(AppSettings.key == key).first()
            if row is None:
                db.add(AppSettings(key=key, value=value))
            else:
                row.value = value
        db.commit()
    finally:
        db.close()


def read_setting(key):
    from app.db.session import SessionLocal
    from app.models.app_settings import AppSettings

    db = SessionLocal()
    try:
        row = db.query(AppSettings).filter(AppSettings.key == key).first()
        return None if row is None else row.value
    finally:
        db.close()


def new_account(role="client"):
    phone = f"9989{(int(time.time() * 1000) + len(created_phones) * 7919) % 100000000:08d}"
    requests.post(f"{API}/auth/verify-otp", json={"phone": phone, "otp_code": otp_code(phone, API)})
    r = requests.post(f"{API}/auth/register",
                      json={"full_name": "Sinov", "phone": phone, "role": role})
    if r.status_code != 200:
        raise RuntimeError(f"ro'yxatdan o'tmadi {phone}: {r.status_code} {r.text}")
    created_phones.append(phone)
    login = requests.post(f"{API}/auth/verify-otp",
                          json={"phone": phone, "otp_code": otp_code(phone, API)}).json()
    return {"Authorization": f"Bearer {login['access_token']}"}


def topup(hdr, amount):
    """
    Hisob to'ldirish — Rahmat (Multicard) orqali.

    Mantiq _topup.py da: ilgari bu funksiya har bir testda o'z nusxasi
    bilan turardi va to'lov tizimi almashganda oltita joyni tuzatish
    kerak bo'ldi.
    """
    return _rahmat_topup(hdr, amount, API)


def balances(hdr):
    b = requests.get(f"{API}/balance/me", headers=hdr).json()
    return Decimal(str(b["balance"])), Decimal(str(b["frozen_balance"]))


def make_listing_raw(hdr, budget):
    """E'lon yaratish so'rovi — javobni qaytaradi (xato ham tekshiriladi)."""
    start = datetime.now() + timedelta(days=1)
    payload = {
        "title": "Sinov e'loni",
        "description": "pul tekshiruvi",
        "address": "Toshkent",
        "needed_from": start.strftime("%Y-%m-%d"),
        "needed_to": (start + timedelta(days=2)).strftime("%Y-%m-%d"),
        "contact_phone": "998901110002",
    }
    if budget is not None:
        payload["budget"] = str(budget)
    return requests.post(f"{API}/listings/", headers=hdr, json=payload)


def make_listing(hdr, budget):
    r = make_listing_raw(hdr, budget)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"e'lon yaratilmadi: {r.status_code} {r.text}")
    return r.json()["id"]


def budget_rows(listing_id):
    from sqlalchemy import text
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        return db.execute(
            text("SELECT amount FROM budget_reserves WHERE listing_id = :i"),
            {"i": listing_id},
        ).fetchall()
    finally:
        db.close()


def cleanup():
    from sqlalchemy import text
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        if created_phones:
            db.execute(text("DELETE FROM users WHERE phone = ANY(:ps)"), {"ps": created_phones})
            db.execute(text("DELETE FROM otp_verifications WHERE phone = ANY(:ps)"),
                       {"ps": created_phones})
            db.commit()
    finally:
        db.close()


def set_frozen(hdr_phone_idx, amount):
    """Muallifga 'boshqa' muzlatma (masalan, buyurtma eskrou) qo'yadi."""
    from sqlalchemy import text
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        db.execute(text(
            "UPDATE balances SET frozen_balance = frozen_balance + :a "
            "WHERE user_id = (SELECT id FROM users WHERE phone = :p)"),
            {"a": amount, "p": created_phones[hdr_phone_idx]})
        db.commit()
    finally:
        db.close()


def main():
    saved_mode = read_setting("commission_mode")
    saved_fixed = read_setting("commission_fixed")

    try:
        set_commission("fixed", fixed=5000)
        author = new_account("client")   # created_phones[0]
        taker = new_account("client")    # created_phones[1]

        head("1. Joylash bepul, hech narsa muzlamaydi")
        lid = make_listing(author, 100000)
        bal, frozen = balances(author)
        check("nol balansda ham joylandi", lid > 0)
        check("hech narsa muzlatilmadi", frozen == 0 and bal == 0, f"{bal} / {frozen}")

        head("2. Ijrochi balansi bo'sh — olib bo'lmaydi")
        r = requests.post(f"{API}/listings/{lid}/take", headers=taker)
        check("bo'sh balans bilan olish — 400", r.status_code == 400, f"{r.status_code} {r.text[:120]}")
        topup(taker, 20000)
        r = requests.post(f"{API}/listings/{lid}/take", headers=taker)
        check("balans bor — oldi", r.status_code == 200, f"{r.status_code} {r.text[:120]}")

        head("3. Muallifda 100 000 yo'q — tasdiqlab bo'lmaydi")
        r = requests.post(f"{API}/listings/{lid}/confirm", headers=author)
        check("pul yo'q — 400", r.status_code == 400, f"{r.status_code} {r.text[:120]}")
        topup(author, 200000)
        r = requests.post(f"{API}/listings/{lid}/confirm", headers=author)
        check("tasdiqlandi", r.status_code == 200, f"{r.status_code} {r.text[:120]}")
        bal, frozen = balances(author)
        check("100 000 zalog muzladi", frozen == Decimal("100000"), f"frozen={frozen}")
        check("balansdan yechilmadi", bal == Decimal("200000"), f"balans={bal}")

        head("4. Yakunlash: zalog qaytadi, ulush ijrochidan")
        taker_before, _ = balances(taker)
        r = requests.post(f"{API}/listings/{lid}/finish", headers=author)
        check("yakunlandi", r.status_code == 200, f"{r.status_code} {r.text[:120]}")
        bal, frozen = balances(author)
        check("muallif puli joyida", bal == Decimal("200000"), f"balans={bal}")
        check("zalog qaytdi", frozen == 0, f"frozen={frozen}")
        taker_after, _ = balances(taker)
        check("ijrochidan 5 000 ulush yechildi", taker_before - taker_after == Decimal("5000"),
              f"farq={taker_before - taker_after}")
        rows = budget_rows(lid)
        check("ulush budjetga yozildi", len(rows) == 1 and Decimal(str(rows[0][0])) == Decimal("5000"), str(rows))

        head("5. Zalogsiz e'lonni bekor qilish BOSHQA muzlatmaga tegmaydi")
        set_frozen(0, 150000)            # buyurtma eskrou o'rniga
        lid2 = make_listing(author, 50000)
        requests.post(f"{API}/listings/{lid2}/take", headers=taker)   # taken, zalog yo'q
        requests.post(f"{API}/listings/{lid2}/cancel", headers=author)
        _, frozen = balances(author)
        check("eskrou 150 000 joyida", frozen == Decimal("150000"), f"frozen={frozen}")

        head("6. Muddat tugashi ham boshqa muzlatmaga tegmaydi")
        lid_exp = make_listing(author, 70000)
        from sqlalchemy import text as _text
        from app.db.session import SessionLocal as _Session
        db = _Session()
        try:
            db.execute(_text("UPDATE listings SET expires_at = NOW() - INTERVAL '1 day' WHERE id = :i"),
                       {"i": lid_exp})
            db.commit()
        finally:
            db.close()
        requests.get(f"{API}/listings/feed", headers=taker)   # expire_stale
        _, frozen = balances(author)
        check("muddat tugadi — eskrou joyida", frozen == Decimal("150000"), f"frozen={frozen}")

        head("7. Tasdiqlangan e'lonni bekor qilish — faqat o'z zalogi qaytadi")
        topup(author, 100000)            # bo'sh: 300 000 - 150 000 = 150 000
        lid3 = make_listing(author, 80000)
        requests.post(f"{API}/listings/{lid3}/take", headers=taker)
        requests.post(f"{API}/listings/{lid3}/confirm", headers=author)
        _, frozen = balances(author)
        check("zalog qo'shildi", frozen == Decimal("250000"), f"frozen={frozen}")
        requests.post(f"{API}/listings/{lid3}/cancel", headers=author)
        _, frozen = balances(author)
        check("bekor — zalog qaytdi, eskrou qoldi", frozen == Decimal("150000"), f"frozen={frozen}")

        head("8. Foiz rejimi: ulush kelishilgan narxdan")
        set_commission("percent", percent=10)
        topup(taker, 20000)
        lid4 = make_listing(author, 100000)
        requests.post(f"{API}/listings/{lid4}/take", headers=taker)
        requests.post(f"{API}/listings/{lid4}/confirm", headers=author)
        taker_before, _ = balances(taker)
        requests.post(f"{API}/listings/{lid4}/finish", headers=author)
        taker_after, _ = balances(taker)
        check("foizda ijrochidan 10 000 yechildi", taker_before - taker_after == Decimal("10000"),
              f"farq={taker_before - taker_after}")
    finally:
        set_commission(saved_mode or "fixed",
                       fixed=saved_fixed if saved_fixed is not None else 5000)
        cleanup()

    print(f"\n{'=' * 66}\nITOG: {ok_count} o'tdi, {fail_count} yiqildi\n{'=' * 66}")
    return 1 if fail_count else 0


if __name__ == "__main__":
    sys.exit(main())
