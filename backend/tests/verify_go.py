"""
Go bonus (Шерзодбек 31.12.2026): ball, vazifalar, sovg'alar, reyting.

Что сторожит:
  1. Go за приглашение — только после регистрации; SMS и Telegram стоят
     по-разному; дневной лимит; один телефон — один аккаунт.
  2. Ни одно задание не даёт Go дважды; за «первый заказ», «профиль» и
     «7 дней» кнопкой Go не получить.
  3. Обмен: двойное нажатие и 8 одновременных запросов списывают один раз,
     остаток и баланс не уходят в минус, отказ возвращает всё.
  4. «День без комиссии» даёт комиссию 0 только своему владельцу, второй
     подарок продлевает первый.
  5. Приоритет: заказ сначала видят водители с подарком.
  6. Рейтинг: Go за месяц + баллы за заказы, траты не вычитаются.
  7. Начислить/списать вручную может только super admin.

Ishga tushirish (server ishlab turgan holda):
    API=http://127.0.0.1:8010 venv/bin/python tests/verify_go.py
"""
import io
import os
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _auth import otp_code  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sqlalchemy import text  # noqa: E402

import app.models  # noqa: E402,F401
from app.core.config import settings  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services import go_service, pricing_service  # noqa: E402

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
        r = db.execute(text(query), params)
        rows = r.fetchall() if r.returns_rows else None
        db.commit()
        return rows
    finally:
        db.close()


_seq = [0]


def register(role, name, code=None, channel=None, device=None):
    _seq[0] += 1
    phone = f"99877{(int(time.time() * 100) + _seq[0]) % 10000000:07d}"
    h = {"X-Install-Id": device or uuid.uuid4().hex}
    requests.post(f"{API}/auth/verify-otp", json={"phone": phone, "otp_code": otp_code(phone, API)})
    body = {"full_name": name, "phone": phone, "role": role}
    if code:
        body.update(referral_code=code, referral_source="link", referral_channel=channel)
    r = requests.post(f"{API}/auth/register", json=body, headers=h)
    if r.status_code != 200:
        raise RuntimeError(f"register: {r.status_code} {r.text}")
    b = r.json()
    return b["user_id"], {"Authorization": f"Bearer {b['access_token']}", **h}


def get(path, h, **p):
    r = requests.get(f"{API}{path}", headers=h, params=p)
    return r.json() if r.status_code == 200 else {"status": r.status_code, "text": r.text}


def post(path, h, **body):
    return requests.post(f"{API}{path}", headers=h, json=body)


def bal(h):
    return get("/go/balance", h)["balance"]


def task(h, code):
    return next((t for t in get("/go/tasks", h) if t["code"] == code), None)


def admin(path, **body):
    return requests.post(f"{API}/go/internal{path}", headers=SECRET, json=body)


def give(uid, n):
    """Go для проверки обмена — как его видит база: и строка, и баланс."""
    sql("INSERT INTO go_balances (user_id) VALUES (:u) ON CONFLICT DO NOTHING", u=uid)
    sql("INSERT INTO go_transactions (user_id, amount, reason, ref_key, note) VALUES (:u,:n,'admin',:k,'test')",
        u=uid, n=n, k=uuid.uuid4().hex)
    sql("UPDATE go_balances SET balance = balance + :n WHERE user_id = :u", u=uid, n=n)


def done_order(driver, client, at=None):
    """Выполненная перевозка: заданиям важна только строка со статусом done."""
    sql("""INSERT INTO freight_orders (client_id, vehicle_code, needs_loader, loader_fee, from_latitude, from_longitude,
             to_latitude, to_longitude, distance_km, price_mode, price, payment_method, frozen_amount,
             driver_commission, driver_frozen, status, driver_id, finished_at)
           VALUES (:c, (SELECT code FROM delivery_vehicles LIMIT 1), false, 0, 41, 69, 41, 69, 1, 'km', 100000, 'cash',
             0, 0, 0, 'done', :d, :at)""", c=client, d=driver, at=at or datetime.now(TZ))


def ledger_ok(uid):
    return sql("""SELECT COALESCE((SELECT SUM(amount) FROM go_transactions WHERE user_id=:u),0)
                  = COALESCE((SELECT balance FROM go_balances WHERE user_id=:u),0)""", u=uid)[0][0]


