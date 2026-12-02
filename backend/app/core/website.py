"""Public website landing page served at movexgo.uz/."""
import os
from functools import lru_cache

WEBSITE_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "website")


@lru_cache(maxsize=1)
def landing_page() -> str:
    path = os.path.join(WEBSITE_DIR, "index.html")
    with open(path, encoding="utf-8") as f:
        return f.read()
