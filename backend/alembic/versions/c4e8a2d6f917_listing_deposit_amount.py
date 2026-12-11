"""listings.deposit_amount — залог автора, замороженный при подтверждении

Revision ID: c4e8a2d6f917
Revises: b8d2f4a6c071
Create Date: 2026-12-11

Без этой колонки отмена объявления, где залога не было, снимала 100 000 с
чужой заморозки автора (эскроу его заказа). Подтверждённым по залоговой
схеме (с 23.11.2026) объявлениям залог проставляется задним числом.
"""
from alembic import op
import sqlalchemy as sa

revision = "c4e8a2d6f917"
down_revision = "b8d2f4a6c071"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("listings", sa.Column("deposit_amount", sa.Numeric(12, 2), nullable=True))
    op.execute(
        "UPDATE listings SET deposit_amount = 100000 "
        "WHERE status = 'confirmed' AND confirmed_at >= '2026-11-23'"
    )
    # POST /users/ сохранял номер как прислали: «+998…» не находился при
    # входе. Приводим к 998…, если такой номер ещё не занят.
    op.execute(
        "UPDATE users u SET phone = substr(u.phone, 2) "
        "WHERE u.phone LIKE '+998%' AND NOT EXISTS "
        "(SELECT 1 FROM users x WHERE x.phone = substr(u.phone, 2))"
    )


def downgrade():
    op.drop_column("listings", "deposit_amount")
