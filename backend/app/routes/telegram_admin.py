"""Вебхук админ-бота — см. app/services/telegram_admin_bot.py."""
import hmac

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.services import telegram_admin_bot

router = APIRouter()


@router.post("/admin-webhook", include_in_schema=False)
async def admin_webhook(
    request: Request,
    db: Session = Depends(get_db),
    x_telegram_bot_api_secret_token: str = Header(default=""),
):
    # Бот не настроен — адреса нет, как у внутренних /internal без секрета
    if not telegram_admin_bot.enabled():
        raise HTTPException(404, "Not Found")
    if not hmac.compare_digest(x_telegram_bot_api_secret_token, telegram_admin_bot.webhook_secret()):
        raise HTTPException(403, "Forbidden")
    update = await request.json()
    # Telegram повторяет обновление, если ответ не 200 — ошибку глотаем,
    # иначе одна сломанная кнопка забила бы очередь.
    try:
        telegram_admin_bot.handle_update(db, update)
    except Exception:
        import logging
        logging.getLogger(__name__).exception("telegram admin webhook")
    return {"ok": True}
