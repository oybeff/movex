"""
Включить админ-бота после выката: ставит вебхук на <base>/telegram/admin-webhook.

    python scripts/telegram_admin_webhook.py https://movexgo.uz

Нужны TELEGRAM_ADMIN_BOT_TOKEN (или TELEGRAM_BOT_TOKEN), TELEGRAM_ADMINS и ADMIN_INTERNAL_SECRET в .env.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services import telegram_admin_bot  # noqa: E402

if not telegram_admin_bot.enabled():
    sys.exit("TELEGRAM_ADMIN_BOT_TOKEN / TELEGRAM_ADMINS / ADMIN_INTERNAL_SECRET sozlanmagan")
print(telegram_admin_bot.set_webhook(sys.argv[1] if len(sys.argv) > 1 else "https://movexgo.uz"))