def gift(**kw):
    body = dict(title="TEST sovga", category="other", price_go=50, audience="all", delivery="manual",
                status="hidden", cost_sum=0)
    body.update(kw)
    return admin("/gifts", **body)


sql("UPDATE gifts SET status = 'archived' WHERE title LIKE 'TEST%'")
sql("UPDATE app_settings SET value = to_json('0'::text) WHERE key = 'go_monthly_budget'")

head("1. Takliflar")
a, ah = register("client", "Go Aziz")
s = get("/go/balance", ah)
check("новый человек: баланс 0, код и ссылки есть", s.get("balance") == 0 and s["link_sms"].endswith("?c=sms"), s)
register("client", "Go Sms", s["code"], "sms")
check("SMS-приглашение: +5", bal(ah) == 5, bal(ah))
register("client", "Go Tg", s["code"], "tg")
check("Telegram-приглашение: +3", bal(ah) == 8, bal(ah))
register("client", "Go Code", s["code"])
check("код вручную — как Telegram: +3", bal(ah) == 11, bal(ah))
dev = uuid.uuid4().hex
register("client", "Go Phone1", s["code"], "sms", dev)
register("client", "Go Phone2", s["code"], "sms", dev)
check("второй аккаунт с того же телефона Go не даёт", bal(ah) == 16, bal(ah))
check("пометка «Shubhali»", sql("""SELECT 1 FROM referrals WHERE inviter_id=:u AND go_block='device'""", u=a))
time.sleep(.5)
check("повторный показ экрана ничего не добавляет", bal(ah) == 16, bal(ah))
check("уведомление о начислении", bool(sql("SELECT 1 FROM notifications WHERE user_id=:u AND type='go_award'", u=a)))
admin("/tasks/invite_sms", amount=5, limit_value=1, active=True)
b, bh = register("client", "Go Limit")
bcode = get("/go/balance", bh)["code"]
for i in range(3):
    register("client", f"Go Lim{i}", bcode, "sms")
check("дневной лимит 1: за троих +5", bal(bh) == 5, bal(bh))
admin("/tasks/invite_sms", amount=5, limit_value=20, active=True)
r = requests.get(f"{API}/r/{bcode}?c=sms", headers={"User-Agent": "Android"}, allow_redirects=False)
check("ссылка ведёт в Play с каналом", "%26ch%3Dsms" in r.headers.get("location", ""), r.headers.get("location"))

head("2. Vazifalar")
d, dh = register("owner", "Go Driver")
codes = {t["code"] for t in get("/go/tasks", dh)}
ccodes = {t["code"] for t in get("/go/tasks", ah)}
check("водителю — 10 заданий, клиенту — 5", len(codes) == 10 and len(ccodes) == 5, (codes, ccodes))
for _ in range(2):
    post("/go/tasks/tg_share/complete", dh)
check("поделиться каналом — +5 один раз", bal(dh) == 5, bal(dh))
with ThreadPoolExecutor(8) as ex:
    list(ex.map(lambda _: post("/go/tasks/ig_follow/complete", dh), range(8)))
check("Instagram: 8 нажатий разом — +5", bal(dh) == 10, bal(dh))
for c in ("first_order", "profile_full", "online_7days", "invite_first_order", "invite_sms"):
    post(f"/go/tasks/{c}/complete", dh)
check("остальные кнопкой не получить", bal(dh) == 10, bal(dh))
r = post("/go/tasks/tg_join/complete", dh)
check("канал без привязки Telegram — 409", r.status_code == 409, r.text)
r = post("/go/tasks/first_order/complete", ah)
check("клиенту водительское задание — 404", r.status_code == 404, r.status_code)

png = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
       b"\x00\x00\x00\rIDATx\x9cc\xf8\xcf\xc0\xf0\x1f\x00\x05\x00\x01\xff\x89\x99=\x1d\x00\x00\x00\x00IEND\xaeB`\x82")


def sticker():
    return requests.post(f"{API}/go/tasks/sticker/complete", headers=dh,
                         files={"photo": ("s.png", io.BytesIO(png), "image/png")})


