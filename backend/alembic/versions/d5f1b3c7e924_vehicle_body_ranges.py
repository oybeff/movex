"""Kuzov o'lchamlari diapazon bilan (Sherzodbek 11.12.2026)

«MOVEXGO – YUK TRANSPORTLARI O‘LCHAMLARI»: eni va bo'yi «1.3–1.4 m» kabi
oraliq. body_length_m / body_width_m — pastki chegara (shunga sig'sa,
har qanday shu rusumdagi mashinaga sig'adi, «sig'maydi» tekshiruvi shunga
qaraydi), *_max_m — yuqori chegara, faqat ko'rsatish uchun.

Revision ID: d5f1b3c7e924
Revises: c4e8a2d6f917
"""
from alembic import op
import sqlalchemy as sa

revision = "d5f1b3c7e924"
down_revision = "c4e8a2d6f917"
branch_labels = None
depends_on = None

# code: (bo'yi min, bo'yi max, eni min, eni max)
SIZES = {
    "labo": (1.9, 2.0, 1.3, 1.4),
    "isuzu_3": (3.5, 4.5, 1.8, 2.1),
    "isuzu": (3.5, 4.5, 1.8, 2.1),
    "porter": (2.7, 3.1, 1.6, 1.7),
    "gazel": (3.0, 4.2, 1.9, 2.1),
    "kamaz": (5.0, 7.0, 2.3, 2.5),
}


def upgrade():
    op.add_column("delivery_vehicles", sa.Column("body_length_max_m", sa.Numeric(5, 2), nullable=True))
    op.add_column("delivery_vehicles", sa.Column("body_width_max_m", sa.Numeric(5, 2), nullable=True))
    for code, (lmin, lmax, wmin, wmax) in SIZES.items():
        op.execute(sa.text(
            "UPDATE delivery_vehicles SET body_length_m = :lmin, body_length_max_m = :lmax, "
            "body_width_m = :wmin, body_width_max_m = :wmax WHERE code = :code"
        ).bindparams(lmin=lmin, lmax=lmax, wmin=wmin, wmax=wmax, code=code))


def downgrade():
    op.drop_column("delivery_vehicles", "body_width_max_m")
    op.drop_column("delivery_vehicles", "body_length_max_m")
