"""Sovrinli o'yin: «eng ko'p ball» rejimi (Sherzodbek 12.12.2026)

«Har bir taklif uchun bir ball, haftalik yoki oylik sovrinni bali eng
baland odam yutadi». Aksiyada rejim: draw — avvalgidek RANDOM qur'a,
leaderboard — g'oliblar ball bo'yicha (ball = shu aksiyadagi chiptalar
soni; teng bo'lsa — shu ballga birinchi yetgan).

Revision ID: e7a3c9d1b452
Revises: d5f1b3c7e924
"""
from alembic import op
import sqlalchemy as sa

revision = "e7a3c9d1b452"
down_revision = "d5f1b3c7e924"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "promo_campaigns",
        sa.Column("mode", sa.String(12), nullable=False, server_default="draw"),
    )
    op.create_check_constraint(
        "ck_promo_campaigns_mode", "promo_campaigns", "mode IN ('draw', 'leaderboard')"
    )


def downgrade():
    op.drop_constraint("ck_promo_campaigns_mode", "promo_campaigns", type_="check")
    op.drop_column("promo_campaigns", "mode")
