from sqlalchemy import CheckConstraint, Column, Date, DateTime, ForeignKey, Index, Integer, String, text
from sqlalchemy.sql import func

from app.db.base import Base


class TrafficEvent(Base):
    """
    Путь человека из рекламы: визит на сайт, нажатие «Google Play»,
    установка (первый запуск приложения). Правила — traffic_service.py.
    visitor_id — случайный номер браузера или установки, не телефон и не IP.
    """

    __tablename__ = "traffic_events"

    id = Column(Integer, primary_key=True)
    kind = Column(String(10), nullable=False)  # visit | click | install
    visitor_id = Column(String(40), nullable=False)
    day = Column(Date, nullable=False)  # по Ташкенту
    app = Column(String(10), nullable=False, server_default="")  # client | driver | ''
    source = Column(String(40), nullable=False, server_default="")
    medium = Column(String(40), nullable=False, server_default="")
    campaign = Column(String(100), nullable=False, server_default="")
    content = Column(String(100), nullable=False, server_default="")
    term = Column(String(100), nullable=False, server_default="")
    installer = Column(String(20), nullable=True)  # play | apk | other
    app_version = Column(String(20), nullable=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    __table_args__ = (
        CheckConstraint("kind IN ('visit','click','install')", name="check_traffic_kind"),
        Index("ix_traffic_day_kind", "day", "kind"),
        Index("ix_traffic_user", "user_id"),
        Index("uq_traffic_site", "kind", "visitor_id", "day", "app", "campaign", unique=True,
              postgresql_where=text("kind <> 'install'")),
        Index("uq_traffic_install", "visitor_id", unique=True, postgresql_where=text("kind = 'install'")),
    )
