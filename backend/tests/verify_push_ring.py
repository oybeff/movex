"""
Входящий заказ водителю «звонит» (Шерзодбек 05.12.2026).

Сторожит четыре вещи (4 — отбой звонка, 11.12.2026):

1. Push с ring уходит ТОЛЬКО на MoveX GO Driver под Android версии
   1.0.17+. Старая сборка и клиентское приложение получают обычный push:
   без блока notification они не показали бы ничего.
2. В «звонке» НЕТ блока notification — иначе Android рисует его сам, наш
   IncomingRingReceiver не запускается и мелодия не играет. Текст лежит в
   data, плюс короткий ttl: опоздавший push звонить не должен.
3. Регистрация токена через API записывает сборку и версию из заголовков,
   повторная — обновляет их (приложение обновилось).

Ishga tushirish (server ishlab turgan holda):
    venv/bin/python tests/verify_push_ring.py
"""
import os
import sys
import uuid

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _auth import token as auth_header  # noqa: E402

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)

from app.models.notification import DeviceToken  # noqa: E402
from app.services import push_service  # noqa: E402

API = os.environ.get("API", "http://127.0.0.1:8000")
OWNER_PHONE = "998901110001"  # тот же владелец, что в verify_notifications

passed = failed = 0


def check(name, ok, extra=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  OK   {name}")
    else:
        failed += 1
        print(f"  FAIL {name} {extra}")


def dev(platform="android", flavor="driver", version="1.0.17"):
    return DeviceToken(token="t", platform=platform, app_flavor=flavor, app_version=version)


print("can_ring")
check("driver android 1.0.17", push_service.can_ring(dev()))
check("driver android 1.1.0", push_service.can_ring(dev(version="1.1.0")))
check("driver android 1.0.16 — нет", not push_service.can_ring(dev(version="1.0.16")))
check("driver без версии — нет", not push_service.can_ring(dev(version=None)))
check("client 1.0.17 — нет", not push_service.can_ring(dev(flavor="client")))
check("driver ios — нет", not push_service.can_ring(dev(platform="ios")))
check("мусор в версии — нет", not push_service.can_ring(dev(version="abc")))

print("build_message")
ring = push_service.build_message("tok", "Yangi buyurtma", "Ekskavator", {"type": "quick_request", "order_id": None}, ring=True)["message"]
check("ring: нет notification", "notification" not in ring)
check("ring: data.ring=1", ring["data"].get("ring") == "1")
check("ring: текст в data", ring["data"].get("title") == "Yangi buyurtma" and ring["data"].get("body") == "Ekskavator")
check("ring: None не уходит в data", "order_id" not in ring["data"])
check("ring: high + ttl", ring["android"]["priority"] == "high" and ring["android"].get("ttl"))
plain = push_service.build_message("tok", "T", "B", {"type": "quick_request"}, ring=False)["message"]
check("обычный: есть notification", plain.get("notification", {}).get("title") == "T")
check("обычный: без ring", "ring" not in plain["data"])
check("типы звонка", push_service.RING_TYPES == {"quick_request", "delivery_job", "freight_job"})

print("отбой звонка (взял другой водитель)")
cancel = push_service.build_ring_cancel("tok", "quick:12")["message"]
check("отбой: без notification", "notification" not in cancel)
check("отбой: ring_cancel=1 и ref", cancel["data"].get("ring_cancel") == "1" and cancel["data"].get("ref") == "quick:12")
check("отбой: не звонит сам", "ring" not in cancel["data"])
check("ref заказа", push_service.ring_ref("delivery", 5) == "delivery:5")
ringing = push_service.build_message("tok", "T", "B", {"type": "quick_request", "ref": "quick:12"}, ring=True)["message"]
check("звонок несёт ref", ringing["data"].get("ref") == "quick:12")
import inspect  # noqa: E402
from app.services import delivery_service, freight_service, notification_service, request_service  # noqa: E402
check("ref уходит в push", '"ref"' in inspect.getsource(notification_service._push))
check("quick_accept шлёт отбой", "cancel_ring" in inspect.getsource(request_service.quick_accept))
check("доставка шлёт отбой", "cancel_ring" in inspect.getsource(delivery_service.accept))
check("груз шлёт отбой", "cancel_ring" in inspect.getsource(freight_service.accept))

print("регистрация токена через API")
try:
    h = {**auth_header(OWNER_PHONE), "X-App-Flavor": "driver", "X-App-Version": "1.0.17", "X-App-Platform": "android"}
    fcm = "test-ring-" + uuid.uuid4().hex
    r = requests.post(f"{API}/notifications/devices", json={"token": fcm, "platform": "android"}, headers=h, timeout=10)
    check("POST /notifications/devices", r.status_code == 200, r.text[:200])

    from app.db.session import SessionLocal  # noqa: E402
    db = SessionLocal()
    try:
        d = db.query(DeviceToken).filter(DeviceToken.token == fcm).first()
        check("записаны flavor и версия", d is not None and d.app_flavor == "driver" and d.app_version == "1.0.17",
              d and (d.app_flavor, d.app_version))
        h["X-App-Version"] = "1.0.18"
        requests.post(f"{API}/notifications/devices", json={"token": fcm, "platform": "android"}, headers=h, timeout=10)
        db.expire_all()
        d = db.query(DeviceToken).filter(DeviceToken.token == fcm).first()
        check("повторная регистрация обновила версию", d is not None and d.app_version == "1.0.18", d and d.app_version)
    finally:
        db.close()
    requests.delete(f"{API}/notifications/devices", json={"token": fcm}, headers=h, timeout=10)
except Exception as e:  # noqa: BLE001
    check("регистрация", False, repr(e))

print(f"\n{passed} OK, {failed} FAIL")
sys.exit(1 if failed else 0)
