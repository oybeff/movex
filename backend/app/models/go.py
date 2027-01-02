"""Go bonus (Шерзодбек 31.12.2026). Схема и причины — миграция b4e8d1c6a927, логика — go_service.py."""
from sqlalchemy import JSON, BigInteger, Boolean, Column, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.sql import func

from app.db.base import Base


def _user(ondelete="CASCADE", **kw):
    return Column(Integer, ForeignKey("users.id", ondelete=ondelete), **kw)


def _now(**kw):
    return Column(DateTime(timezone=True), server_default=func.now(), nullable=False, **kw)


class GoBalance(Base):
    __tablename__ = "go_balances"
    user_id = _user(primary_key=True)
    balance = Column(Integer, nullable=False, default=0, server_default="0")
    region = Column(String(60), nullable=True)
    tg_user_id = Column(BigInteger, nullable=True, unique=True)
    tg_link_token = Column(String(40), nullable=True, unique=True)
    updated_at = _now(onupdate=func.now())


class GoTransaction(Base):
    __tablename__ = "go_transactions"
    id = Column(Integer, primary_key=True)
    user_id = _user(nullable=False)
    amount = Column(Integer, nullable=False)
    #: kod vazifa | redeem | refund | admin | prize
    reason = Column(String(30), nullable=False)
    ref_key = Column(String(40), nullable=False)
    note = Column(Text, nullable=True)
    admin_id = _user("SET NULL", nullable=True)
    created_at = _now()


class GoTask(Base):
    __tablename__ = "go_tasks"
    code = Column(String(30), primary_key=True)
    title_uz = Column(String(100), nullable=False)
    title_ru = Column(String(100), nullable=False)
    sub_uz = Column(String(150), nullable=True)
    sub_ru = Column(String(150), nullable=True)
    amount = Column(Integer, nullable=False)
    limit_type = Column(String(12), nullable=False)  # once | day | week | per_invite
    limit_value = Column(Integer, nullable=False, default=1)
    audience = Column(String(10), nullable=False)  # all | driver | client
    requires_review = Column(Boolean, nullable=False, default=False)
    is_active = Column(Boolean, nullable=False, default=True)
    sort = Column(Integer, nullable=False, default=0)
    url = Column(String(200), nullable=True)


class GoSubmission(Base):
    __tablename__ = "go_task_submissions"
    id = Column(Integer, primary_key=True)
    user_id = _user(nullable=False)
    task_code = Column(String(30), ForeignKey("go_tasks.code"), nullable=False)
    photo_url = Column(Text, nullable=True)
    status = Column(String(10), nullable=False, default="pending")
    reason = Column(Text, nullable=True)
    reviewed_by = _user("SET NULL", nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = _now()


class Gift(Base):
    __tablename__ = "gifts"
    id = Column(Integer, primary_key=True)
    title = Column(String(60), nullable=False)
    description = Column(String(300), nullable=True)
    image_url = Column(Text, nullable=True)
    category = Column(String(12), nullable=False)
    price_go = Column(Integer, nullable=False)
    cost_sum = Column(Numeric(12, 2), nullable=False, default=0)
    stock = Column(Integer, nullable=True)  # NULL — cheksiz
    audience = Column(String(10), nullable=False, default="driver")
    delivery = Column(String(10), nullable=False)  # auto | manual
    auto_action = Column(String(20), nullable=True)
    auto_value = Column(Integer, nullable=True)  # kun
    per_user_limit = Column(Integer, nullable=True)
    limit_period = Column(String(6), nullable=False, default="total")  # total | month
    starts_at = Column(DateTime(timezone=True), nullable=True)
    ends_at = Column(DateTime(timezone=True), nullable=True)
    sort = Column(Integer, nullable=False, default=0)
    status = Column(String(10), nullable=False, default="hidden")
    created_at = _now()


class GiftRedemption(Base):
    __tablename__ = "gift_redemptions"
    id = Column(Integer, primary_key=True)
    user_id = _user(nullable=False)
    gift_id = Column(Integer, ForeignKey("gifts.id"), nullable=False)
    gift_title = Column(String(60), nullable=False)
    price_go = Column(Integer, nullable=False)
    cost_sum = Column(Numeric(12, 2), nullable=False, default=0)
    status = Column(String(10), nullable=False, default="new")
    admin_note = Column(Text, nullable=True)
    reject_reason = Column(Text, nullable=True)
    handled_by = _user("SET NULL", nullable=True)
    handled_at = Column(DateTime(timezone=True), nullable=True)
    created_at = _now()


class GoPerk(Base):
    __tablename__ = "go_perks"
    id = Column(Integer, primary_key=True)
    user_id = _user(nullable=False)
    kind = Column(String(20), nullable=False)  # commission_free | priority
    starts_at = Column(DateTime(timezone=True), nullable=False)
    ends_at = Column(DateTime(timezone=True), nullable=False)
    redemption_id = Column(Integer, ForeignKey("gift_redemptions.id", ondelete="CASCADE"), nullable=True)


class GoOnlineDay(Base):
    __tablename__ = "go_online_days"
    user_id = _user(primary_key=True)
    day = Column(Date, primary_key=True)
    seconds = Column(Integer, nullable=False, default=0)


class GoMonth(Base):
    __tablename__ = "go_months"
    month = Column(Date, primary_key=True)
    closed_at = _now()


class GoMonthResult(Base):
    __tablename__ = "go_month_results"
    id = Column(Integer, primary_key=True)
    month = Column(Date, nullable=False)
    kind = Column(String(8), nullable=False)  # driver | region
    place = Column(Integer, nullable=False)
    user_id = _user("SET NULL", nullable=True)
    name = Column(String(100), nullable=False)
    score = Column(Integer, nullable=False)
    prize = Column(Text, nullable=True)
    prize_by = _user("SET NULL", nullable=True)
    prize_at = Column(DateTime(timezone=True), nullable=True)


class GoDevice(Base):
    __tablename__ = "go_devices"
    id = Column(Integer, primary_key=True)
    device = Column(String(80), nullable=False, index=True)
    user_id = _user("SET NULL", nullable=True)
    created_at = _now()


class GoHeadStart(Base):
    __tablename__ = "go_head_starts"
    ref = Column(String(40), primary_key=True)
    until = Column(DateTime(timezone=True), nullable=False)
    user_ids = Column(JSON, nullable=False)
