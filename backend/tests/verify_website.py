"""Verify movexgo.uz public landing page and JSON fallback."""
import os
import sys

import requests

API = os.environ.get("API", "http://127.0.0.1:8000")
ok = fail = 0


def check(label, cond, detail=""):
    global ok, fail
    if cond:
        ok += 1
        print(f"  [OK]   {label}")
    else:
        fail += 1
        print(f"  [FAIL] {label}  {detail}")


def main():
    r = requests.get(f"{API}/", headers={"Accept": "text/html"})
    check("GET / returns 200 HTML", r.ok and "text/html" in r.headers.get("content-type", ""), r.status_code)
    html = r.text
    for token in (
        "uz.movexgo.app",
        "uz.movexgo.driver",
        "Franshiza",
        "Taksoparklar",
        "+998 20 005 98 90",
        "@movex_support",
        "yakuboff25@gmail.com",
        "/privacy",
        "/terms",
        "/delete-account",
    ):
        check(f"HTML contains '{token}'", token in html)

    j = requests.get(f"{API}/", headers={"Accept": "application/json"})
    check("GET / with Accept: application/json returns JSON",
          j.ok and "application/json" in j.headers.get("content-type", "") and "Movex GO API" in j.text,
          j.text[:80])

    print(f"\nNATIJA: {ok} OK, {fail} FAIL")
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
