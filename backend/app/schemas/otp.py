from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime

class OTPSendRequest(BaseModel):
    """Request to send OTP to phone number"""
    phone: str
    #: Ilova tili ('uz'/'ru'). RO'YXATDAN O'TISHDA kerak: foydalanuvchi
    #: hali bazada yo'q, va SMS tilini faqat ilova aytadi. Mavjud
    #: foydalanuvchida uning saqlangan tili ustuvor.
    language: Optional[str] = None
    #: auto — kod emailga (bor bo'lsa), sms — SMS. Berilmasa (ESKI ilova) — SMS.
    channel: Optional[str] = Field(default=None, pattern="^(auto|email|sms)$")
    #: Ro'yxatdan o'tishda kiritilgan email (faqat yangi raqam uchun ishlatiladi)
    email: Optional[str] = Field(default=None, max_length=100)

class OTPSendResponse(BaseModel):
    """Response after sending OTP"""
    success: bool
    message: str
    expires_in: int  # seconds
    channel: Optional[str] = None       # sms | email
    destination: Optional[str] = None   # niqoblangan manzil
    need_email: bool = False            # yangi raqam — email so'ralsin

class OTPVerifyRequest(BaseModel):
    """Request to verify OTP code"""
    phone: str
    otp_code: str

class OTPVerifyResponse(BaseModel):
    """Response after verifying OTP"""
    success: bool
    message: str
    access_token: Optional[str] = None
    token_type: Optional[str] = None
    user_id: Optional[int] = None
    role: Optional[str] = None

class OTPVerificationRead(BaseModel):
    """OTP verification record"""
    id: int
    phone: str
    attempts: int
    is_verified: bool
    is_blocked: bool
    blocked_until: Optional[datetime] = None
    expires_at: datetime
    created_at: datetime

    class Config:
        from_attributes = True

