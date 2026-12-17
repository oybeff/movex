"""
Админ-бот в Telegram (telegram_admin_bot) и живая точка водителя в
карточке исполнителя (order_flow_service.executor) — 16.12.2026.

Telegram не вызывается: _api подменён и пишет запросы в список.
- вебхук без TELEGRAM_ADMINS — 404; с неверным секретом — 403;
- чужой Telegram ID: бот просит 6-значный код блогера (17.12.2026) и НИЧЕГО не
  меняет, кнопка «tasdiqlash» от чужого — «Ruxsat yo'q»;
- статистика собирается без ошибок;
- «Hammasini tasdiqlash» одобряет все ждущие документы и пишет
  admin_actions от имени админа из TELEGRAM_ADMINS;
- «Rad etish» одного документа — причина из списка, остальные не тронуты;
- неизвестная причина — ничего не меняется;
- executor: свежая точка в driver_locations → live=true и её координаты,
  старая (> 4 мин) → live=false и статичная точка техники.
Всё созданное удаляется в конце.
"""
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services import telegram_admin_bot as bot  # noqa: E402

ok_count = fail_count = 0


def check(name, cond, extra=""):
    global ok_count, fail_count
    if cond:
        ok_count += 1
        print(f"  OK   {name}")
    else:
        fail_count += 1
        print(f"  FAIL {name} {extra}")


calls = []
bot._api = lambda method, data=None, files=None: calls.append((method, data)) or {"ok": True}

db = SessionLocal()
tag = uuid.uuid4().hex[:6]
admin_id = db.execute(text("SELECT id FROM users WHERE role='admin' ORDER BY id LIMIT 1")).scalar()
phone = "99890" + str(int(uuid.uuid4().int % 10_000_000)).zfill(7)
from app.models.user import User  # noqa: E402
_u = User(phone=phone, full_name=f"Bot Test {tag}", role="owner", password_hash="x")
db.add(_u)
db.flush()
uid = _u.id
db.commit()
kinds = ["id_front", "id_back", "license_front", "license_back", "tech_front", "tech_back",
         "car_front", "car_back", "car_left", "car_right"]
for k in kinds:
    db.execute(text("INSERT INTO driver_documents (user_id, kind, file_name, status) "
                    "VALUES (:u, :k, :f, 'pending')"), {"u": uid, "k": k, "f": f"missing-{tag}-{k}.jpg"})
db.commit()

