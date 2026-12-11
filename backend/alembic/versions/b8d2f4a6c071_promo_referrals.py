"""Sovrinli o'yin: referallar, chiptalar, qur'a (Шерзодбек 08.12.2026).

Две НЕЗАВИСИМЫЕ акции — для клиентов (audience='client') и водителей
('driver'). Человек приглашает знакомого СВОЕЙ группы; когда приглашённый
выполнил условие акции, пригласившему выдаются билеты; после окончания
акции админ жмёт «RANDOM QUR'A», победителей выбирает сервер.

Результат жеребьёвки неизменяем на уровне базы: триггеры запрещают
UPDATE/DELETE у promo_draws и у promo_winners (кроме отметки о вручении
приза). Так «админ не может повлиять на результат» держится даже при
прямом доступе панели к базе.

Revision ID: b8d2f4a6c071
Revises: a7c1e9d3b562
Create Date: 2026-12-10
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = 'b8d2f4a6c071'
down_revision = 'a7c1e9d3b562'
branch_labels = None
depends_on = None

NOTIFICATION_TYPES = (
    "order_created", "order_confirmed", "order_rejected", "order_cancelled",
    "order_completed", "balance_topup", "payout_paid", "payout_rejected", "system",
    "request_created", "request_offer", "request_offer_accepted", "request_offer_rejected",
    "request_cancelled", "listing_taken", "listing_confirmed", "listing_cancelled",
    "listing_done", "quick_request", "order_departed", "order_arrived", "order_started",
    "order_finished", "order_delayed", "order_extend_requested", "order_extend_approved",
    "order_extend_declined", "listing_offer", "material_order", "material_confirmed",
    "material_cancelled", "material_delivered", "material_moderated", "driver_approved",
    "driver_document_rejected", "material_driver_found", "material_picked_up",
    "material_driver_arrived",
    "freight_driver_found", "freight_loaded", "freight_arrived", "freight_cancelled",
    "order_assigned",
    "dispute_message", "dispute_resolved", "support_reply", "review_hidden",
    "delivery_job", "freight_job",
)
ADDED = ("promo_ticket", "promo_won")


def _in(col, values):
    return f"{col} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def upgrade():
    op.add_column('users', sa.Column('referral_code', sa.String(12), nullable=True))
    op.create_index('ix_users_referral_code', 'users', ['referral_code'], unique=True)

    op.create_table(
        'promo_campaigns',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('audience', sa.String(10), nullable=False),
        sa.Column('title', sa.String(150), nullable=False),
        sa.Column('description', sa.Text, nullable=True),
        sa.Column('starts_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('ends_at', sa.DateTime(timezone=True), nullable=False),
        # client: registered | first_order;  driver: docs_approved | first_order
        sa.Column('condition', sa.String(20), nullable=False),
        sa.Column('tickets_per_referral', sa.Integer, nullable=False, server_default='1'),
        sa.Column('winners_count', sa.Integer, nullable=False, server_default='1'),
        sa.Column('status', sa.String(10), nullable=False, server_default='active'),  # active | drawn
        sa.Column('created_by', sa.Integer, sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("audience IN ('client','driver')", name='check_promo_audience'),
        sa.CheckConstraint("condition IN ('registered','first_order','docs_approved')", name='check_promo_condition'),
        sa.CheckConstraint("status IN ('active','drawn')", name='check_promo_status'),
        sa.CheckConstraint('ends_at > starts_at', name='check_promo_dates'),
        sa.CheckConstraint('tickets_per_referral BETWEEN 1 AND 100', name='check_promo_tickets'),
        sa.CheckConstraint('winners_count BETWEEN 1 AND 1000', name='check_promo_winners'),
    )
    op.create_index('ix_promo_campaigns_audience', 'promo_campaigns', ['audience', 'starts_at'])

    op.create_table(
        'promo_prizes',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('campaign_id', sa.Integer, sa.ForeignKey('promo_campaigns.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('title', sa.String(150), nullable=False),
        sa.Column('image_url', sa.Text, nullable=True),
        sa.Column('quantity', sa.Integer, nullable=False, server_default='1'),
        sa.Column('position', sa.Integer, nullable=False, server_default='0'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('quantity BETWEEN 1 AND 1000', name='check_promo_prize_qty'),
    )

    op.create_table(
        'referrals',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('inviter_id', sa.Integer, sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True),
        # один человек приглашён только один раз
        sa.Column('invitee_id', sa.Integer, sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, unique=True),
        sa.Column('audience', sa.String(10), nullable=False),
        sa.Column('source', sa.String(10), nullable=False, server_default='code'),  # link | code
        sa.Column('qualified_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('inviter_id <> invitee_id', name='check_referral_not_self'),
        sa.CheckConstraint("audience IN ('client','driver')", name='check_referral_audience'),
    )

    op.create_table(
        'promo_tickets',
        sa.Column('id', sa.Integer, primary_key=True),
        # человекочитаемый уникальный номер: C-000123 / D-000045
        sa.Column('code', sa.String(20), nullable=False, unique=True),
        sa.Column('audience', sa.String(10), nullable=False),
        # NULL — акции сейчас нет; билет уйдёт в следующую
        sa.Column('campaign_id', sa.Integer, sa.ForeignKey('promo_campaigns.id', ondelete='CASCADE'), nullable=True, index=True),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('referral_id', sa.Integer, sa.ForeignKey('referrals.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        'promo_sms_invites',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('phone', sa.String(20), nullable=False, index=True),
        sa.Column('sent', sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        'promo_draws',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('uid', sa.String(36), nullable=False, unique=True),
        sa.Column('campaign_id', sa.Integer, sa.ForeignKey('promo_campaigns.id', ondelete='RESTRICT'), nullable=False, unique=True),
        sa.Column('audience', sa.String(10), nullable=False),
        sa.Column('drawn_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('drawn_by', sa.Integer, sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=True),
        sa.Column('participants_count', sa.Integer, nullable=False),
        sa.Column('tickets_count', sa.Integer, nullable=False),
        sa.Column('winners_count', sa.Integer, nullable=False),
        sa.Column('algorithm', sa.String(40), nullable=False),
        # sha256 списка «код билета:user_id» в порядке кода — снимок ДО выбора
        sa.Column('snapshot_hash', sa.String(64), nullable=False),
        sa.Column('snapshot', postgresql.JSONB, nullable=False),
        # 32 байта из secrets — по ним и снимку результат пересчитывается
        sa.Column('seed', sa.String(64), nullable=False),
    )

    op.create_table(
        'promo_winners',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('draw_id', sa.Integer, sa.ForeignKey('promo_draws.id', ondelete='RESTRICT'), nullable=False, index=True),
        sa.Column('campaign_id', sa.Integer, sa.ForeignKey('promo_campaigns.id', ondelete='RESTRICT'), nullable=False, index=True),
        sa.Column('place', sa.Integer, nullable=False),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('ticket_code', sa.String(20), nullable=False),
        sa.Column('prize_id', sa.Integer, sa.ForeignKey('promo_prizes.id', ondelete='RESTRICT'), nullable=True),
        sa.Column('prize_title', sa.String(150), nullable=False),
        sa.Column('winner_name', sa.String(100), nullable=False),
        sa.Column('winner_phone', sa.String(20), nullable=False),
        sa.Column('delivered_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('delivered_by', sa.Integer, sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.UniqueConstraint('draw_id', 'place', name='uq_promo_winner_place'),
        sa.UniqueConstraint('draw_id', 'user_id', name='uq_promo_winner_user'),
    )

    # Неизменяемость: жеребьёвку нельзя ни переписать, ни удалить; у
    # победителя меняется только отметка «приз вручён».
    op.execute("""
        CREATE OR REPLACE FUNCTION promo_draws_immutable() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'promo_draws is append-only';
        END $$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER trg_promo_draws_immutable BEFORE UPDATE OR DELETE ON promo_draws
        FOR EACH ROW EXECUTE PROCEDURE promo_draws_immutable();
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION promo_winners_immutable() RETURNS trigger AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'promo_winners is append-only';
            END IF;
            IF NEW.draw_id <> OLD.draw_id OR NEW.campaign_id <> OLD.campaign_id
               OR NEW.place <> OLD.place OR NEW.user_id <> OLD.user_id
               OR NEW.ticket_code <> OLD.ticket_code
               OR NEW.prize_id IS DISTINCT FROM OLD.prize_id
               OR NEW.prize_title <> OLD.prize_title
               OR NEW.winner_name <> OLD.winner_name OR NEW.winner_phone <> OLD.winner_phone THEN
                RAISE EXCEPTION 'promo_winners: only delivery mark can change';
            END IF;
            RETURN NEW;
        END $$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER trg_promo_winners_immutable BEFORE UPDATE OR DELETE ON promo_winners
        FOR EACH ROW EXECUTE PROCEDURE promo_winners_immutable();
    """)

    op.drop_constraint("check_notification_type", "notifications", type_="check")
    op.create_check_constraint("check_notification_type", "notifications",
                               _in('type', NOTIFICATION_TYPES + ADDED))


def downgrade():
    op.execute("DELETE FROM notifications WHERE type IN ('promo_ticket','promo_won')")
    op.drop_constraint("check_notification_type", "notifications", type_="check")
    op.create_check_constraint("check_notification_type", "notifications",
                               _in('type', NOTIFICATION_TYPES))
    op.execute("DROP TRIGGER IF EXISTS trg_promo_winners_immutable ON promo_winners")
    op.execute("DROP TRIGGER IF EXISTS trg_promo_draws_immutable ON promo_draws")
    op.execute("DROP FUNCTION IF EXISTS promo_winners_immutable()")
    op.execute("DROP FUNCTION IF EXISTS promo_draws_immutable()")
    op.drop_table('promo_winners')
    op.drop_table('promo_draws')
    op.drop_table('promo_sms_invites')
    op.drop_table('promo_tickets')
    op.drop_table('referrals')
    op.drop_table('promo_prizes')
    op.drop_index('ix_promo_campaigns_audience', 'promo_campaigns')
    op.drop_table('promo_campaigns')
    op.drop_index('ix_users_referral_code', 'users')
    op.drop_column('users', 'referral_code')
