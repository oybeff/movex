"""Вывод на привязанную карту (Шерзодбек 28.12.2026)

payout_requests.card_id — карта, привязанная через Multicard: SMS-код
проверяет банк, выплата идёт по токену. NULL — заявка старого приложения,
где номер карты вводился руками.

Revision ID: c7f4a1e8d935
Revises: b2e6c9f4d817
"""
from alembic import op
import sqlalchemy as sa

revision = "c7f4a1e8d935"
down_revision = "b2e6c9f4d817"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("payout_requests", sa.Column("card_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_payout_requests_card", "payout_requests", "user_cards",
        ["card_id"], ["id"], ondelete="SET NULL",
    )


def downgrade():
    op.drop_constraint("fk_payout_requests_card", "payout_requests", type_="foreignkey")
    op.drop_column("payout_requests", "card_id")
