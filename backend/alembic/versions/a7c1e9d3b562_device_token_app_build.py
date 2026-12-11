"""Push-токен знает, из какого приложения и какой версии он пришёл.

Входящий заказ водителю (quick_request, delivery_job, freight_job) с
1.0.17 звонит мелодией по кругу и открывает приложение поверх других
(Шерзодбек 05.12.2026, «как Yandex Taxi / Uzum Tezkor»). Для этого push
идёт БЕЗ блока notification — иначе Android рисует его сам и наш код не
запускается. Старая сборка такой push не покажет вовсе, поэтому сервер
шлёт его только токенам MoveX GO Driver новой версии — их и отличают эти
две колонки. Пусто — старая сборка, получает обычный push.

Revision ID: a7c1e9d3b562
Revises: e5a9c3f7d281
Create Date: 2026-12-10
"""
import sqlalchemy as sa
from alembic import op

revision = 'a7c1e9d3b562'
down_revision = 'e5a9c3f7d281'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('device_tokens', sa.Column('app_flavor', sa.String(16), nullable=True))
    op.add_column('device_tokens', sa.Column('app_version', sa.String(20), nullable=True))


def downgrade():
    op.drop_column('device_tokens', 'app_version')
    op.drop_column('device_tokens', 'app_flavor')
