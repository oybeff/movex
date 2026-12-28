"""
Напоминания водителю о документах (28.12.2026), app/services/doc_reminder_service.py.

- раньше суток — тишина; через сутки — одно; через три дня — второе; третьего нет;
- ночью не шлём, уйдёт утром;
- не шлём: клиенту, заблокированному, без MoveX GO Driver, тому, кто всё
  загрузил, и старому водителю с одобренными четырьмя документами;
- отклонённые фото считаются недостающими; текст — на языке водителя;
- два воркера одновременно — напоминание одно.

Время подставляется, поэтому работающий рядом сервер тесту не мешает.
"""
import os
import sys
import threading
import time
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text  # noqa: E402

import app.main  # noqa: E402,F401  (регистрирует все модели)
from app.db.session import SessionLocal  # noqa: E402
from app.services import doc_reminder_service as svc, push_service  # noqa: E402
from app.services.driver_service import LEGACY_REQUIRED, REQUIRED  # noqa: E402

ok_count = fail_count = 0
ids = []
pushed = []
push_service.send_to_user = lambda db, uid, title, body, data=None, **k: pushed.append((uid, data)) or 1

# Регистрация — сегодня в 12:00 Ташкента
REG = datetime.now(timezone.utc).replace(hour=7, minute=0, second=0, microsecond=0)


def check(label, condition, detail=""):
    global ok_count, fail_count
    if condition:
        ok_count += 1
        print(f"  [OK]   {label}")
    else:
        fail_count += 1
        print(f"  [FAIL] {label}  {detail}")


def sql(q, **p):
    with SessionLocal() as db:
        r = db.execute(text(q), p)
        rows = r.fetchall() if r.returns_rows else None
        db.commit()
        return rows


def user(role="owner", lang="uz", flavor="driver", docs=(), blocked=False):
    n = f"{time.time_ns()}"
    uid = sql("INSERT INTO users (full_name, phone, role, language, is_blocked, created_at, password_hash, search_radius_km, is_frozen) "
              "VALUES ('Sinov Eslatma', :p, :r, :l, :b, :c, 'x', 50, false) RETURNING id",
              p="t" + n[-11:], r=role, l=lang, b=blocked, c=REG)[0][0]
    ids.append(uid)
    if flavor:
        sql("INSERT INTO device_tokens (user_id, token, platform, app_flavor) VALUES (:u, :t, 'android', :f)",
            u=uid, t="test-" + n, f=flavor)
    for kind, status in docs:
        sql("INSERT INTO driver_documents (user_id, kind, file_name, status) VALUES (:u, :k, 'none.png', :s)",
            u=uid, k=kind, s=status)
    time.sleep(0.001)
    return uid


def run(after):
    with SessionLocal() as db:
        return svc.run_due(db, now=REG + after, only=ids)


def notes(uid):
    return sql("SELECT title, body, type FROM notifications WHERE user_id = :u ORDER BY id", u=uid)


def main():
    empty = user()
    ru = user(lang="ru", docs=[(k, "pending") for k in REQUIRED[:3]] + [(REQUIRED[3], "rejected")])
    silent = {
        "клиент": user(role="client"),
        "заблокированный": user(blocked=True),
        "без MoveX GO Driver": user(flavor=None),
        "только клиентское приложение": user(flavor="client"),
        "всё загрузил": user(docs=[(k, "pending") for k in REQUIRED]),
        "всё загрузил, одно отклонено": user(docs=[(k, "pending") for k in REQUIRED[1:]] + [(REQUIRED[0], "rejected")]),
        "старые четыре одобрены": user(docs=[(k, "approved") for k in LEGACY_REQUIRED]),
    }

    check("раньше суток — тишина", run(timedelta(hours=23)) == 0)
    check("ночью не шлём", run(timedelta(hours=35)) == 0)          # 23:00
    check("под утро тоже", run(timedelta(hours=43, minutes=59)) == 0)  # 07:59
    check("в 08:00 — первое, ровно двоим", run(timedelta(hours=44)) == 2)
    check("сразу повторно — ничего", run(timedelta(hours=44, minutes=1)) == 0)
    check("push ушёл тем же двоим, тип system",
          sorted(u for u, _ in pushed) == sorted([empty, ru]) and all(d["type"] == "system" for _, d in pushed), pushed)

    n = notes(empty)
    check("узбекский текст без документов", len(n) == 1 and n[0][0] == "Hujjatlaringizni yuklang" and "ID-karta" in n[0][1], n)
    n = notes(ru)
    check("русский текст: осталось 7 из 10 (отклонённое — недостающее)", len(n) == 1 and "7 из 10" in n[0][1], n)

    check("три дня после регистрации, но двух суток с первого нет — ждём", run(timedelta(days=3)) == 0)
    sql("INSERT INTO driver_documents (user_id, kind, file_name, status) "
        "SELECT :u, k, 'none.png', 'pending' FROM unnest(CAST(:ks AS text[])) k", u=ru, ks=list(REQUIRED[4:]))
    check("второе — только тому, кто так и не загрузил", run(timedelta(days=4)) == 1 and len(notes(empty)) == 2)
    check("загрузившему второе не пришло", len(notes(ru)) == 1)
    check("третьего не бывает", run(timedelta(days=30)) == 0)
    for name, uid in silent.items():
        check(f"не шлём: {name}", notes(uid) == [], notes(uid))

    race = [user() for _ in range(5)]
    barrier, sent = threading.Barrier(2), []

    def worker():
        with SessionLocal() as db:
            barrier.wait()
            sent.append(svc.run_due(db, now=REG + timedelta(days=1), only=race))

    threads = [threading.Thread(target=worker) for _ in range(2)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    check("два воркера — каждому ровно одно", sum(sent) == 5 and all(len(notes(u)) == 1 for u in race), sent)


if __name__ == "__main__":
    try:
        main()
    finally:
        sql("DELETE FROM users WHERE id = ANY(:i)", i=ids)
    print(f"\nITOG: {ok_count} o'tdi, {fail_count} yiqildi")
    sys.exit(1 if fail_count else 0)
