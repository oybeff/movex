"""
PHP admin panel → P5 (Figma «Admin panel» 00, 08): SMS kod va push xabarlar.

Faqat X-Admin-Secret bilan. Kirish oqimi (parol, urinishlar, blok, kod
xeshi) PHP panelning o'zida — bu yerda faqat SMS ni Eskiz orqali yuborish:
Eskiz tokeni va tasdiqlangan shablon backendda.
"""
import asyncio
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.internal_auth import require_internal_admin
from app.db.session import get_db
from app.services import push_campaign_service as pcs

logger = logging.getLogger(__name__)
router = APIRouter(dependencies=[Depends(require_internal_admin)])


class _SmsCodeIn(BaseModel):
    phone: str = Field(pattern=r"^998\d{9}$")
    code: str = Field(pattern=r"^\d{4,6}$")
    # Admin hisobida email bo'lsa — kod emailga (bepul), bo'lmasa SMS (15.12.2026)
    email: Optional[str] = Field(default=None, max_length=100)


class _InviteMailIn(BaseModel):
    email: str = Field(max_length=100)
    url: str = Field(max_length=500)
    full_name: str = Field(max_length=120)
    role_label: str = Field(max_length=60)
    inviter: str = Field(default="", max_length=120)


@router.post("/internal/sms-code")
def sms_code(data: _SmsCodeIn, db: Session = Depends(get_db)):
    """
    Admin 2FA / parolni tiklash kodi. Matn — ilovaga kirish kodi bilan BIR
    XIL tasdiqlangan shablon (Eskiz boshqasini rad etadi).
    Sinov rejimida (OTP_TEST_MODE, production emas) SMS ketmaydi, kod
    javobda qaytadi — u faqat PHP serverga keladi, brauzerga emas.
    """
    if settings.OTP_TEST_MODE and (settings.APP_ENV or "development") != "production":
        return {"sent": False, "test_code": data.code, "channel": "email" if data.email else "sms"}
    from app.services import email_service

    if data.email and email_service.is_configured():
        subject, html_body, text_body = email_service.admin_code_email(data.code, 5)
        if email_service.send(data.email, subject, html_body, text_body):
            return {"sent": True, "channel": "email", "destination": email_service.mask_email(data.email)}
        logger.warning("Admin kod emaili ketmadi — SMS ga o'tamiz")
    from app.services.eskiz_service import EskizService

    try:
        res = asyncio.run(EskizService(db).send_otp(data.phone, data.code, "uz"))
        ok = bool(res) and res.get("success", True) is not False
        return {"sent": ok, "channel": "sms", "detail": None if ok else str(res)[:200]}
    except Exception as e:  # noqa: BLE001
        logger.warning("Admin SMS failed: %s", e)
        raise HTTPException(502, "SMS yuborilmadi")


@router.post("/internal/invite-email")
def invite_email(data: _InviteMailIn):
    """Admin taklifi xati (admins.php). Kalit yo'q — 503, panel havolani ko'rsatadi."""
    from app.services import email_service

    if not email_service.is_configured():
        raise HTTPException(503, "Email sozlanmagan (RESEND_API_KEY)")
    subject, html_body, text_body = email_service.admin_invite_email(
        data.url, data.full_name, data.role_label, data.inviter)
    if not email_service.send(data.email.strip(), subject, html_body, text_body):
        raise HTTPException(502, "Xat yuborilmadi")
    return {"sent": True}


class _PushIn(BaseModel):
    admin_id: int
    title_uz: str = Field(default="", max_length=200)
    body_uz: str = Field(default="", max_length=1000)
    title_ru: Optional[str] = Field(default=None, max_length=200)
    body_ru: Optional[str] = Field(default=None, max_length=1000)
    audience: dict = {}
    mode: str = Field(default="draft", pattern="^(draft|now|schedule)$")
    scheduled_at: Optional[str] = None
    phone: Optional[str] = None


class _AudienceIn(BaseModel):
    audience: dict = {}


class _AdminIn(BaseModel):
    admin_id: int


@router.post("/internal/push/audience")
def push_audience(data: _AudienceIn, db: Session = Depends(get_db)):
    return pcs.audience_stats(db, data.audience)


@router.post("/internal/push/campaigns")
def push_create(data: _PushIn, db: Session = Depends(get_db)):
    return pcs.create(db, data.admin_id, data.model_dump())


@router.post("/internal/push/test")
def push_test(data: _PushIn, db: Session = Depends(get_db)):
    return pcs.test_send(db, data.admin_id, data.model_dump())


@router.post("/internal/push/{cid}/cancel")
def push_cancel(cid: int, data: _AdminIn, db: Session = Depends(get_db)):
    return pcs.cancel(db, data.admin_id, cid)