r = sticker()
check("стикер отправлен — ждёт", r.status_code == 200 and r.json()["state"] == "pending", r.text[:200])
check("второй раз, пока ждёт, — 409", sticker().status_code == 409)
sid = sql("SELECT id FROM go_task_submissions WHERE user_id=:u", u=d)[0][0]
check("отказ без причины — 400", admin(f"/submissions/{sid}", ok=False).status_code == 400)
admin(f"/submissions/{sid}", ok=False, note="Rasm xira")
t = task(dh, "sticker")
check("отказ виден с причиной", t["state"] == "rejected" and t["reject_reason"] == "Rasm xira", t)
sticker()
sid = sql("SELECT max(id) FROM go_task_submissions WHERE user_id=:u", u=d)[0][0]
with ThreadPoolExecutor(4) as ex:
    list(ex.map(lambda _: admin(f"/submissions/{sid}", ok=True), range(4)))
check("одобрен: +30 один раз", bal(dh) == 40, bal(dh))

code_d = get("/go/balance", dh)["code"]
e, eh = register("owner", "Go Invited Driver", code_d, "tg")
check("приглашён водитель: +3", bal(dh) == 43, bal(dh))
done_order(e, a)
check("его первый заказ: ему +20", bal(eh) == 20, bal(eh))
check("пригласившему +20", bal(dh) == 63, bal(dh))
done_order(e, a)
check("второй заказ Go не даёт", (bal(eh), bal(dh)) == (20, 63), (bal(eh), bal(dh)))

sql("UPDATE users SET avatar_url='/x.png' WHERE id=:u", u=d)
for k in ("id_front", "id_back", "license_front", "license_back", "tech_front", "tech_back", "car_front", "car_back",
          "car_left"):
    sql("INSERT INTO driver_documents (user_id, kind, file_name, status) VALUES (:u,:k,'x','approved')", u=d, k=k)
check("профиль без одного документа — нет", bal(dh) == 63, bal(dh))
sql("INSERT INTO driver_documents (user_id, kind, file_name, status) VALUES (:u,'car_right','x','approved')", u=d)
check("профиль полный: +10", bal(dh) == 73, bal(dh))

today = datetime.now(TZ).date()
for i in range(1, 7):
    sql("INSERT INTO go_online_days VALUES (:u,:d,7200)", u=d, d=today - timedelta(days=i))
check("6 дней онлайн — прогресс 6, Go нет", task(dh, "online_7days")["progress"] == 6 and bal(dh) == 73)
sql("INSERT INTO go_online_days VALUES (:u,:d,7100)", u=d, d=today)
check("сегодня меньше 2 часов — нет", bal(dh) == 73)
sql("UPDATE go_online_days SET seconds=7200 WHERE user_id=:u AND day=:d", u=d, d=today)
check("7 дней: +15", bal(dh) == 88, bal(dh))
check("эти дни второй раз не считаются", task(dh, "online_7days")["progress"] == 0 and bal(dh) == 88)
b0 = {"latitude": 41.3, "longitude": 69.2, "online": True}
post("/drivers/heartbeat", eh, **b0)
sql("UPDATE driver_locations SET updated_at = now() - interval '12 seconds' WHERE user_id=:u", u=e)
r = post("/drivers/heartbeat", eh, **b0)
sec = sql("SELECT seconds FROM go_online_days WHERE user_id=:u", u=e)
check("сигналы складываются во время онлайн", sec and 11 <= sec[0][0] <= 15, (sec, r.status_code, r.text[:100]))
sql("UPDATE driver_locations SET updated_at = now() - interval '1 hour' WHERE user_id=:u", u=e)
post("/drivers/heartbeat", eh, **b0)
check("час без связи онлайном не считается", sql("SELECT seconds FROM go_online_days WHERE user_id=:u", u=e)[0][0] < 20)

head("3. Sovg'alar")
check("без картинки ручной подарок не включить", gift(status="active").status_code == 400)
check("без секрета — 403", requests.post(f"{API}/go/internal/gifts", json={}).status_code == 403)
gid = gift(stock=3).json()["id"]
check("скрытый не виден", gid not in [g["id"] for g in get("/gifts", ah)])
check("скрытый не обменять", post(f"/gifts/{gid}/redeem", ah).status_code == 404)
r = requests.post(f"{API}/go/internal/gifts/{gid}/image", headers=SECRET, files={"file": ("g.png", io.BytesIO(png), "image/png")})
check("картинка загружена", r.status_code == 200, r.text[:200])
gift(id=gid, stock=3, status="active")
check("включённый виден", gid in [g["id"] for g in get("/gifts", ah)])
r = post(f"/gifts/{gid}/redeem", ah)
check("не хватает Go — сколько ещё", r.status_code == 400 and "34" in r.text, r.text)
give(a, 984)  # 1000
key = uuid.uuid4().hex[:20]
with ThreadPoolExecutor(8) as ex:
    rs = list(ex.map(lambda _: post(f"/gifts/{gid}/redeem", ah, request_key=key), range(8)))
