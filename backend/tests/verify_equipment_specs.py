"""
Анкета техники по типу (Шерзодбек 18.12.2026).

  1. у каждого типа справочника свои вопросы; у экскаватора — марка (JCB,
     XGMA), ход (zanjirli/balonli), размер, год, мощность;
  2. ответы сохраняются и отдаются владельцу;
  3. чужой вариант и число вне границ — 400, лишние ключи отбрасываются;
  4. правка без анкеты её не стирает.
"""
import os
import sys

import requests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.core.equipment_types import EQUIPMENT_TYPES  # noqa: E402
from _auth import token  # noqa: E402

API = os.environ.get("API", "http://127.0.0.1:8000")
ok = bad = 0


def check(label, cond, detail=""):
    global ok, bad
    if cond:
        ok += 1
        print(f"  [OK]   {label}")
    else:
        bad += 1
        print(f"  [FAIL] {label}  {detail}")


def fields(code):
    return requests.get(f"{API}/equipment/spec-fields", params={"type": code}).json()


exc = {f["key"]: f for f in fields("excavator")}
check("экскаватор: марка, ход, размер, год, мощность", {"brand", "undercarriage", "size", "year", "power_hp"} <= set(exc), str(list(exc)))
check("в марках JCB и XGMA", {"JCB", "XGMA"} <= {o["uz"] for o in exc["brand"]["options"]})
check("ход: Zanjirli / Balonli", {o["uz"] for o in exc["undercarriage"]["options"]} == {"Zanjirli", "Balonli"})
sets = {}
for t in EQUIPMENT_TYPES:
    fs = fields(t["code"])
    sets[t["code"]] = tuple(f["key"] for f in fs)
    good = fs and all(f["uz"] and f["ru"] and f["kind"] in ("choice", "number", "text") for f in fs)
    check(f"{t['code']}: вопросы на двух языках", bool(good), str(fs)[:120])
check("наборы вопросов разные", len(set(sets.values())) >= 10, str(len(set(sets.values()))))

h = token("998901110001", API)
base = {"type": "excavator", "model": "JS220", "price_per_day": "1600000", "price_per_hour": "200000",
        "year": 2019, "power_hp": 170}
r = requests.post(f"{API}/equipment/", headers=h, json={
    **base, "specs": {"brand": "jcb", "undercarriage": "tracked", "size": "large", "bucket_m3": "1,2", "hack": "x"}})
check("создана с анкетой", r.status_code == 200, r.text[:200])
eid = r.json().get("id")
try:
    check("ответы сохранены, лишнее отброшено",
          r.json().get("specs") == {"brand": "jcb", "undercarriage": "tracked", "size": "large", "bucket_m3": 1.2},
          str(r.json().get("specs")))
    for label, specs in (("чужой вариант", {"undercarriage": "wings"}), ("число вне границ", {"bucket_m3": 500}),
                         ("не число", {"bucket_m3": "abc"})):
        x = requests.post(f"{API}/equipment/", headers=h, json={**base, "specs": specs})
        check(f"{label} — 400", x.status_code == 400, f"{x.status_code} {x.text[:100]}")
    r = requests.put(f"{API}/equipment/{eid}", headers=h, json={"model": "JS200"})
    check("правка модели анкету не стирает", (r.json().get("specs") or {}).get("brand") == "jcb", r.text[:200])
    r = requests.post(f"{API}/equipment/", headers=h, json=base)
    check("старое приложение без анкеты работает", r.status_code == 200, r.text[:150])
    requests.delete(f"{API}/equipment/{r.json()['id']}", headers=h)
finally:
    if eid:
        requests.delete(f"{API}/equipment/{eid}", headers=h)

print(f"\nИтого: {ok} OK, {bad} FAIL")
sys.exit(1 if bad else 0)
