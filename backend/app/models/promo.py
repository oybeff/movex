"""Sovrinli o'yin (Шерзодбек 08.12.2026): referallar, chiptalar, qur'a.

Схема и почему так — миграция b8d2f4a6c071, логика — promo_service.py.
"""
from sqlalchemy import BigInteger, Boolean, Column, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.sql import func

from app.db.base import Base


class PromoCampaign(Base):
    __tablename__ = "promo_campaigns"

    id = Column(Integer, primary_key=True)
    audience = Column(String(10), nullable=False)  # client | driver
    title = Column(String(150), nullable=False)
    description = Column(Text, nullable=True)
    starts_at = Column(DateTime(timezone=True), nullable=False)
    ends_at = Column(DateTime(timezone=True), nullable=False)
    condition = Column(String(20), nullable=False)  # registered | first_order | docs_approved
    tickets_per_referral = Column(Integer, nullable=False, default=1)
    winners_count = Column(Integer, nullable=False, default=1)
    status = Column(String(10), nullable=False, default="active")  # active | drawn
    # draw — RANDOM qur'a; leaderboard — eng ko'p ball (chipta) yutadi (e7a3c9d1b452)
    mode = Column(String(12), nullable=False, default="draw", server_default="draw")
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class PromoPrize(Base):
    __tablename__ = "promo_prizes"

    id = Column(Integer, primary_key=True)
    campaign_id = Column(Integer, ForeignKey("promo_campaigns.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(150), nullable=False)
    image_url = Column(Text, nullable=True)
    quantity = Column(Integer, nullable=False, default=1)
    position = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Referral(Base):
    __tablename__ = "referrals"

    id = Column(Integer, primary_key=True)
    inviter_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    invitee_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    audience = Column(String(10), nullable=False)
    source = Column(String(10), nullable=False, default="code")
    channel = Column(String(5), nullable=True)  # Go bonus: tg | sms
    go_block = Column(String(20), nullable=True)  # Go berilmaydi: device
    qualified_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class PromoTicket(Base):
    __tablename__ = "promo_tickets"

    id = Column(Integer, primary_key=True)
    code = Column(String(20), nullable=False, unique=True)
    audience = Column(String(10), nullable=False)
    campaign_id = Column(Integer, ForeignKey("promo_campaigns.id", ondelete="CASCADE"), nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    referral_id = Column(Integer, ForeignKey("referrals.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class PromoSmsInvite(Base):
    __tablename__ = "promo_sms_invites"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    phone = Column(String(20), nullable=False, index=True)
    sent = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class PromoDraw(Base):
    __tablename__ = "promo_draws"

    id = Column(Integer, primary_key=True)
    uid = Column(String(36), nullable=False, unique=True)
    campaign_id = Column(Integer, ForeignKey("promo_campaigns.id", ondelete="RESTRICT"), nullable=False, unique=True)
    audience = Column(String(10), nullable=False)
    drawn_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    drawn_by = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=True)
    participants_count = Column(Integer, nullable=False)
    tickets_count = Column(Integer, nullable=False)
    winners_count = Column(Integer, nullable=False)
    algorithm = Column(String(40), nullable=False)
    snapshot_hash = Column(String(64), nullable=False)
    snapshot = Column(JSONB, nullable=False)
    seed = Column(String(64), nullable=False)


class PromoWinner(Base):
    __tablename__ = "promo_winners"

    id = Column(Integer, primary_key=True)
    draw_id = Column(Integer, ForeignKey("promo_draws.id", ondelete="RESTRICT"), nullable=False, index=True)
    campaign_id = Column(Integer, ForeignKey("promo_campaigns.id", ondelete="RESTRICT"), nullable=False, index=True)
    place = Column(Integer, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    ticket_code = Column(String(20), nullable=False)
    prize_id = Column(Integer, ForeignKey("promo_prizes.id", ondelete="RESTRICT"), nullable=True)
    prize_title = Column(String(150), nullable=False)
    winner_name = Column(String(100), nullable=False)
    winner_phone = Column(String(20), nullable=False)
    delivered_at = Column(DateTime(timezone=True), nullable=True)
    delivered_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class Blogger(Base):
    """Bloger: promokodlari va Telegram-botdagi statistikasi (17.12.2026)."""
    __tablename__ = "bloggers"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)
    phone = Column(String(20), nullable=True)
    telegram = Column(String(64), nullable=True)
    access_code = Column(String(6), nullable=False, unique=True)
    tg_chat_id = Column(BigInteger, nullable=True, unique=True)
    note = Column(Text, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class PromoCode(Base):
    __tablename__ = "promo_codes"

    id = Column(Integer, primary_key=True)
    code = Column(String(20), nullable=False, unique=True)
    bonus_amount = Column(Numeric(12, 2), nullable=False)
    audience = Column(String(10), nullable=False, default="client")
    blogger_id = Column(Integer, ForeignKey("bloggers.id", ondelete="SET NULL"), nullable=True)
    max_uses = Column(Integer, nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    note = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class PromoCodeUse(Base):
    __tablename__ = "promo_code_uses"

    id = Column(Integer, primary_key=True)
    code_id = Column(Integer, ForeignKey("promo_codes.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    amount = Column(Numeric(12, 2), nullable=False)
    transaction_id = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
