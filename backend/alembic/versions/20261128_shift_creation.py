"""Add actor-scoped shift creation receipts without rewriting historical shifts."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261128_shift_creation"
down_revision = "20261122_notification_kinds"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "shift_creation_receipts",
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("request_key", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("payload_sha256", sa.String(64), nullable=False),
        sa.Column("shift_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("actor_id", "request_key"),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["shift_id"], ["shifts.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("shift_id"),
    )


def downgrade():
    # Application rollback is compatible with the additive table. Database
    # downgrade must not silently forget keys that have already committed.
    raise RuntimeError("Conservar comprobantes de turnos; esta migración no admite downgrade destructivo")
