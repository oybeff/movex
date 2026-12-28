"""Напоминания водителю загрузить документы (Шерзодбек 28.12.2026)

users.doc_reminders — сколько напоминаний ушло (0–2), doc_reminded_at —
когда последнее. Счётчик в users, а не в памяти: воркеров два, и
напоминание не должно уйти дважды или повториться после перезапуска.

Revision ID: d1a6e3b8f527
Revises: c7f4a1e8d935
"""
from alembic import op
import sqlalchemy as sa

revision = "d1a6e3b8f527"
down_revision = "c7f4a1e8d935"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("doc_reminders", sa.SmallInteger(), nullable=False, server_default="0"))
    op.add_column("users", sa.Column("doc_reminded_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column("users", "doc_reminded_at")
    op.drop_column("users", "doc_reminders")
