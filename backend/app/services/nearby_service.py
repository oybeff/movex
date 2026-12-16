"""
Техника вокруг клиента на карте (ТЗ Шерзодбека 11–12.12.2026, «как на
скрине»: синие машины вокруг точки, едут).

Живые точки — `driver_locations` (heartbeat водителя раз в 10 с). Пока
живых рядом меньше порога `map_fleet_min_live` (админка, по умолчанию 5),
сервер отвечает `live=false`, и приложение рисует демо-машины само —
решение владельца 13.12.2026: «пока демо, когда живых будет нормально —
автоматом живые». `map_fleet_demo=false` выключает демо совсем.
С 16.12.2026 демо по умолчанию ВЫКЛЮЧЕНО (Шерзодбек 15.12: «qotyapti…
bular kerakmas») — включается галочкой в commission.php.

Наружу не уходит ничего, по чему можно узнать водителя: id — хэш с
суточной солью, координаты округлены до ~10 м, занятые не показываются.
"""
import hashlib
from datetime import date

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models.app_settings import AppSettings

MIN_LIVE_KEY = "map_fleet_min_live"
DEMO_KEY = "map_fleet_demo"
DEFAULT_MIN_LIVE = 5
RADIUS_KM = 8
#: Точка старше — водитель, скорее всего, уже не там (как «GPS нет» в live_map.php).
MAX_GPS_AGE_S = 240
#: Без heartbeat дольше — офлайн.
MAX_SEEN_AGE_S = 120
MAX_ITEMS = 25


def _setting(db: Session, key: str, default):
    row = db.query(AppSettings).filter(AppSettings.key == key).first()
    if row is None or row.value in (None, ""):
        return default
    return row.value


def settings(db: Session) -> tuple[int, bool]:
    try:
        min_live = int(_setting(db, MIN_LIVE_KEY, DEFAULT_MIN_LIVE))
    except (TypeError, ValueError):
        min_live = DEFAULT_MIN_LIVE
    demo = _setting(db, DEMO_KEY, False)
    if isinstance(demo, str):
        demo = demo.strip().lower() not in ("0", "false", "no", "off", "")
    return max(min_live, 1), bool(demo)


def _public_id(user_id: int) -> str:
    salt = date.today().isoformat()
    return hashlib.sha1(f"fleet:{user_id}:{salt}".encode()).hexdigest()[:10]


_SQL = text(
    """
    WITH busy AS (
        SELECT e.owner_id AS uid FROM orders o JOIN equipment e ON e.id = o.equipment_id
         WHERE o.status = 'confirmed' AND o.finished_at IS NULL
        UNION SELECT f.driver_id FROM freight_orders f
         WHERE f.status IN ('accepted','loaded','arrived') AND f.driver_id IS NOT NULL
        UNION SELECT m.driver_id FROM material_orders m
         WHERE m.delivery_status IN ('accepted','picked_up','arrived') AND m.driver_id IS NOT NULL
    )
    SELECT dl.user_id, dl.latitude::float AS lat, dl.longitude::float AS lon,
           dl.heading::float AS heading,
           (SELECT eq.type FROM equipment eq
             WHERE eq.owner_id = dl.user_id AND eq.deleted_at IS NULL
               AND (CAST(:type AS text) IS NULL OR eq.type = CAST(:type AS text))
             ORDER BY eq.id LIMIT 1) AS eq_type,
           EXISTS (SELECT 1 FROM delivery_driver_profiles dp WHERE dp.user_id = dl.user_id) AS is_freight
      FROM driver_locations dl
      JOIN users u ON u.id = dl.user_id
     WHERE dl.online
       AND dl.latitude IS NOT NULL AND dl.longitude IS NOT NULL
       AND dl.location_at > NOW() - make_interval(secs => :gps_age)
       AND dl.updated_at > NOW() - make_interval(secs => :seen_age)
       AND COALESCE(u.is_blocked, false) = false
       AND dl.user_id NOT IN (SELECT uid FROM busy WHERE uid IS NOT NULL)
       AND dl.latitude::float BETWEEN :s AND :n
       AND dl.longitude::float BETWEEN :w AND :e
    """
)


def nearby(db: Session, lat: float, lon: float, equipment_type: str | None) -> dict:
    min_live, demo = settings(db)
    d_lat = RADIUS_KM / 111.0
    d_lon = RADIUS_KM / 85.0  # ~cos(41°) для Узбекистана
    rows = db.execute(
        _SQL,
        {
            "type": equipment_type,
            "gps_age": MAX_GPS_AGE_S,
            "seen_age": MAX_SEEN_AGE_S,
            "s": lat - d_lat, "n": lat + d_lat,
            "w": lon - d_lon, "e": lon + d_lon,
        },
    ).mappings().all()

    items = []
    for r in rows:
        kind = r["eq_type"]
        if kind is None:
            # Нужен конкретный тип, а у водителя такого нет; без фильтра
            # водитель с одним грузовиком — «yuk mashinasi».
            if equipment_type is not None or not r["is_freight"]:
                continue
            kind = "freight_truck"
        items.append({
            "id": _public_id(r["user_id"]),
            "lat": round(r["lat"], 4),
            "lon": round(r["lon"], 4),
            "heading": r["heading"],
            "type": kind,
        })
    items.sort(key=lambda i: (i["lat"] - lat) ** 2 + (i["lon"] - lon) ** 2)
    items = items[:MAX_ITEMS]

    live = len(items) >= min_live
    return {
        "live": live,
        "demo": demo and not live,
        "min_live": min_live,
        "items": items if live else [],
    }
