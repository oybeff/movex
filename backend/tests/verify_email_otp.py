"""
Kod emailga, SMS — zaxira (Sherzodbek 15.12.2026). Server OTP_TEST_MODE da
bo'lishi kerak: kod javobda keladi, xat ham, SMS ham yuborilmaydi.

  1. Eski ilova (channel yo'q) — doim SMS
  2. Yangi raqam, email yo'q — need_email
  3. Yangi raqam + email — kod emailga, ro'yxatdan o'tishda email yoziladi,
     phone_verified = false
  4. Bor raqam — kod SAQLANGAN emailga; so'rovdagi boshqa email e'tiborsiz
  5. Bor raqam, emaili yo'q — SMS
  6. Band email bilan ro'yxatdan o'tish — 400
  7. channel=sms — SMS, ro'yxatdan o'tsa phone_verified = true
  8. Shablon: kod va niqoblangan manzil
"""
import os
import random
import sys

import requests
from sqlalchemy import text

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.core.config import settings  # noqa: E402

API = os.environ.get("API", "http://127.0.0.1:8000")
ok_count = fail_count = 0


def check(label, cond, detail=""):
    global ok_count, fail_count
    if cond:
        ok_count += 1
        print(f"  [OK]   {label}")
    else:
        fail_count += 1
        print(f"  [FAIL] {label}  {detail}")


def sql(q, **kw):
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        r = db.execute(text(q), kw)
        rows = r.fetchall() if r.returns_rows else None
        db.commit()
        return rows
    finally:
        db.close()


def phone():
    return "99890" + str(random.randint(1000000, 9999999))


def send(p, **kw):
    return requests.post(f"{API}/auth/send-otp", json={"phone": p, **kw})


def verify_and_register(p, code, name):
    r = requests.post(f"{API}/auth/verify-otp", json={"phone": p, "otp_code": code})
    assert r.status_code == 200, r.text
    r = requests.post(f"{API}/auth/register", json={"phone": p, "full_name": name, "role": "client"})
    assert r.status_code == 200, r.text


phones = []
tag = random.randint(10000, 99999)
mail_a = f"sinov.{tag}@example.com"
try:
    print("1. Eski ilova")
    p1 = phone(); phones.append(p1)
    r = send(p1)
    check("channel yo'q — SMS", r.status_code == 200 and r.json().get("channel") == "sms", r.text[:200])

    print("2. Yangi raqam, email yo'q")
    p2 = phone(); phones.append(p2)
    r = send(p2, channel="auto")
    check("need_email", r.status_code == 200 and r.json().get("need_email") is True
          and r.json().get("success") is False, r.text[:200])
    r = send(p2, channel="auto", email="noto'g'ri")
    check("yomon email — 400", r.status_code == 400, r.status_code)

    print("3. Yangi raqam + email")
    r = send(p2, channel="auto", email=mail_a.upper())
    j = r.json()
    check("kod emailga", r.status_code == 200 and j.get("channel") == "email", r.text[:200])
    check("manzil niqoblangan", j.get("destination", "").startswith("si") and "@example.com" in j.get("destination", "")
          and mail_a not in j.get("destination", ""), j.get("destination"))
    code = sql("SELECT otp_code FROM otp_verifications WHERE phone=:p ORDER BY created_at DESC LIMIT 1", p=p2)[0][0]
    verify_and_register(p2, code, "Sinov Email")
    u = sql("SELECT email, phone_verified FROM users WHERE phone=:p", p=p2)[0]
    check("email hisobga yozildi (kichik harf)", u[0] == mail_a, str(u))
    check("phone_verified = false", u[1] is False, str(u))

    print("4. Bor raqam — saqlangan email")
    r = send(p2, channel="auto", email="hacker@example.com")
    j = r.json()
    check("kod SAQLANGAN emailga", j.get("channel") == "email" and j.get("destination", "").startswith("si"), r.text[:200])
    row = sql("SELECT email FROM otp_verifications WHERE phone=:p ORDER BY created_at DESC LIMIT 1", p=p2)[0]
    check("so'rovdagi email ishlatilmadi", row[0] == mail_a, str(row))

    print("5. Bor raqam, email yo'q")
    p5 = phone(); phones.append(p5)
    r = send(p5, channel="sms")
    code = sql("SELECT otp_code FROM otp_verifications WHERE phone=:p ORDER BY created_at DESC LIMIT 1", p=p5)[0][0]
    verify_and_register(p5, code, "Sinov SMS")
    u = sql("SELECT email, phone_verified FROM users WHERE phone=:p", p=p5)[0]
    check("7. SMS bilan — phone_verified = true, email yo'q", u[1] is True and u[0] is None, str(u))
    r = send(p5, channel="auto")
    check("emaili yo'q — SMS", r.json().get("channel") == "sms", r.text[:200])

    print("6. Band email")
    p6 = phone(); phones.append(p6)
    r = send(p6, channel="auto", email=mail_a)
    check("band email — 400", r.status_code == 400, f"{r.status_code} {r.text[:120]}")

    print("8. Shablon")
    from app.services import email_service as es
    subj, html_body, txt = es.otp_email("4821", "uz", 5)
    check("mavzuda kod", subj.startswith("4821"))
    check("HTMLda kod va logotip", "4&nbsp;8&nbsp;2&nbsp;1" in html_body and "MoveX" in html_body)
    subj, html_body, txt = es.otp_email("4821", "ru", 5)
    check("ruscha matn", "Код подтверждения" in html_body and "4821" in txt)
    _, inv, _ = es.admin_invite_email("https://movexgo.uz/panel/invite.php?t=a<b", "Ali <x>", "Operator", "Super")
    check("taklifda HTML ekranlangan", "Ali &lt;x&gt;" in inv and "t=a&lt;b" in inv)
    check("mask_email", es.mask_email("aziz.karimov@gmail.com").startswith("az") and
          es.mask_email("aziz.karimov@gmail.com").endswith("@gmail.com"))
finally:
    sql("DELETE FROM users WHERE phone = ANY(:p)", p=phones)
    sql("DELETE FROM otp_verifications WHERE phone = ANY(:p)", p=phones)

print("=" * 66)
print(f"ИТОГ: {ok_count} пройдено, {fail_count} провалено")
print("=" * 66)
sys.exit(1 if fail_count else 0)