check("одна кнопка, 8 запросов: списано один раз", bal(ah) == 950, (bal(ah), [x.status_code for x in rs]))
check("и заявка одна", len(get("/gifts/my", ah)) == 1)
with ThreadPoolExecutor(8) as ex:
    rs = list(ex.map(lambda _: post(f"/gifts/{gid}/redeem", ah, request_key=uuid.uuid4().hex[:20]), range(8)))
check("остаток 2, 8 обменов: прошли 2", sorted(x.status_code for x in rs) == [200] * 2 + [409] * 6,
      [x.status_code for x in rs])
check("остаток 0, списано за два", sql("SELECT stock FROM gifts WHERE id=:g", g=gid)[0][0] == 0 and bal(ah) == 850)
check("«Tugadi»", next(g for g in get("/gifts", ah) if g["id"] == gid)["sold_out"] is True)
my = get("/gifts/my", ah)
gift(id=gid, stock=0, price_go=70, status="active")
check("отказ без причины — 400", admin(f"/redemptions/{my[0]['id']}", ok=False).status_code == 400)
with ThreadPoolExecutor(4) as ex:
    rs = list(ex.map(lambda _: admin(f"/redemptions/{my[0]['id']}", ok=False, note="Yo'q"), range(4)))
check("отказ: вернулись 50 (старая цена), один раз", bal(ah) == 900, (bal(ah), [x.status_code for x in rs]))
check("остаток вернулся", sql("SELECT stock FROM gifts WHERE id=:g", g=gid)[0][0] == 1)
admin(f"/redemptions/{my[1]['id']}", ok=True, note="Berdim")
my = get("/gifts/my", ah)
check("статусы у человека", my[0]["status"] == "rejected" and my[0]["reject_reason"] == "Yo'q" and my[1]["status"] == "done", my[:2])
check("закрытую заявку не изменить", admin(f"/redemptions/{my[1]['id']}", ok=False, note="x").status_code == 409)
check("push о подарке", len(sql("SELECT 1 FROM notifications WHERE user_id=:u AND type='go_gift'", u=a)) >= 5)
gift(id=gid, stock=10, per_user_limit=3, limit_period="month", status="active")
rs = [post(f"/gifts/{gid}/redeem", ah).status_code for _ in range(2)]
check("лимит 3 в месяц (2 уже взяты, отказ не в счёт)", rs == [200, 409], rs)
g2 = gift(title="TEST driver", audience="driver", stock=None).json()["id"]
requests.post(f"{API}/go/internal/gifts/{g2}/image", headers=SECRET, files={"file": ("g.png", io.BytesIO(png), "image/png")})
gift(id=g2, title="TEST driver", audience="driver", status="active", cost_sum=50000)
check("водительский подарок клиенту не виден", g2 not in [g["id"] for g in get("/gifts", ah)])
give(d, 2000)
r = post(f"/gifts/{g2}/redeem", dh)
check("водителю без заказов — 403", r.status_code == 403, r.text)
done_order(d, a)
before = bal(dh)
admin("/settings", values={"go_monthly_budget": "60000"})
rs = [post(f"/gifts/{g2}/redeem", dh).status_code for _ in range(2)]
spent = float(sql("""SELECT COALESCE(SUM(cost_sum),0) FROM gift_redemptions WHERE status<>'rejected'
                     AND created_at >= date_trunc('month', now() AT TIME ZONE 'Asia/Tashkent') AT TIME ZONE 'Asia/Tashkent'""")[0][0])
check("бюджет месяца останавливает ручные подарки", rs[-1] == 409 and spent <= 60000, (rs, spent))
admin("/settings", values={"go_monthly_budget": "0"})
check("даты: ещё не начался — не виден", gift(id=g2, title="TEST driver", audience="driver", status="active",
      starts_at=(datetime.now(TZ) + timedelta(days=1)).isoformat()).status_code == 200
      and g2 not in [g["id"] for g in get("/gifts", dh)])

