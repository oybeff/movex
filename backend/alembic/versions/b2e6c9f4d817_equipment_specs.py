"""Анкета техники по типу (Шерзодбек 18.12.2026)

equipment.specs — ответы на вопросы типа: ход, размер, стрела, ковш…
Вопросы — app/core/equipment_specs.py.

Revision ID: b2e6c9f4d817
Revises: a1d7c3e9f502
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "b2e6c9f4d817"
down_revision = "a1d7c3e9f502"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("equipment", sa.Column("specs", JSONB, nullable=True))


def downgrade():
    op.drop_column("equipment", "specs")
