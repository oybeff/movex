"""
Разовый перенос: рекламные визиты сайта из журнала nginx в traffic_events.
Сайт считает визиты с 28.12.2026, а реклама пошла 27.12 — без этого первые
сутки в админке были бы пустыми. Берутся только заходы с utm_source.
IP в базу не попадает: из него с одноразовой солью делается номер браузера.

    zcat -f /var/log/nginx/access.log* | venv/bin/python scripts/backfill_ad_visits.py            # показать
    zcat -f /var/log/nginx/access.log* | venv/bin/python scripts/backfill_ad_visits.py --apply
"""
import hashlib
import os
import re
import secrets
import sys
from collections import Counter
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app.main  # noqa: E402,F401
from sqlalchemy import text  # noqa: E402

from app.db.session import SessionLocal  # noqa: E402
from app.services import traffic_service as svc  # noqa: E402

RX = re.compile(r'^(\S+) \S+ \S+ \[([^\]]+)\] "GET /\?(\S*utm_source=\S*) [^"]*" 200 \S+ "[^"]*" "([^"]*)"')
BOT = re.compile(r"bot|crawl|spider|facebookexternalhit|preview", re.I)


def main():
    apply = "--apply" in sys.argv
    salt = secrets.token_bytes(16)
    with SessionLocal() as db:
        if db.execute(text("SELECT 1 FROM traffic_events WHERE visitor_id LIKE 'log%' LIMIT 1")).first():
            sys.exit("Уже перенесено")
        # Дальше визиты считает сам сайт — второй раз те же люди не нужны
        first = db.execute(text("SELECT min(created_at) FROM traffic_events WHERE kind = 'visit'")).scalar()
        seen = Counter()
        done = set()
        for line in sys.stdin:
            m = RX.match(line)
            if not m or BOT.search(m[4]):
                continue
            at = datetime.strptime(m[2], "%d/%b/%Y:%H:%M:%S %z")
            if first and at >= first:
                continue
            vid = "log" + hashlib.sha256(salt + m[1].encode() + m[4].encode()).hexdigest()[:24]
            t = svc.tags(m[3])
            key = (vid, at.astimezone(svc.TASHKENT).date(), t["campaign"])
            if key in done:
                continue
            done.add(key)
            seen[(str(key[1]), t["source"], t["campaign"])] += 1
            if apply:
                svc.record(db, "visit", vid, "", t, at)
        for k, n in sorted(seen.items()):
            print(n, *k)
        print("записано" if apply else "пробный прогон, --apply чтобы записать", sum(seen.values()))


if __name__ == "__main__":
    main()