head("4. Komissiyasiz kun")


def commission(uid):
    db = SessionLocal()
    try:
        return float(pricing_service.calculate_commission(db, 100000, 100000, driver_id=uid))
    finally:
        db.close()


sql("DELETE FROM app_settings WHERE key='commission_free_until'")
base = commission(d)
day = sql("SELECT id FROM gifts WHERE auto_action='commission_free' ORDER BY id LIMIT 1")[0][0]
r = post(f"/gifts/{day}/redeem", dh)
check("автоподарок выдан сразу", r.status_code == 200 and r.json()["status"] == "done", r.text)
check("комиссия водителя 0, у другого — обычная", commission(d) == 0 and commission(e) == base > 0, (base, commission(d), commission(e)))
post(f"/gifts/{day}/redeem", dh)
until = datetime.fromisoformat(get("/go/balance", dh)["commission_free_until"])
h = (until - datetime.now(timezone.utc)).total_seconds() / 3600
check("второй день продлил первый (48 ч)", 47.9 < h <= 48, h)
check("автоподарок клиенту не сохранить", gift(title="TEST auto", delivery="auto", auto_action="priority", auto_value=1,
                                              audience="client").status_code == 400)

head("5. Ustuvorlik")
pr = sql("SELECT id FROM gifts WHERE auto_action='priority' ORDER BY id LIMIT 1")[0][0]
post(f"/gifts/{pr}/redeem", dh)
db = SessionLocal()
late = []
go_service.HEAD_START_SEC = 2
first = go_service.head_start(db, "quick:990001", [d, e], lambda s_, rest: late.append(rest))
check("сначала — только водителю с подарком", first == {d}, first)
check("остальным заказ пока скрыт", "quick:990001" in go_service.hidden_refs(db, e)
      and "quick:990001" not in go_service.hidden_refs(db, d))
time.sleep(2.6)
db.rollback()
check("через фору — остальным", late == [{e}] and "quick:990001" not in go_service.hidden_refs(db, e), late)
check("без приоритетных — всем сразу", go_service.head_start(db, "quick:990002", [e, a], lambda *_: None) == {e, a})
db.close()

head("6. Reyting")
reg = get("/go/balance", dh)["regions"][0]
check("район сохраняется", post("/go/region", dh, region=reg).status_code == 200 and get("/go/balance", dh)["region"] == reg)
check("чужой район — 400", post("/go/region", dh, region="Mars").status_code == 400)
lb = get("/go/leaderboard", dh)
earned = get("/go/balance", dh)["month_earned"]
check("балл = заработанные Go + 2 за заказ, траты и ручные не в счёт", earned == 108 and lb["me"]["score"] == 110,
      (earned, lb["me"]))
check("район в таблице районов", any(x["name"] == reg for x in lb["regions"]), lb["regions"])
check("клиенту рейтинг закрыт", get("/go/leaderboard", ah).get("status") == 403)
check("текущий месяц не закрыть", admin("/close", month=str(today)).status_code == 400)
last = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
sql("DELETE FROM go_month_results WHERE month=:m", m=last)
sql("DELETE FROM go_months WHERE month=:m", m=last)
started = sql("SELECT value #>> '{}' FROM app_settings WHERE key='go_started_at'")[0][0]
sql("UPDATE app_settings SET value=to_json(CAST(:v AS text)) WHERE key='go_started_at'", v=f"{last}T00:00:00+05:00")
at = datetime(last.year, last.month, 15, tzinfo=TZ)
for _ in range(60):
    done_order(d, a, at)
lb = get("/go/leaderboard", dh, month="last")
check("прошлый месяц: первый, 120 баллов", lb["top"] and lb["top"][0]["me"] and lb["top"][0]["score"] == 120, lb["top"][:1])
done_order(d, a, at)
check("итог месяца больше не меняется", get("/go/leaderboard", dh, month="last")["top"][0]["score"] == 120)

