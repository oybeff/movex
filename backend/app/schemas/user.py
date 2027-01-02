from pydantic import BaseModel, EmailStr, Field
from typing import Optional
from datetime import datetime

class UserBase(BaseModel):
    full_name: str
    email: Optional[EmailStr] = None  # Optional (not used)
    phone: str  # Required
    role: str

class UserCreate(UserBase):
    password: str = "dummy"  # Optional, backend generates random password
    # Sovrinli o'yin: kim taklif qilgan. link — kod Google Play'dan keldi
    # (Install Referrer), code — odam qo'lda kiritdi.
    referral_code: Optional[str] = Field(default=None, max_length=20)
    referral_source: Optional[str] = Field(default=None, pattern="^(link|code)$")
    referral_channel: Optional[str] = Field(default=None, pattern="^(tg|sms)$")

class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None

    # Interfeys tili. Ilova til almashtirilganda yuboradi — shundan keyin
    # xabarnomalar va push shu tilda keladi.
    language: Optional[str] = Field(default=None, pattern="^(uz|ru)$")

class UserRead(UserBase):
    id: int
    avatar_url: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
