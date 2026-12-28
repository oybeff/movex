"""
Аналитика рекламы (28.12.2026): визит → нажатие Google Play → установка →
регистрация. app/services/traffic_service.py, /stat/*.
"""
import os
import sys
import time

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _auth import otp_code  # noqa: E402

from sqlalchemy import text  # noqa: E402

from app.db.session import SessionLocal  # noqa: E402
from app.services.promo_service import play_url  # noqa: E402
from app.services.traffic_service import tags  # noqa: E402

API = os.environ.get("API", "http://127.0.0.1:8000")
ok_count = fail_count = 0
RUN = format(time.time_ns(), "x")
IP = {"X-Real-IP": f"test-{RUN}"}
phones, uids = [], []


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


def rows(vid):
    return sql("SELECT kind, app, source, medium, campaign, installer, user_id, day::text d, app_version "
               "FROM traffic_events WHERE visitor_id = :v ORDER BY id", v=vid)


def post(path, body, **h):
    return requests.post(f"{API}/stat/{path}", json=body, headers={**IP, **h})


def main():
    ad = "utm_source=ig&utm_medium=paid&utm_campaign=1202515&utm_content=77&fbclid=zzz"
    check("ig → instagram, кампания сохранена", tags(ad)["source"] == "instagram" and tags(ad)["campaign"] == "1202515")
    check("без меток — по сайту-источнику", tags("", "https://l.instagram.com/x")["source"] == "instagram")
    check("имя сайта в referrer тоже распознаётся", tags("utm_source=www.google.com&utm_medium=site")["source"] == "google")
    check("прямой заход", tags("", "https://movexgo.uz/")["source"] == "direct")
    check("приглашение друга", tags("ref=ABC2345")["source"] == "referral")
    url = play_url("client", "ABC2345")
    check("ссылка-приглашение по-прежнему несёт код", "referrer=ref%3DABC2345%26utm_source%3Dreferral" in url, url)

    w = "w" + RUN
    r = post("visit", {"v": w, "q": ad})
    post("visit", {"v": w, "q": ad})
    post("click", {"v": w, "q": ad, "app": "driver"})
    got = rows(w)
    check("визит и нажатие, повтор визита не считается", r.status_code == 204 and [(x.kind, x.app) for x in got] ==
          [("visit", ""), ("click", "driver")], got)
    check("негодный номер браузера не записан", post("visit", {"v": "a'; --", "q": ""}).status_code == 204
          and rows("a'; --") == [])
    check("слишком длинное тело — 422", post("visit", {"v": w, "q": "x" * 3000}).status_code == 422)
    check("NUL в метке не роняет", post("visit", {"v": w + "n", "q": "utm_source=a%00b"}).status_code == 204
          and rows(w + "n")[0].source == "ab", rows(w + "n"))

    app = {"X-App-Version": "1.0.31", "X-App-Platform": "android", "X-App-Flavor": "driver"}
    iid = "i" + RUN
    three_days = int((time.time() - 3 * 86400) * 1000)
    body = {"install_id": iid, "referrer": ad, "installer": "com.android.vending", "installed_at": three_days}
    post("install", body, **app)
    post("install", {**body, "referrer": "utm_source=other"}, **app)
    got = rows(iid)
    want = sql("SELECT (to_timestamp(:t) AT TIME ZONE 'Asia/Tashkent')::date::text", t=three_days / 1000)[0][0]
    check("установка одна, из рекламы, Google Play", len(got) == 1 and got[0].source == "instagram"
          and got[0].installer == "play" and got[0].app == "driver" and got[0].app_version == "1.0.31", got)
    check("день — когда установили, а не когда обновились", got[0].d == want, got)
    post("install", {"install_id": iid + "b", "installer": "com.google.android.packageinstaller",
                     "referrer": "utm_source=google-play&utm_medium=organic"}, **app)
    check("APK из Telegram виден как apk", rows(iid + "b")[0].installer == "apk" and rows(iid + "b")[0].source == "apk")
    post("install", {"install_id": iid + "c", "installed_at": 99999999999999999}, **app)
    check("нелепая дата не роняет", len(rows(iid + "c")) == 1)

    phone = f"9989{int(time.time() * 1000) % 100000000:08d}"
    phones.append(phone)
    requests.post(f"{API}/auth/verify-otp", json={"phone": phone, "otp_code": otp_code(phone)})
    u = requests.post(f"{API}/auth/register", json={"full_name": "Sinov Reklama", "phone": phone, "role": "owner"}).json()
    uids.append(u["user_id"])
    h = {"Authorization": f"Bearer {u['access_token']}", **app, "X-Install-Id": iid}
    requests.get(f"{API}/users/me", headers=h)
    check("после входа установка привязана к аккаунту", rows(iid)[0].user_id == u["user_id"], rows(iid))
    r = requests.delete(f"{API}/users/me", headers=h)
    check("удаление аккаунта стирает связь", r.status_code in (200, 204) and rows(iid)[0].user_id is None, r.text)

    codes = {post("visit", {"v": f"f{RUN}{i:03d}", "q": ""}, **{"X-Real-IP": "flood-" + RUN}).status_code for i in range(130)}
    n = sql("SELECT count(*) FROM traffic_events WHERE visitor_id LIKE :v", v=f"f{RUN}%")[0][0]
    check("накрутка с одного адреса режется на 120", codes == {204} and n == 120, (codes, n))
    page = requests.get(f"{API}/", headers={"Accept": "text/html"}).text
    check("сайт шлёт события", "/stat/visit" in page and "/stat/click" in page)


if __name__ == "__main__":
    try:
        main()
    finally:
        sql("DELETE FROM traffic_events WHERE visitor_id LIKE :v", v=f"%{RUN}%")
        sql("DELETE FROM users WHERE id = ANY(:i)", i=uids)
        sql("DELETE FROM otp_verifications WHERE phone = ANY(:p)", p=phones)
    print(f"\nITOG: {ok_count} o'tdi, {fail_count} yiqildi")
    sys.exit(1 if fail_count else 0)
