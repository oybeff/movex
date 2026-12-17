"""Sherzodbek 17.12.2026: promokod va blogerlar, qo'shimcha xizmatlar,
texnika turi bo'yicha garov, hujjat raqami

- equipment_catalog.cash_deposit — shu tur uchun naqd buyurtma garovi
  (NULL — umumiy `cash_deposit_amount`, 0 — garovsiz). «Labo ga shart emas,
  maxsus texnika hammasiga depozit shart».
- driver_documents.doc_number — operator rasmga qarab qo'lda kiritadi
  (texpasport, prava raqami).
- equipment_services — qo'shimcha xizmatlar katalogi (assenizator: 3 m
  shlanka standart, har qo'shimcha metr 15 000).
- bloggers, promo_codes, promo_code_uses — promokod: buyurtma berishda
  kiritsa bonus (yechib bo'lmaydigan) tushadi; blogerga statistika.

Revision ID: a1d7c3e9f502
Revises: f3b8d2a6c419
"""
from alembic import op
import sqlalchemy as sa

revision = "a1d7c3e9f502"
down_revision = "f3b8d2a6c419"
branch_labels = None
depends_on = None


PM_BEFORE = "payment_method IN ('rahmat','click','payme','uzum','card','cash','admin') OR payment_method IS NULL"
PM_AFTER = "payment_method IN ('rahmat','click','payme','uzum','card','cash','admin','promo') OR payment_method IS NULL"


def upgrade():
    # Promokod bonusi tranzaksiyasi: payment_method='promo'
    op.drop_constraint("check_transaction_payment_method", "balance_transactions", type_="check")
    op.create_check_constraint("check_transaction_payment_method", "balance_transactions", PM_AFTER)
    op.add_column("equipment_catalog", sa.Column("cash_deposit", sa.Numeric(12, 2), nullable=True))
    op.create_check_constraint("check_catalog_cash_deposit", "equipment_catalog",
                               "cash_deposit IS NULL OR cash_deposit >= 0")
    op.add_column("driver_documents", sa.Column("doc_number", sa.String(40), nullable=True))

    op.create_table(
        "equipment_services",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("equipment_type", sa.String(40),
                  sa.ForeignKey("equipment_catalog.code", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("name_uz", sa.String(100), nullable=False),
        sa.Column("name_ru", sa.String(100), nullable=False),
        # fixed — bir martalik; meter/hour/piece/km — birlik narxi
        sa.Column("unit", sa.String(10), nullable=False, server_default="fixed"),
        sa.Column("price", sa.Numeric(12, 2), nullable=False),
        # Narxga kirgan miqdor (3 m shlanka standart) — undan oshgani pullik
        sa.Column("included_qty", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.CheckConstraint("unit IN ('fixed','meter','hour','piece','km')", name="check_equipment_service_unit"),
        sa.CheckConstraint("price > 0", name="check_equipment_service_price"),
        sa.CheckConstraint("included_qty >= 0", name="check_equipment_service_included"),
    )

    # Haydovchi buyurtma oxirida kiritgan qo'shimcha xizmatlar: [{id, name_uz, name_ru, unit, qty, paid_qty,
    # price, amount}] va jami summa — mijoz haydovchiga QO'LDA to'laydi (tizimda pul harakati yo'q).
    op.add_column("orders", sa.Column("extra_services", sa.JSON(), nullable=True))
    op.add_column("orders", sa.Column("extra_amount", sa.Numeric(12, 2), nullable=False, server_default="0"))

    op.create_table(
        "bloggers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("phone", sa.String(20), nullable=True),
        sa.Column("telegram", sa.String(64), nullable=True),
        # Bot shu kod bilan blogerni taniydi (6 raqam)
        sa.Column("access_code", sa.String(6), nullable=False, unique=True),
        sa.Column("tg_chat_id", sa.BigInteger(), nullable=True, unique=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "promo_codes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(20), nullable=False, unique=True),
        sa.Column("bonus_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("audience", sa.String(10), nullable=False, server_default="client"),
        sa.Column("blogger_id", sa.Integer(), sa.ForeignKey("bloggers.id", ondelete="SET NULL"), nullable=True),
        sa.Column("max_uses", sa.Integer(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.CheckConstraint("bonus_amount > 0", name="check_promo_code_bonus"),
        sa.CheckConstraint("audience IN ('client','driver','all')", name="check_promo_code_audience"),
        sa.CheckConstraint("max_uses IS NULL OR max_uses > 0", name="check_promo_code_max_uses"),
    )

    op.create_table(
        "promo_code_uses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code_id", sa.Integer(), sa.ForeignKey("promo_codes.id", ondelete="CASCADE"), nullable=False, index=True),
        # Bitta odam — bitta promokod, umrida bir marta
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("transaction_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade():
    op.execute("DELETE FROM balance_transactions WHERE payment_method = 'promo'")
    op.drop_constraint("check_transaction_payment_method", "balance_transactions", type_="check")
    op.create_check_constraint("check_transaction_payment_method", "balance_transactions", PM_BEFORE)
    op.drop_table("promo_code_uses")
    op.drop_table("promo_codes")
    op.drop_table("bloggers")
    op.drop_table("equipment_services")
    op.drop_column("orders", "extra_amount")
    op.drop_column("orders", "extra_services")
    op.drop_column("driver_documents", "doc_number")
    op.drop_constraint("check_catalog_cash_deposit", "equipment_catalog", type_="check")
    op.drop_column("equipment_catalog", "cash_deposit")
