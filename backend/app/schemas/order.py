from pydantic import BaseModel, Field
from typing import Optional
from datetime import date, datetime, time

class OrderBase(BaseModel):
    equipment_id: int
    start_date: date
    end_date: date
    # Summalarni SERVER hisoblaydi (pricing_service). Bu maydonlar faqat
    # eski mobil ilovalar ular bilan so'rov yuborishda davom etayotgani
    # uchun qolgan — kelgan qiymat e'tiborga olinmaydi va create_order
    # ichida qayta yoziladi.
    #
    # Ilgari ular MAJBURIY edi, va shu sababli serverning o'zi buyurtma
    # yaratmoqchi bo'lganda (zayavkadan taklif tanlanganda) 500 chiqardi:
    # yo'q summani to'ldirish kerak bo'lardi.
    total_amount: Optional[float] = Field(None, description="Server hisoblaydi, e'tiborga olinmaydi")
    commission: Optional[float] = Field(None, description="Server hisoblaydi, e'tiborga olinmaydi")
    delivery_latitude: str = Field(..., description="Delivery location latitude")
    delivery_longitude: str = Field(..., description="Delivery location longitude")
    delivery_address: Optional[str] = Field(None, description="Delivery address (optional)")
    delivery_distance: Optional[float] = Field(None, ge=0, description="Delivery distance in km")
    delivery_fee: Optional[float] = Field(None, ge=0, description="Delivery fee")

class OrderCreate(OrderBase):
    """Order yaratish uchun schema (user_id token dan olinadi)"""
    pass

class OrderPriceRequest(BaseModel):
    """
    Narxni oldindan hisoblash uchun. Summalar bu yerda YO'Q — ularni
    server o'zi hisoblaydi, mijozdan qabul qilmaydi.
    """
    equipment_id: int
    start_date: date
    end_date: date
    delivery_latitude: Optional[str] = None
    delivery_longitude: Optional[str] = None


class OrderPricePreview(BaseModel):
    """Ilova ekranda aynan shu raqamlarni ko'rsatadi."""
    days: int
    subtotal: float          # ijara narxi
    commission: float        # platforma ulushi
    delivery_distance: Optional[float] = None  # km
    delivery_fee: float
    total: float


class OrderUpdate(BaseModel):
    """Order yangilash uchun schema (faqat status o'zgartiriladi)"""
    status: Optional[str] = Field(None, description="Order status: pending, confirmed, rejected, cancelled, completed")
    # E6: bekor qilish sababi; faqat status=cancelled bilan hisobga olinadi
    cancel_reason: Optional[str] = Field(None, max_length=30)

class OrderRead(BaseModel):
    id: int
    user_id: int
    equipment_id: int
    start_date: date
    end_date: date
    start_time: Optional[time] = None
    status: str
    total_amount: float
    commission: float
    frozen_amount: float
    delivery_latitude: str
    delivery_longitude: str
    delivery_address: Optional[str]
    delivery_distance: Optional[float]
    delivery_fee: Optional[float]
    created_at: datetime
    updated_at: datetime
    #: Тарифный заказ: cash — наличные владельцу, balance — эскроу.
    payment_method: str = "balance"
    tariff: Optional[str] = None
    hours: Optional[int] = None
    extra_services: Optional[list] = None
    extra_amount: Optional[float] = 0
    departed_at: Optional[datetime] = None
    arrived_at: Optional[datetime] = None
    compensation: Optional[float] = 0
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    extend_requested_hours: Optional[int] = None
    delay_minutes: Optional[int] = None
    delay_reason: Optional[str] = None
    cancelled_by: Optional[str] = None
    cancel_reason: Optional[str] = None
    problem_reported_at: Optional[datetime] = None

    class Config:
        from_attributes = True
