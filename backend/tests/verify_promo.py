"""
Sovrinli o'yin (Шерзодбек 08.12.2026): referal, chipta, RANDOM qur'a.

Что сторожит:
  1. Приглашение засчитывается только внутри своей группы (клиент →
     клиент, водитель → водитель); неверный код регистрацию не ломает.
  2. Билеты — только после условия акции, их столько, сколько задал админ;
     пригласивший получает уведомление.
  3. Акции одной группы не пересекаются по времени.
  4. Жеребьёвка: не раньше конца акции, один раз, человек выигрывает не
     больше одного раза, результат пересчитывается по seed (verify),
     заблокированный не участвует, водитель без одобрения не участвует.
  5. Результат неизменяем: UPDATE/DELETE результатов падает в базе,
     меняется только отметка «вручён». Призы после жеребьёвки не правятся.
  6. Победителям — уведомление; в приложении номер скрыт.
  7. SMS-приглашение: лимиты (зарегистрированный номер, повтор, 5 в сутки).
  8. Ссылка /r/КОД: Android — в Google Play с кодом в referrer.

Ishga tushirish (server ishlab turgan holda):
    API=http://127.0.0.1:8010 venv/bin/python tests/verify_promo.py
"""
import os
import sys
import time
from datetime import datetime, timedelta, timezone

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _auth import otp_code  # noqa: E402

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)

from sqlalchemy import text  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402

API = os.environ.get("API", "http://127.0.0.1:8000")
SECRET = {"X-Admin-Secret": settings.ADMIN_INTERNAL_SECRET}
TZ = timezone(timedelta(hours=5))

ok_count = fail_count = 0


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


def sql(query, **params):
    db = SessionLocal()
    try:
        result = db.execute(text(query), params)
        db.commit()
        try:
            return result.fetchall()
        except Exception:
            return None
    finally:
        db.close()


def sql_fails(query, **params) -> bool:
    db = SessionLocal()
    try:
        db.execute(text(query), params)
        db.commit()
        return False
    except Exception:
        db.rollback()
        return True
    finally:
        db.close()


_seq = [0]


def fresh_phone() -> str:
    _seq[0] += 1
    return f"99877{(int(time.time() * 100) + _seq[0]) % 10000000:07d}"


def register(role, name, code=None, source=None):
    phone = fresh_phone()
    requests.post(f"{API}/auth/verify-otp", json={"phone": phone, "otp_code": otp_code(phone, API)})
    body = {"full_name": name, "phone": phone, "role": role}
    if code:
        body["referral_code"] = code
        if source:
            body["referral_source"] = source
    r = requests.post(f"{API}/auth/register", json=body)
    if r.status_code != 200:
        raise RuntimeError(f"register {phone}: {r.status_code} {r.text}")
    b = r.json()
    return b["user_id"], {"Authorization": f"Bearer {b['access_token']}"}, phone


def approve_driver(uid):
    """Как видит сервер одобрение: транзакция подарка выдаётся ровно при нём."""
    sql("INSERT INTO balance_transactions (user_id, amount, type, status, description) "
        "VALUES (:u, 1, 'bonus', 'completed', 'test promo approve')", u=uid)


def iso(dt):
    return dt.isoformat()


def campaign(aud, title, condition, tpr=1, winners=3, starts=None, ends=None):
    now = datetime.now(TZ)
    return requests.post(f"{API}/promo/internal/campaigns", headers=SECRET, json={
        "audience": aud, "title": title, "condition": condition,
        "starts_at": iso(starts or now - timedelta(hours=2)),
        "ends_at": iso(ends or now + timedelta(hours=1)),
        "tickets_per_referral": tpr, "winners_count": winners,
    })


def my_tickets(headers):
    return requests.get(f"{API}/promo/me", headers=headers).json()


# Хвосты прошлых прогонов: неразыгранные тестовые акции мешали бы новым
# (пересечение по времени). Разыгранные база удалить не даёт — и не надо.
sql("DELETE FROM promo_campaigns WHERE title LIKE 'TEST %' AND status = 'active'")
# Настоящие акции тест НЕ трогает: если в базе идёт акция, пересечение
# по времени уронит тест (409) — это честнее, чем молча сдвинуть чужую.

