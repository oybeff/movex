"""Kod emailga (Resend), SMS — zaxira (Sherzodbek 15.12.2026)

otp_verifications: channel (sms | email) va email — kod qayerga ketgani.
admin_invites.email — taklif xati.
users.phone_verified: email orqali ro'yxatdan o'tganda raqam SMS bilan
tasdiqlanmagan bo'ladi — admin buni ko'radi. Eski hisoblarning hammasi
SMS bilan tasdiqlangan, shuning uchun sukut bo'yicha true.

Revision ID: f3b8d2a6c419
Revises: e7a3c9d1b452
"""
from alembic import op
import sqlalchemy as sa

revision = "f3b8d2a6c419"
down_revision = "e7a3c9d1b452"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("otp_verifications",
                  sa.Column("channel", sa.String(5), nullable=False, server_default="sms"))
    op.add_column("otp_verifications", sa.Column("email", sa.String(100), nullable=True))
    op.create_check_constraint("check_otp_channel", "otp_verifications", "channel IN ('sms', 'email')")
    op.add_column("users",
                  sa.Column("phone_verified", sa.Boolean(), nullable=False, server_default=sa.true()))
    # Admin taklifi emailga ham ketadi; qabul qilinganda email hisobga yoziladi
    op.add_column("admin_invites", sa.Column("email", sa.String(100), nullable=True))


def downgrade():
    op.drop_column("admin_invites", "email")
    op.drop_column("users", "phone_verified")
    op.drop_constraint("check_otp_channel", "otp_verifications", type_="check")
    op.drop_column("otp_verifications", "email")
    op.drop_column("otp_verifications", "channel")