TG_ADMIN, TG_STRANGER = 777000111, 555000222
old_admins, old_token, old_secret = settings.TELEGRAM_ADMINS, settings.TELEGRAM_BOT_TOKEN, settings.ADMIN_INTERNAL_SECRET
eq_id = order_id = None
try:
    print("\n[1] Vebhuk")
    from app.main import app
    client = TestClient(app)
    settings.TELEGRAM_ADMINS = ""
    r = client.post("/telegram/admin-webhook", json={})
    check("TELEGRAM_ADMINS bo'sh — 404", r.status_code == 404, r.status_code)
    settings.TELEGRAM_ADMINS = f"{TG_ADMIN}:{admin_id}"
    settings.TELEGRAM_BOT_TOKEN = settings.TELEGRAM_BOT_TOKEN or "test-token"
    settings.ADMIN_INTERNAL_SECRET = settings.ADMIN_INTERNAL_SECRET or "test-secret"
    r = client.post("/telegram/admin-webhook", json={}, headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"})
    check("noto'g'ri secret — 403", r.status_code == 403, r.status_code)
    r = client.post("/telegram/admin-webhook", json={"update_id": 1},
                    headers={"X-Telegram-Bot-Api-Secret-Token": bot.webhook_secret()})
    check("to'g'ri secret — 200", r.status_code == 200, r.status_code)

    print("\n[2] Begona odam")
    calls.clear()
    bot.handle_update(db, {"message": {"chat": {"id": TG_STRANGER, "type": "private"},
                                       "from": {"id": TG_STRANGER}, "text": "/stat"}})
    check("begonaga bloger kodi so'raladi (17.12.2026)", calls and "6 xonali kod" in calls[-1][1]["text"])
    calls.clear()
    bot.handle_update(db, {"callback_query": {"id": "x", "from": {"id": TG_STRANGER},
                                              "message": {"chat": {"id": TG_STRANGER}, "message_id": 1},
                                              "data": f"ok:{uid}"}})
    pending = db.execute(text("SELECT COUNT(*) FROM driver_documents WHERE user_id=:u AND status='pending'"),
                         {"u": uid}).scalar()
    check("begona tasdiqlay olmaydi", pending == len(kinds), pending)
    check("begonaga 'Ruxsat yo'q'", calls and calls[-1][1].get("text") == "Ruxsat yo'q")

    print("\n[3] Statistika va navbat")
    calls.clear()
    bot.handle_update(db, {"message": {"chat": {"id": TG_ADMIN, "type": "private"},
                                       "from": {"id": TG_ADMIN}, "text": bot.BTN_STATS}})
    check("statistika yuborildi", calls and "Mijozlar" in calls[-1][1]["text"], calls[-1:])
    calls.clear()
    bot.handle_update(db, {"message": {"chat": {"id": TG_ADMIN, "type": "private"},
                                       "from": {"id": TG_ADMIN}, "text": bot.BTN_DOCS}})
    kb = (calls[-1][1].get("reply_markup") or {}).get("inline_keyboard") or []
    check("navbatda test haydovchi bor", any(b[0]["callback_data"] == f"dv:{uid}" for b in kb))

    print("\n[4] Rad etish")
    doc_id = db.execute(text("SELECT id FROM driver_documents WHERE user_id=:u AND kind='car_left'"),
                        {"u": uid}).scalar()
    cb = lambda data: bot.handle_update(db, {"callback_query": {  # noqa: E731
        "id": "c", "from": {"id": TG_ADMIN}, "message": {"chat": {"id": TG_ADMIN}, "message_id": 5}, "data": data}})
    cb(f"rx:d{doc_id}:nonsense")
    st = db.execute(text("SELECT status FROM driver_documents WHERE id=:d"), {"d": doc_id}).scalar()
    check("noma'lum sabab — o'zgarmaydi", st == "pending", st)
    cb(f"rx:d{doc_id}:blurry")
    db.expire_all()
    row = db.execute(text("SELECT status, reject_reason, reviewed_by FROM driver_documents WHERE id=:d"),
                     {"d": doc_id}).first()
    check("bitta hujjat rad etildi", row[0] == "rejected" and row[1] == bot.REJECT_REASONS["blurry"], row)
    check("reviewed_by = admin", row[2] == admin_id, row)
    others = db.execute(text("SELECT COUNT(*) FROM driver_documents WHERE user_id=:u AND status='pending'"),
                        {"u": uid}).scalar()
    check("qolganlari tegilmadi", others == len(kinds) - 1, others)

    print("\n[5] Hammasini tasdiqlash")
    cb(f"ok:{uid}")
    db.expire_all()
    left = db.execute(text("SELECT COUNT(*) FROM driver_documents WHERE user_id=:u AND status='pending'"),
                      {"u": uid}).scalar()
    check("pending qolmadi", left == 0, left)
    logged = db.execute(text("SELECT COUNT(*) FROM admin_actions WHERE action='doc_review_bot' "
                             "AND entity_id=:u AND admin_id=:a"), {"u": uid, "a": admin_id}).scalar()
    check("admin_actions yozildi (rad + tasdiq)", logged == 2, logged)

    print("\n[6] Executor: jonli nuqta")
    from app.models.order import Order
    from app.services import order_flow_service
    eq_id = db.execute(text(
        "INSERT INTO equipment (owner_id, model, type, price_per_day, latitude, longitude, status) "
        "VALUES (:u, 'Bot test', 'excavator', 100000, 41.30, 69.20, 'available') RETURNING id"), {"u": uid}).scalar()
    client_id = db.execute(text("SELECT id FROM users WHERE role='client' ORDER BY id LIMIT 1")).scalar()
    order_id = db.execute(text(
        "INSERT INTO orders (user_id, equipment_id, start_date, end_date, total_amount, commission, "
        "frozen_amount, status, delivery_latitude, delivery_longitude) VALUES (:c, :e, CURRENT_DATE, "
        "CURRENT_DATE, 100000, 0, 0, 'confirmed', '41.32', '69.25') RETURNING id"), {"c": client_id, "e": eq_id}).scalar()
    db.execute(text(
        "INSERT INTO driver_locations (user_id, online, latitude, longitude, heading, location_at, updated_at) "
        "VALUES (:u, true, 41.311, 69.231, 90, NOW(), NOW())"), {"u": uid})
    db.commit()
    order = db.query(Order).get(order_id)
    ex = order_flow_service.executor(db, order)
    check("yangi nuqta — live=true", ex["live"] is True, ex)
    check("koordinata jonli", abs(ex["equipment_latitude"] - 41.311) < 1e-6, ex["equipment_latitude"])
    db.execute(text("UPDATE driver_locations SET location_at = NOW() - INTERVAL '10 minutes' WHERE user_id=:u"),
               {"u": uid})
    db.commit()
    ex = order_flow_service.executor(db, order)
    check("eski nuqta — live=false", ex["live"] is False, ex)
    check("statik nuqta qaytdi", abs(ex["equipment_latitude"] - 41.30) < 1e-6, ex["equipment_latitude"])
finally:
    settings.TELEGRAM_ADMINS, settings.TELEGRAM_BOT_TOKEN, settings.ADMIN_INTERNAL_SECRET = old_admins, old_token, old_secret
    db.rollback()
    if order_id:
        db.execute(text("DELETE FROM orders WHERE id=:o"), {"o": order_id})
    if eq_id:
        db.execute(text("DELETE FROM equipment WHERE id=:e"), {"e": eq_id})
    db.execute(text("DELETE FROM admin_actions WHERE action='doc_review_bot' AND entity_id=:u"), {"u": uid})
    db.execute(text("DELETE FROM notifications WHERE user_id=:u"), {"u": uid})
    db.execute(text("DELETE FROM balance_transactions WHERE user_id=:u"), {"u": uid})
    db.execute(text("DELETE FROM balances WHERE user_id=:u"), {"u": uid})
    db.execute(text("DELETE FROM driver_locations WHERE user_id=:u"), {"u": uid})
    db.execute(text("DELETE FROM driver_documents WHERE user_id=:u"), {"u": uid})
    db.execute(text("DELETE FROM users WHERE id=:u"), {"u": uid})
    db.commit()
    db.close()

print(f"\nNatija: {ok_count} OK, {fail_count} FAIL")
sys.exit(1 if fail_count else 0)
