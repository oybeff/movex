"""Аналитика рекламы: визит → Google Play → установка → регистрация (28.12.2026)

Revision ID: e2b7f4c9a638
Revises: d1a6e3b8f527
"""
from alembic import op
import sqlalchemy as sa

revision = "e2b7f4c9a638"
down_revision = "d1a6e3b8f527"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "traffic_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("visitor_id", sa.String(40), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("app", sa.String(10), nullable=False, server_default=""),
        sa.Column("source", sa.String(40), nullable=False, server_default=""),
        sa.Column("medium", sa.String(40), nullable=False, server_default=""),
        sa.Column("campaign", sa.String(100), nullable=False, server_default=""),
        sa.Column("content", sa.String(100), nullable=False, server_default=""),
        sa.Column("term", sa.String(100), nullable=False, server_default=""),
        sa.Column("installer", sa.String(20), nullable=True),
        sa.Column("app_version", sa.String(20), nullable=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("kind IN ('visit','click','install')", name="check_traffic_kind"),
    )
    op.create_index("ix_traffic_day_kind", "traffic_events", ["day", "kind"])
    op.create_index("ix_traffic_user", "traffic_events", ["user_id"])
    # Один человек за день по одной кампании — одна строка; установка — одна навсегда.
    op.create_index("uq_traffic_site", "traffic_events", ["kind", "visitor_id", "day", "app", "campaign"],
                    unique=True, postgresql_where=sa.text("kind <> 'install'"))
    op.create_index("uq_traffic_install", "traffic_events", ["visitor_id"],
                    unique=True, postgresql_where=sa.text("kind = 'install'"))


def downgrade():
    op.drop_table("traffic_events")