head("7. Admin huquqlari")
adm = sql("SELECT id FROM users WHERE role='admin' ORDER BY id LIMIT 1")[0][0]
old_role = sql("SELECT admin_role FROM users WHERE id=:u", u=adm)[0][0]
sql("UPDATE users SET admin_role='operator' WHERE id=:u", u=adm)
check("оператор начислить не может", admin("/adjust", admin_id=adm, user_id=a, amount=10, reason="x").status_code == 403)
sql("UPDATE users SET admin_role='super_admin' WHERE id=:u", u=adm)
b1 = bal(ah)
check("super admin: без причины — 400", admin("/adjust", admin_id=adm, user_id=a, amount=10, reason=" ").status_code == 400)
admin("/adjust", admin_id=adm, user_id=a, amount=10, reason="Kompensatsiya")
admin("/adjust", admin_id=adm, user_id=a, amount=-4, reason="Xato")
check("начислено и списано", bal(ah) == b1 + 6, (b1, bal(ah)))
check("списать больше, чем есть, — 400", admin("/adjust", admin_id=adm, user_id=a, amount=-99999, reason="x").status_code == 400)
rid = sql("SELECT id FROM go_month_results WHERE month=:m AND kind='driver' AND place=1", m=last)[0][0]
b1 = bal(dh)
rs = [admin(f"/results/{rid}/prize", admin_id=adm, prize="Kepka", go=50).status_code for _ in range(2)]
check("приз победителю — один раз", rs == [200, 409] and bal(dh) == b1 + 50, (rs, b1, bal(dh)))
sql("UPDATE users SET admin_role=:r WHERE id=:u", r=old_role, u=adm)
hist = get("/go/history", ah)
check("история с именами и подарками", any(x["who"] for x in hist) and any(x["reason"] == "redeem" and x["title"] for x in hist))
check("go_enabled: некорректное — 400", admin("/settings", values={"go_enabled": "5"}).status_code == 400)
admin("/settings", values={"go_enabled": "0"})
check("выключено: обмен закрыт", post(f"/gifts/{day}/redeem", dh).status_code == 403 and get("/go/balance", dh)["enabled"] is False)
admin("/settings", values={"go_enabled": "1"})
for n, u in (("клиент", a), ("водитель", d), ("приглашённый", e)):
    check(f"баланс = сумма движений: {n}", ledger_ok(u))

head("8. Telegram va hisobni o'chirish")
db = SessionLocal()
sql("UPDATE go_balances SET tg_link_token=:t WHERE user_id=:u", t="tok" + str(a), u=a)
tg = int(time.time())
check("привязка Telegram", go_service.telegram_bind(db, "tok" + str(a), tg).startswith("✅"))
check("ссылка одноразовая", "eskirgan" in go_service.telegram_bind(db, "tok" + str(a), tg))
sql("UPDATE go_balances SET tg_link_token=:t WHERE user_id=:u", t="tok" + str(d), u=d)
check("один Telegram — один аккаунт", "boshqa" in go_service.telegram_bind(db, "tok" + str(d), tg))
db.close()
f, fh = register("client", "Go Ketadi", device=dev + "x")
give(f, 100)
post(f"/gifts/{gid}/redeem", fh)
r = requests.delete(f"{API}/users/me", headers=fh)
check("аккаунт с Go удаляется", r.status_code == 200, r.text)
check("заявка закрыта, баланс 0", sql("SELECT status FROM gift_redemptions WHERE user_id=:u", u=f)[0][0] == "rejected"
      and sql("SELECT balance FROM go_balances WHERE user_id=:u", u=f)[0][0] == 0)
b1 = bal(bh)
register("client", "Go Qaytdi", bcode, "sms", dev + "x")
check("удалил и зарегистрировался снова — Go не даёт", bal(bh) == b1, (b1, bal(bh)))

# Хвосты: тестовые подарки и «прошлый месяц» не должны остаться в базе
sql("UPDATE gifts SET status='archived' WHERE title LIKE 'TEST%'")
sql("DELETE FROM go_month_results WHERE month=:m", m=last)
sql("DELETE FROM go_months WHERE month=:m", m=last)
sql("DELETE FROM freight_orders WHERE driver_id=:u AND finished_at=:at", u=d, at=at)
sql("UPDATE app_settings SET value=to_json(CAST(:v AS text)) WHERE key='go_started_at'", v=started)

print(f"\nOK: {ok_count}, FAIL: {fail_count}")
sys.exit(1 if fail_count else 0)
