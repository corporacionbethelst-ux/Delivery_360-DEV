"""Append WhatsApp without changing existing channels, records or preferences."""

from alembic import op

revision = "20270101_whatsapp_channel"
down_revision = "20261226_vehicle_changes"
branch_labels = None
depends_on = None


def upgrade():
    # PostgreSQL requires the new label to commit before it can be used.
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE notificationchannel ADD VALUE IF NOT EXISTS 'WHATSAPP'")


def downgrade():
    raise RuntimeError("Conservar canales e historial; downgrade destructivo bloqueado")
