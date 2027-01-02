"""Go bonus: ball, vazifalar, sovg'alar do'koni, reyting (Шерзодбек 31.12.2026)

Revision ID: b4e8d1c6a927
Revises: e2b7f4c9a638
"""
from alembic import op
import sqlalchemy as sa

revision = "b4e8d1c6a927"
down_revision = "e2b7f4c9a638"
branch_labels = None
depends_on = None

# code, uz, ru, izoh uz, izoh ru, Go, limit turi, limit, kimga, tekshiruv, tartib, havola
TASKS = [
    ("invite_sms", "SMS orqali taklif yuborish", "Пригласить по SMS",
     "Taklif qilingan odam ro'yxatdan o'tganda", "Когда приглашённый зарегистрируется",
     5, "day", 20, "all", False, 10, None),
    ("invite_tg", "Telegram orqali taklif yuborish", "Пригласить через Telegram",
     "Taklif qilingan odam ro'yxatdan o'tganda", "Когда приглашённый зарегистрируется",
     3, "day", 20, "all", False, 20, None),
    ("tg_join", "Telegram kanalga a'zo bo'ling", "Вступите в Telegram-канал",
     "@movexgo_uz", "@movexgo_uz", 5, "once", 1, "all", False, 30, "https://t.me/movexgo_uz"),
    ("tg_share", "Telegram kanalni ulashing", "Поделитесь Telegram-каналом",
     "Do'stlarga @movexgo_uz", "Отправьте друзьям @movexgo_uz", 5, "once", 1, "all", False, 40,
     "https://t.me/share/url?url=https://t.me/movexgo_uz"),
    ("ig_follow", "Instagram'ga obuna bo'ling", "Подпишитесь на Instagram",
     "@movexgo_uz", "@movexgo_uz", 5, "once", 1, "all", False, 50, "https://instagram.com/movexgo_uz"),
    ("profile_full", "Profilni to'liq to'ldiring", "Заполните профиль полностью",
     "Rasm, texnika rasmi, hujjatlar", "Фото, фото техники, документы", 10, "once", 1, "driver", False, 60, None),
    ("first_order", "Birinchi buyurtmani bajaring", "Выполните первый заказ",
     "Buyurtma bajarilganda", "Когда заказ выполнен", 20, "once", 1, "driver", False, 70, None),
    ("online_7days", "7 kun ketma-ket onlayn bo'ling", "7 дней подряд онлайн",
     "Har kuni kamida 2 soat", "Каждый день минимум 2 часа", 15, "week", 1, "driver", False, 80, None),
    ("sticker", "Mashinaga MovexGo stikeri", "Наклейка MovexGo на машине",
     "Rasm yuboring, admin tasdiqlaydi", "Отправьте фото, админ проверит", 30, "once", 1, "driver", True, 90, None),
    ("invite_first_order", "Taklif qilgan haydovchi ishlasa", "Приглашённый водитель начал работать",
     "Uning 1-buyurtmasi uchun", "За его первый заказ", 20, "per_invite", 1, "driver", False, 100, None),
]

SETTINGS = {
    "go_enabled": "1", "go_day_price": "500", "go_min_orders": "1", "go_online_hours": "2",
    "go_points_per_order": "2", "go_monthly_budget": "0", "go_channel": "@movexgo_uz",
    "go_regions": ("Andijon shahri, Xonobod shahri, Andijon tumani, Asaka, Baliqchi, Bo'ston, Buloqboshi, "
                   "Izboskan, Jalaquduq, Marhamat, Oltinko'l, Paxtaobod, Qo'rg'ontepa, Shahrixon, "
                   "Ulug'nor, Xo'jaobod, Boshqa hudud"),
}


NEW_TYPES = ("go_award", "go_gift", "go_review")


NOTIFICATION_TYPES = (
    "balance_topup", "delivery_job", "dispute_message", "dispute_resolved", "driver_approved",
    "driver_document_rejected", "freight_arrived", "freight_cancelled", "freight_driver_found",
    "freight_job", "freight_loaded", "listing_cancelled", "listing_confirmed", "listing_done",
    "listing_offer", "listing_taken", "material_cancelled", "material_confirmed", "material_delivered",
    "material_driver_arrived", "material_driver_found", "material_moderated", "material_order",
    "material_picked_up", "order_arrived", "order_assigned", "order_cancelled", "order_completed",
    "order_confirmed", "order_created", "order_delayed", "order_departed", "order_extend_approved",
    "order_extend_declined", "order_extend_requested", "order_finished", "order_rejected",
    "order_started", "payout_paid", "payout_rejected", "promo_ticket", "promo_won", "quick_request",
    "request_cancelled", "request_created", "request_offer", "request_offer_accepted",
    "request_offer_rejected", "review_hidden", "support_reply", "system",
)