head("1. Kod va havola")
a_id, a_h, a_phone = register("client", "Promo Inviter Aziz")
m = my_tickets(a_h)
check("код 7 символов", len(m.get("code", "")) == 7, m)
check("ссылка movexgo.uz/r/КОД", m.get("link", "").endswith("/r/" + m.get("code", "")), m.get("link"))
check("группа client", m.get("audience") == "client")
code_a = m["code"]
check("check-code: свой код валиден", requests.get(f"{API}/promo/check-code/{code_a}").json().get("valid") is True)
check("check-code: мусор невалиден", requests.get(f"{API}/promo/check-code/ZZZZ999").json().get("valid") is False)

head("2. Aksiya (mijozlar), shart — ro'yxatdan o'tdi, 2 chipta")
r = campaign("client", "TEST mijozlar", "registered", tpr=2, winners=2)
check("акция создана", r.status_code == 200, r.text[:200])
cc = r.json()
r2 = campaign("client", "TEST ustma-ust", "registered")
check("пересечение по времени — 409", r2.status_code == 409, r2.status_code)
r3 = campaign("client", "TEST shart", "docs_approved")
check("условие чужой группы — 400", r3.status_code == 400, r3.status_code)
for t, q in (("Smartfon", 1), ("Powerbank", 2)):
    rp = requests.post(f"{API}/promo/internal/campaigns/{cc['id']}/prizes", headers=SECRET,
                       json={"title": t, "quantity": q})
    check(f"приз «{t}» добавлен", rp.status_code == 200, rp.text[:200])
check("без секрета — 403",
      requests.post(f"{API}/promo/internal/campaigns/{cc['id']}/prizes", json={"title": "x"}).status_code == 403)

b_id, b_h, _ = register("client", "Promo Friend Bek", code_a, "link")
m = my_tickets(a_h)
check("пригласивший: 1 приглашён, 1 засчитан", m["invited"] == 1 and m["confirmed"] == 1, m)
check("пригласивший: 2 билета в акции", len(m["tickets"]) == 2, m["tickets"])
check("код билета C-XXXXXXXX", all(t.startswith("C-") and len(t) == 10 for t in m["tickets"]), m["tickets"])
check("уведомление promo_ticket",
      bool(sql("SELECT 1 FROM notifications WHERE user_id=:u AND type='promo_ticket'", u=a_id)))
src = sql("SELECT source FROM referrals WHERE invitee_id=:u", u=b_id)
check("источник link записан", src and src[0][0] == "link", src)

d_id, _, _ = register("owner", "Promo Wrong Group", code_a)
check("водитель по коду клиента — не засчитан",
      not sql("SELECT 1 FROM referrals WHERE invitee_id=:u", u=d_id))
e_id, _, _ = register("client", "Promo Bad Code", "NOPE0000")
check("неверный код — регистрация прошла, приглашения нет",
      not sql("SELECT 1 FROM referrals WHERE invitee_id=:u", u=e_id))

# ещё два пригласивших — чтобы было из кого выбирать
c2_id, c2_h, _ = register("client", "Promo Second Sardor")
code_c2 = my_tickets(c2_h)["code"]
register("client", "Promo Friend Two", code_c2)
c3_id, c3_h, _ = register("client", "Promo Blocked Bobur")
code_c3 = my_tickets(c3_h)["code"]
register("client", "Promo Friend Three", code_c3)
sql("UPDATE users SET is_blocked = true WHERE id = :u", u=c3_id)

head("3. Qur'a")
rd = requests.post(f"{API}/promo/internal/campaigns/{cc['id']}/draw", headers=SECRET, json={"admin_id": None})
check("до конца акции — 409", rd.status_code == 409, rd.status_code)
sql("UPDATE promo_campaigns SET ends_at = now() - interval '1 minute' WHERE id = :c", c=cc["id"])
pv = requests.get(f"{API}/promo/internal/campaigns/{cc['id']}/preview", headers=SECRET).json()
check("превью: 2 участника (заблокированный исключён)", pv.get("participants") == 2, pv)
check("превью: исключённые билеты посчитаны", pv.get("tickets_excluded") == 2, pv)
check("превью: можно разыгрывать", pv.get("can_draw") is True, pv)
rd = requests.post(f"{API}/promo/internal/campaigns/{cc['id']}/draw", headers=SECRET, json={"admin_id": None})
check("розыгрыш прошёл", rd.status_code == 200, rd.text[:300])
dr = rd.json()
ws = sql("SELECT user_id, ticket_code, prize_title, place, id FROM promo_winners WHERE draw_id=:d ORDER BY place",
         d=dr.get("draw_id"))
