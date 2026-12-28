"""
Аналитика рекламы (28.12.2026): сколько людей пришло на сайт, нажало
«Google Play», установило приложение и зарегистрировалось — по источникам.

Цепочка:
1. Реклама ведёт на movexgo.uz/?utm_source=…; сайт шлёт `visit`.
2. Ссылки в Google Play сайт дополняет `referrer` с теми же метками;
   нажатие — `click`.
3. Google Play отдаёт referrer приложению, оно при первом запуске шлёт
   `install` (со СВОЕЙ датой установки: обновившийся старый пользователь
   попадает в день, когда он на самом деле установил).
4. Дальше приложение шлёт `X-Install-Id` в каждом запросе, и установка
   привязывается к аккаунту (`link_user`).

Установка здесь — «установил и открыл». Кто скачал и не открыл, виден
только в Google Play Console. Адреса открытые, поэтому всё режется по
длине, а повтор не создаёт новую строку.
"""
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import parse_qs, urlparse

from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

TASHKENT = timezone(timedelta(hours=5))
VISITOR = re.compile(r"^[A-Za-z0-9_-]{8,40}$")
ALIASES = {"ig": "instagram", "fb": "facebook", "an": "audience_network", "msg": "messenger",
           "l.instagram.com": "instagram", "tg": "telegram", "t.me": "telegram"}
#: Сайты, с которых пришли без utm-меток
HOSTS = (("instagram.", "instagram"), ("facebook.", "facebook"), ("t.me", "telegram"), ("telegram.", "telegram"),
         ("google.", "google"), ("yandex.", "yandex"), ("ya.ru", "yandex"), ("youtube.", "youtube"),
         ("tiktok.", "tiktok"))
OLDEST = datetime(2026, 9, 1, tzinfo=timezone.utc)


def _clean(v, n: int) -> str:
    # NUL в текст PostgreSQL не кладётся — строка падала бы целиком
    return re.sub(r"[\x00-\x1f]", "", str(v or "")).strip()[:n]


def tags(query: Optional[str], referer: Optional[str] = None) -> dict:
    """utm-метки из строки запроса; без них — источник по сайту-источнику."""
    q = {k: v[0] for k, v in parse_qs((query or "")[:2000].lstrip("?")).items()}
    source = _clean(q.get("utm_source"), 40).lower()
    medium = _clean(q.get("utm_medium"), 40).lower()
    if not source and q.get("ref"):
        source, medium = "referral", "invite"
    host = "" if source else (urlparse(referer or "").hostname or "").lower()
    if "." in source and source != "movexgo.uz":
        host, source = source, ""  # сайт прислал в Play имя сайта-источника
    if host and "movexgo.uz" not in host:
        source = next((name for part, name in HOSTS if part in host), host[:40])
        medium = "organic" if source in ("google", "yandex") else "social" if source != host[:40] else "site"
    return {
        "source": ALIASES.get(source, source) or "direct",
        "medium": medium,
        "campaign": _clean(q.get("utm_campaign"), 100),
        "content": _clean(q.get("utm_content"), 100),
        "term": _clean(q.get("utm_term"), 100),
    }


def record(db: Session, kind: str, visitor_id: str, app: str, t: dict, at: Optional[datetime] = None,
           installer: Optional[str] = None, app_version: Optional[str] = None) -> bool:
    """True — новая строка; False — уже было или номер негодный."""
    if not VISITOR.match(visitor_id or ""):
        return False
    now = datetime.now(timezone.utc)
    at = at if at is not None and OLDEST <= at <= now else now
    res = db.execute(text(
        "INSERT INTO traffic_events (kind, visitor_id, day, app, source, medium, campaign, content, term,"
        " installer, app_version, created_at) VALUES (:kind, :v, :day, :app, :source, :medium, :campaign,"
        " :content, :term, :installer, :ver, :at) ON CONFLICT DO NOTHING"),
        {"kind": kind, "v": visitor_id, "day": at.astimezone(TASHKENT).date(),
         "app": app if app in ("client", "driver") else "", "installer": installer, "ver": app_version, "at": at, **t})
    db.commit()
    return res.rowcount > 0


def install(db: Session, install_id: str, app: str, app_version: Optional[str], referrer: Optional[str],
            installer: Optional[str], installed_ms: Optional[int]) -> bool:
    pkg = (installer or "").lower()
    kind = "play" if pkg == "com.android.vending" else "apk" if not pkg or "packageinstaller" in pkg else "other"
    t = tags(referrer)
    if kind == "apk":
        # Поставили файлом: Play и тут отвечает «google-play / organic»
        t = {**tags(""), "source": "apk"}
    elif not referrer:
        t["source"] = "unknown"
    at = None
    if installed_ms:
        try:
            at = datetime.fromtimestamp(installed_ms / 1000, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            at = None
    return record(db, "install", install_id, app, t, at, kind, app_version)


def link_user(db: Session, user_id: int, headers) -> None:
    """Привязать установку к аккаунту (без commit — его делает вызывающий)."""
    iid = (headers.get("x-install-id") or "").strip()
    if VISITOR.match(iid):
        db.execute(text("UPDATE traffic_events SET user_id = :u"
                        " WHERE kind = 'install' AND visitor_id = :v AND user_id IS NULL"), {"u": user_id, "v": iid})


def forget_user(db: Session, user_id: int) -> None:
    db.execute(text("UPDATE traffic_events SET user_id = NULL WHERE user_id = :u"), {"u": user_id})