def _set_types(types):
    op.drop_constraint("check_notification_type", "notifications", type_="check")
    op.create_check_constraint("check_notification_type", "notifications",
                               "type IN (" + ", ".join(f"'{t}'" for t in types) + ")")


def _ts(name="created_at", nullable=False):
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable,
                     server_default=None if nullable else sa.func.now())


def _user(name="user_id", ondelete="CASCADE", nullable=False, **kw):
    return sa.Column(name, sa.Integer(), sa.ForeignKey("users.id", ondelete=ondelete), nullable=nullable, **kw)


def upgrade():
    op.create_table(
        "go_balances",
        _user(primary_key=True),
        sa.Column("balance", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("region", sa.String(60), nullable=True),
        sa.Column("tg_user_id", sa.BigInteger(), nullable=True, unique=True),
        sa.Column("tg_link_token", sa.String(40), nullable=True, unique=True),
        _ts("updated_at"),
        sa.CheckConstraint("balance >= 0", name="check_go_balance"),
    )
    op.create_table(
        "go_transactions",
        sa.Column("id", sa.Integer(), primary_key=True),
        _user(),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(30), nullable=False),
        # Bir voqea uchun Go ikki marta yozilmaydi: taklif id, «once», hafta…
        sa.Column("ref_key", sa.String(40), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        _user("admin_id", "SET NULL", True),
        _ts(),
        sa.UniqueConstraint("user_id", "reason", "ref_key", name="uq_go_tx"),
        sa.CheckConstraint("amount <> 0", name="check_go_tx_amount"),
    )
    op.create_index("ix_go_tx_user", "go_transactions", ["user_id", "id"])
    op.create_index("ix_go_tx_created", "go_transactions", ["created_at"])
    tasks = op.create_table(
        "go_tasks",
        sa.Column("code", sa.String(30), primary_key=True),
        sa.Column("title_uz", sa.String(100), nullable=False),
        sa.Column("title_ru", sa.String(100), nullable=False),
        sa.Column("sub_uz", sa.String(150), nullable=True),
        sa.Column("sub_ru", sa.String(150), nullable=True),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("limit_type", sa.String(12), nullable=False),
        sa.Column("limit_value", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("audience", sa.String(10), nullable=False),
        sa.Column("requires_review", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("url", sa.String(200), nullable=True),
        sa.CheckConstraint("amount > 0 AND limit_value > 0", name="check_go_task_amount"),
    )
    op.bulk_insert(tasks, [dict(
        code=c, title_uz=u, title_ru=r, sub_uz=su, sub_ru=sr, amount=a, limit_type=lt, limit_value=lv,
        audience=au, requires_review=rv, sort=s, url=url,
    ) for c, u, r, su, sr, a, lt, lv, au, rv, s, url in TASKS])
    op.create_table(
        "go_task_submissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        _user(index=True),
        sa.Column("task_code", sa.String(30), sa.ForeignKey("go_tasks.code"), nullable=False),
        sa.Column("photo_url", sa.Text(), nullable=True),
        sa.Column("status", sa.String(10), nullable=False, server_default="pending"),
        sa.Column("reason", sa.Text(), nullable=True),
        _user("reviewed_by", "SET NULL", True),
        _ts("reviewed_at", True),
        _ts(),
        sa.CheckConstraint("status IN ('pending','approved','rejected')", name="check_go_submission"),
    )
    op.create_index("uq_go_submission_open", "go_task_submissions", ["user_id", "task_code"], unique=True,
                    postgresql_where=sa.text("status IN ('pending','approved')"))
    gifts = op.create_table(
        "gifts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(60), nullable=False),
        sa.Column("description", sa.String(300), nullable=True),
        sa.Column("image_url", sa.Text(), nullable=True),
        sa.Column("category", sa.String(12), nullable=False),
        sa.Column("price_go", sa.Integer(), nullable=False),
        sa.Column("cost_sum", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("stock", sa.Integer(), nullable=True),
        sa.Column("audience", sa.String(10), nullable=False, server_default="driver"),
        sa.Column("delivery", sa.String(10), nullable=False),
        sa.Column("auto_action", sa.String(20), nullable=True),
        sa.Column("auto_value", sa.Integer(), nullable=True),
        sa.Column("per_user_limit", sa.Integer(), nullable=True),
        sa.Column("limit_period", sa.String(6), nullable=False, server_default="total"),
        _ts("starts_at", True),
        _ts("ends_at", True),
        sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(10), nullable=False, server_default="hidden"),
        _ts(),
        sa.CheckConstraint("price_go > 1 AND cost_sum >= 0", name="check_gift_price"),
        sa.CheckConstraint("stock IS NULL OR stock >= 0", name="check_gift_stock"),
        sa.CheckConstraint("category IN ('free','fuel','paynet','clothes','priority','other')", name="check_gift_category"),
        sa.CheckConstraint("audience IN ('driver','client','all')", name="check_gift_audience"),
        sa.CheckConstraint("status IN ('active','hidden','archived')", name="check_gift_status"),
        sa.CheckConstraint("limit_period IN ('total','month')", name="check_gift_period"),
        sa.CheckConstraint(
            "(delivery = 'manual' AND auto_action IS NULL) OR (delivery = 'auto' AND auto_value > 0 "
            "AND auto_action IN ('commission_free','priority') AND audience = 'driver')", name="check_gift_delivery"),
    )
    op.bulk_insert(gifts, [
        dict(title="1 kun komissiyasiz", description="24 soat davomida olgan buyurtmalaringizdan komissiya olinmaydi.",
             category="free", price_go=500, stock=None, audience="driver", delivery="auto",
             auto_action="commission_free", auto_value=1, sort=10, status="active"),
        dict(title="3 kun buyurtma birinchi sizga", description="Yangi buyurtma sizga boshqalardan oldin keladi.",
             category="priority", price_go=150, stock=None, audience="driver", delivery="auto",
             auto_action="priority", auto_value=3, sort=20, status="active"),
    ])
    op.create_table(
        "gift_redemptions",
        sa.Column("id", sa.Integer(), primary_key=True),
        _user(index=True),
        sa.Column("gift_id", sa.Integer(), sa.ForeignKey("gifts.id"), nullable=False),
        sa.Column("gift_title", sa.String(60), nullable=False),
        sa.Column("price_go", sa.Integer(), nullable=False),
        sa.Column("cost_sum", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("status", sa.String(10), nullable=False, server_default="new"),
        sa.Column("admin_note", sa.Text(), nullable=True),
        sa.Column("reject_reason", sa.Text(), nullable=True),
        _user("handled_by", "SET NULL", True),
        _ts("handled_at", True),
        _ts(),
        sa.CheckConstraint("status IN ('new','done','rejected')", name="check_redemption_status"),
    )
    op.create_index("ix_redemptions_status", "gift_redemptions", ["status", "created_at"])
    op.create_table(
        "go_perks",
        sa.Column("id", sa.Integer(), primary_key=True),
        _user(),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("redemption_id", sa.Integer(), sa.ForeignKey("gift_redemptions.id", ondelete="CASCADE"), nullable=True),
    )
    op.create_index("ix_go_perks", "go_perks", ["user_id", "kind", "ends_at"])
    op.create_table(
        "go_online_days",
        _user(primary_key=True),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("seconds", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_table(
        "go_month_results",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("month", sa.Date(), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),  # driver | region
        sa.Column("place", sa.Integer(), nullable=False),
        _user(ondelete="SET NULL", nullable=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("prize", sa.Text(), nullable=True),
        _user("prize_by", "SET NULL", True),
        _ts("prize_at", True),
        sa.UniqueConstraint("month", "kind", "place", name="uq_go_month"),
    )
    op.create_table("go_months", sa.Column("month", sa.Date(), primary_key=True), _ts("closed_at"))
    op.create_table(
        "go_devices",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("device", sa.String(80), nullable=False, index=True),
        _user(ondelete="SET NULL", nullable=True),
        _ts(),
        sa.UniqueConstraint("device", "user_id", name="uq_go_device"),
    )
    # Ustuvorlik: shu vaqtgacha buyurtmani faqat user_ids ko'radi
    op.create_table(
        "go_head_starts",
        sa.Column("ref", sa.String(40), primary_key=True),
        sa.Column("until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_ids", sa.JSON(), nullable=False),
    )
    op.add_column("referrals", sa.Column("channel", sa.String(5), nullable=True))
    op.add_column("referrals", sa.Column("go_block", sa.String(20), nullable=True))
    _set_types(NOTIFICATION_TYPES + NEW_TYPES)
    conn = op.get_bind()
    for k, v in SETTINGS.items():
        conn.execute(sa.text("INSERT INTO app_settings (key, value) VALUES (:k, to_json(CAST(:v AS text)))"
                             " ON CONFLICT (key) DO NOTHING"), {"k": k, "v": v})
    # Takliflar uchun Go — tizim ishga tushgandan keyin kelganlarga
    conn.execute(sa.text("INSERT INTO app_settings (key, value) VALUES ('go_started_at', to_json(now()::text))"
                         " ON CONFLICT (key) DO NOTHING"))


def downgrade():
    op.execute("DELETE FROM notifications WHERE type IN ('go_award','go_gift','go_review')")
    _set_types(NOTIFICATION_TYPES)
    op.drop_column("referrals", "go_block")
    op.drop_column("referrals", "channel")
    for t in ("go_head_starts", "go_devices", "go_months", "go_month_results", "go_online_days", "go_perks",
              "gift_redemptions", "gifts", "go_task_submissions", "go_tasks", "go_transactions", "go_balances"):
        op.drop_table(t)
    op.execute("DELETE FROM app_settings WHERE key LIKE 'go\\_%'")