check("победителей 2 (= участников, призов 3)", len(ws) == 2, ws)
check("каждый выигрывает один раз", len({w[0] for w in ws}) == len(ws), ws)
check("заблокированный не выиграл", all(w[0] != c3_id for w in ws), ws)
check("1-е место — первый приз", ws and ws[0][2] == "Smartfon", ws)
owners = {t[0]: t[1] for t in sql("SELECT code, user_id FROM promo_tickets WHERE campaign_id=:c", c=cc["id"])}
check("выигравший билет принадлежит победителю", all(owners.get(w[1]) == w[0] for w in ws))
vf = requests.get(f"{API}/promo/internal/draws/{dr['draw_id']}/verify", headers=SECRET).json()
check("verify: снимок и победители сходятся", vf.get("ok") is True, vf)
rd2 = requests.post(f"{API}/promo/internal/campaigns/{cc['id']}/draw", headers=SECRET, json={})
check("повторный розыгрыш — 409", rd2.status_code == 409, rd2.status_code)
check("уведомление promo_won победителю",
      bool(sql("SELECT 1 FROM notifications WHERE user_id=:u AND type='promo_won'", u=ws[0][0])))

head("4. O'zgartirib bo'lmaydi")
check("UPDATE победителя — запрещён базой",
      sql_fails("UPDATE promo_winners SET user_id = :u WHERE id = :w", u=b_id, w=ws[0][4]))
check("DELETE победителя — запрещён базой", sql_fails("DELETE FROM promo_winners WHERE id = :w", w=ws[0][4]))
check("UPDATE розыгрыша — запрещён базой",
      sql_fails("UPDATE promo_draws SET seed = 'x' WHERE id = :d", d=dr["draw_id"]))
check("DELETE розыгрыша — запрещён базой", sql_fails("DELETE FROM promo_draws WHERE id = :d", d=dr["draw_id"]))
rdl = requests.post(f"{API}/promo/internal/winners/{ws[0][4]}/delivered", headers=SECRET, json={"admin_id": None})
check("отметка «вручён» — можно", rdl.status_code == 200 and rdl.json().get("delivered_at"), rdl.text[:200])
rp = requests.post(f"{API}/promo/internal/campaigns/{cc['id']}/prizes", headers=SECRET, json={"title": "Yangi"})
check("приз после розыгрыша — 409", rp.status_code == 409, rp.status_code)
rc = requests.post(f"{API}/promo/internal/campaigns", headers=SECRET, json={
    "id": cc["id"], "audience": "client", "title": "TEST x", "condition": "registered",
    "starts_at": cc["starts_at"], "ends_at": cc["ends_at"]})
check("правка разыгранной акции — 409", rc.status_code == 409, rc.status_code)

pw = requests.get(f"{API}/promo/winners", headers=b_h).json()
mine = next((d for d in pw if d["draw_uid"] == dr["draw_uid"]), None)
check("приложение видит розыгрыш", mine is not None, pw[:1])
if mine:
    w0 = mine["winners"][0]
    check("номер скрыт", "***" in w0["phone"] and w0["phone"].startswith("+998"), w0)
    check("имя сокращено (Имя Ф.)", w0["name"].endswith("."), w0)

head("5. Haydovchilar: shart — hujjatlar tasdiqlandi")
rdc = campaign("driver", "TEST haydovchilar", "docs_approved", tpr=1, winners=1)
check("акция водителей создана (не мешает клиентской)", rdc.status_code == 200, rdc.text[:200])
dc = rdc.json()
requests.post(f"{API}/promo/internal/campaigns/{dc['id']}/prizes", headers=SECRET,
              json={"title": "Motor moyi", "quantity": 1})
