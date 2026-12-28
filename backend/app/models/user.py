from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, Numeric, SmallInteger, String, Text
from sqlalchemy.sql import func
from sqlalchemy import CheckConstraint
from app.db.base import Base

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(100), nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=True)  # Optional
    phone = Column(String(20), unique=True, index=True, nullable=False)  # Required
    # false — ro'yxatdan o'tish kodi EMAILGA ketgan, raqam SMS bilan tasdiqlanmagan (15.12.2026)
    phone_verified = Column(Boolean, nullable=False, default=True, server_default="true")
    password_hash = Column(Text, nullable=False)
    role = Column(String(20), nullable=False)

    # Qidiruv va xabarnoma radiusi.
    #
    # Egasi uchun: shu nuqtadan radius ichidagi zayavkalar haqida xabar
    # keladi — butun O'zbekiston bo'ylab bildirishnoma olish ma'nosiz.
    # Mijoz uchun: katalog va xaritada shu radiusdagi texnika ko'rsatiladi.
    #
    # Nuqta bo'sh bo'lsa radius ishlatilmaydi va hech narsa filtrlanmaydi:
    # sozlamagan foydalanuvchi hech narsa ko'rmay qolmasligi kerak.
    search_latitude = Column(Numeric(10, 7), nullable=True)
    search_longitude = Column(Numeric(10, 7), nullable=True)
    search_radius_km = Column(Integer, nullable=False, default=100)

    # Interfeys tili. Serverda yoziladigan matnlar (xabarnoma, push) shu
    # til bo'yicha tuziladi.
    #
    # Ilovaning o'zi tarjimani bilardi, lekin push matnini SERVER yozadi va
    # telefon ekranida uni qayta tarjima qilib bo'lmaydi. Shuning uchun til
    # bazada ham turishi kerak.
    language = Column(String(5), nullable=False, default="uz")
    # Фото профиля (Pr2): свой файл из /static/avatars/
    avatar_url = Column(Text, nullable=True)

    # Adminkadan boshqariladi.
    #
    # is_blocked — umuman kira olmaydi. Kirish paytida tekshiriladi.
    # is_frozen  — kiradi va hammasini ko'radi, lekin buyurtma bera olmaydi,
    #              taklif yubora olmaydi, e'lon qo'ya olmaydi va pul yecha
    #              olmaydi. Nizoli holatlar uchun: odamni yo'qotmaymiz,
    #              lekin pul harakatini to'xtatamiz.
    is_blocked = Column(Boolean, nullable=False, default=False)
    is_frozen = Column(Boolean, nullable=False, default=False)
    blocked_reason = Column(Text, nullable=True)
    # Admin P4 (C3/C4): srok, kim va nega. blocked_until o'tsa — blok
    # keyingi so'rovda o'zi olinadi (account_state.lift_expired_block).
    blocked_until = Column(DateTime(timezone=True), nullable=True)
    blocked_at = Column(DateTime(timezone=True), nullable=True)
    blocked_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    block_reason_code = Column(String(20), nullable=True)
    block_note = Column(Text, nullable=True)

    # E'lon joylash narxi shu odam uchun. NULL — umumiy narx
    # (app_settings.listing_fee_amount), 0 — bepul. Adminkadan qo'yiladi.
    listing_fee_override = Column(Numeric(12, 2), nullable=True)

    last_login_at = Column(DateTime(timezone=True), nullable=True)

    # Admin P5: panel roli (faqat role='admin' uchun) va «ishdan ketgan».
    admin_role = Column(String(20), nullable=True)
    admin_disabled_at = Column(DateTime(timezone=True), nullable=True)
    # Ilova har so'rovda X-App-* sarlavhalarini yuboradi (dependencies.touch_app_info).
    last_seen_at = Column(DateTime(timezone=True), nullable=True)
    # Напоминания о документах водителя: сколько ушло и когда последнее
    doc_reminders = Column(SmallInteger, nullable=False, default=0, server_default="0")
    doc_reminded_at = Column(DateTime(timezone=True), nullable=True)
    app_version = Column(String(20), nullable=True)
    app_platform = Column(String(10), nullable=True)
    app_flavor = Column(String(10), nullable=True)
    # Sovrinli o'yin: shaxsiy taklif kodi (movexgo.uz/r/KOD). Birinchi
    # so'rovda promo_service.ensure_code yaratadi.
    referral_code = Column(String(12), unique=True, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        CheckConstraint("role IN ('client','owner','admin')", name="check_role"),
        CheckConstraint(
            "search_radius_km > 0 AND search_radius_km <= 1000",
            name="check_search_radius",
        ),
        CheckConstraint("language IN ('uz','ru')", name="check_user_language"),
        CheckConstraint(
            "admin_role IS NULL OR admin_role IN ('super_admin','operator','finance','moderator','support')",
            name="check_user_admin_role",
        ),
        CheckConstraint(
            "listing_fee_override IS NULL OR listing_fee_override >= 0",
            name="check_listing_fee_override",
        ),
    )