x_id, x_h, _ = register("owner", "Promo Driver Xasan")
code_x = my_tickets(x_h)["code"]
y_id, y_h, _ = register("owner", "Promo Driver Yusuf", code_x)
check("до одобрения — билета нет", len(my_tickets(x_h)["tickets"]) == 0)
approve_driver(y_id)
check("после одобрения — билет есть", len(my_tickets(x_h)["tickets"]) == 1)
sql("UPDATE promo_campaigns SET ends_at = now() - interval '1 minute' WHERE id = :c", c=dc["id"])
pv = requests.get(f"{API}/promo/internal/campaigns/{dc['id']}/preview", headers=SECRET).json()
check("пригласивший без одобрения — не участвует", pv.get("participants") == 0, pv)
approve_driver(x_id)
pv = requests.get(f"{API}/promo/internal/campaigns/{dc['id']}/preview", headers=SECRET).json()
check("одобрен — участвует", pv.get("participants") == 1, pv)
rd = requests.post(f"{API}/promo/internal/campaigns/{dc['id']}/draw", headers=SECRET, json={})
check("розыгрыш водителей прошёл", rd.status_code == 200, rd.text[:200])
ws = sql("SELECT user_id FROM promo_winners WHERE draw_id=:d", d=rd.json().get("draw_id"))
check("победил водитель-пригласивший", ws and ws[0][0] == x_id, ws)
check("клиент не видит розыгрыш водителей",
      all(d["draw_uid"] != rd.json().get("draw_uid") for d in requests.get(f"{API}/promo/winners", headers=b_h).json()))

head("6. Aksiyadan tashqari chipta yo'qolmaydi")
z_id, z_h, _ = register("client", "Promo Gap Zafar")
code_z = my_tickets(z_h)["code"]
register("client", "Promo Gap Friend", code_z)
w = sql("SELECT campaign_id FROM promo_tickets WHERE user_id=:u", u=z_id)
check("акции нет — билет ждёт (campaign_id NULL)", w and w[0][0] is None, w)
check("экран: 1 билет в ожидании", my_tickets(z_h).get("tickets_waiting") == 1)
rn = campaign("client", "TEST keyingi", "registered", starts=datetime.now(TZ) + timedelta(days=1),
              ends=datetime.now(TZ) + timedelta(days=30))
w = sql("SELECT campaign_id FROM promo_tickets WHERE user_id=:u", u=z_id)
check("новая акция забрала ожидающий билет", w and w[0][0] == rn.json().get("id"), w)
sql("DELETE FROM promo_campaigns WHERE id = :c", c=rn.json().get("id"))

head("6b. Eng ko'p ball (leaderboard, Шерзодбек 12.12.2026)")
rb = requests.post(f"{API}/promo/internal/campaigns", headers=SECRET, json={
    "audience": "client", "title": "TEST ball", "condition": "registered", "mode": "nonsense",
    "starts_at": iso(datetime.now(TZ) - timedelta(minutes=1)), "ends_at": iso(datetime.now(TZ) + timedelta(hours=1))})
check("неизвестный режим — 400", rb.status_code == 400, rb.status_code)
rb = requests.post(f"{API}/promo/internal/campaigns", headers=SECRET, json={
    "audience": "client", "title": "TEST ball", "condition": "registered", "mode": "leaderboard",
    "tickets_per_referral": 1, "winners_count": 2,
    "starts_at": iso(datetime.now(TZ) - timedelta(minutes=1)), "ends_at": iso(datetime.now(TZ) + timedelta(hours=1))})
check("акция «по баллам» создана", rb.status_code == 200 and rb.json().get("mode") == "leaderboard", rb.text[:200])
lb = rb.json()
requests.post(f"{API}/promo/internal/campaigns/{lb['id']}/prizes", headers=SECRET, json={"title": "Kubok", "quantity": 2})
# L1 набирает 3 балла раньше L3 (у L3 тоже 3) — при равенстве выигрывает L1; у L2 один балл
l1_id, l1_h, _ = register("client", "Lider Birinchi")
l2_id, l2_h, _ = register("client", "Lider Ikkinchi")
l3_id, l3_h, _ = register("client", "Lider Uchinchi")
codes = {u: my_tickets(h)["code"] for u, h in ((l1_id, l1_h), (l2_id, l2_h), (l3_id, l3_h))}
for i in range(3):
    register("client", f"Lb Friend A{i}", codes[l1_id])
register("client", "Lb Friend B0", codes[l2_id])
for i in range(3):
    register("client", f"Lb Friend C{i}", codes[l3_id])
m1, m2 = my_tickets(l1_h), my_tickets(l2_h)
check("me: режим leaderboard", (m1.get("campaign") or {}).get("mode") == "leaderboard", m1.get("campaign"))
check("me: у L1 3 балла, 1-е место", m1.get("points") == 3 and m1.get("rank") == 1, (m1.get("points"), m1.get("rank")))
check("me: у L2 1 балл, 3-е место", m2.get("points") == 1 and m2.get("rank") == 3, (m2.get("points"), m2.get("rank")))
ld = m2.get("leaders") or []
check("me: топ по местам, «я» отмечен", [x["place"] for x in ld][:3] == [1, 2, 3] and ld[2].get("me") is True, ld)
check("me: имена сокращены", all(x["name"].endswith(".") for x in ld), ld)
sql("UPDATE promo_campaigns SET ends_at = now() - interval '1 minute' WHERE id = :c", c=lb["id"])
rd = requests.post(f"{API}/promo/internal/campaigns/{lb['id']}/draw", headers=SECRET, json={})
check("итоги по баллам подведены", rd.status_code == 200, rd.text[:300])
ws = sql("SELECT user_id FROM promo_winners WHERE draw_id=:d ORDER BY place", d=rd.json().get("draw_id"))
check("победители L1, затем L3 (равенство — кто раньше)", [w[0] for w in ws] == [l1_id, l3_id], ws)
alg = sql("SELECT algorithm FROM promo_draws WHERE id=:d", d=rd.json().get("draw_id"))
check("алгоритм leaderboard-points-v1", alg and alg[0][0] == "leaderboard-points-v1", alg)
vf = requests.get(f"{API}/promo/internal/draws/{rd.json().get('draw_id')}/verify", headers=SECRET).json()
check("verify по баллам сходится", vf.get("ok") is True, vf)
pw = requests.get(f"{API}/promo/winners", headers=l2_h).json()
mine = next((d for d in pw if d["draw_uid"] == rd.json().get("draw_uid")), None)
check("приложение: режим и баллы победителей",
      mine is not None and mine.get("mode") == "leaderboard" and [w.get("points") for w in mine["winners"]] == [3, 3],
      mine)

head("7. SMS taklif")
r = requests.post(f"{API}/promo/invite-sms", headers=a_h, json={"phone": a_phone})
check("себе — 400", r.status_code == 400, r.status_code)
r = requests.post(f"{API}/promo/invite-sms", headers=a_h, json={"phone": sql("SELECT phone FROM users WHERE id=:u", u=b_id)[0][0]})
check("зарегистрированному — 409", r.status_code == 409, r.status_code)
base = fresh_phone()
r = requests.post(f"{API}/promo/invite-sms", headers=a_h, json={"phone": base})
check("новому номеру — отправлено (тестовый режим)", r.status_code == 200, r.text[:200])
r = requests.post(f"{API}/promo/invite-sms", headers=a_h, json={"phone": base})
check("тот же номер повторно — 409", r.status_code == 409, r.status_code)
codes = [requests.post(f"{API}/promo/invite-sms", headers=a_h, json={"phone": fresh_phone()}).status_code
         for _ in range(6)]
check("лимит 5 в сутки — дальше 429", codes.count(200) == 4 and codes[-1] == 429, codes)

head("8. Havola /r/KOD")
r = requests.get(f"{API}/r/{code_a}", headers={"User-Agent": "Mozilla/5.0 (Linux; Android 14)"}, allow_redirects=False)
loc = r.headers.get("location", "")
check("Android → Google Play клиента с кодом",
      r.status_code == 302 and "id=uz.movexgo.app" in loc and f"ref%3D{code_a}" in loc, loc)
r = requests.get(f"{API}/r/{code_x}", headers={"User-Agent": "Mozilla/5.0 (Linux; Android 14)"}, allow_redirects=False)
check("код водителя → MoveX GO Driver", "id=uz.movexgo.driver" in r.headers.get("location", ""), r.headers.get("location"))
r = requests.get(f"{API}/r/{code_a}", headers={"User-Agent": "Mozilla/5.0 (iPhone)"}, allow_redirects=False)
check("iPhone → страница с кодом", r.status_code == 200 and code_a in r.text, r.status_code)
r = requests.get(f"{API}/r/NOPE0000", allow_redirects=False)
check("неизвестный код → на главную", r.status_code == 302, r.status_code)

print(f"\n{ok_count} OK, {fail_count} FAIL")
sys.exit(1 if fail_count else 0)
