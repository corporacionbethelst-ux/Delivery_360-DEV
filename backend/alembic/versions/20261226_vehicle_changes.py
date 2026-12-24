"""Add administrative edit receipts without rewriting inventory or old receipts."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261226_vehicle_changes"
down_revision = "20261225_vehicle_creation"
branch_labels = None
depends_on = None


def upgrade():
    # Historical identities deliberately have no deletion FK. Several edits per vehicle are allowed.
    op.create_table(
        "vehicle_change_receipts",
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("request_key", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("vehicle_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("payload_sha256", sa.String(64), nullable=False),
        sa.Column("original_sha256", sa.String(64), nullable=False),
        sa.Column("original_snapshot", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("actor_id", "request_key"),
        sa.CheckConstraint(
            "payload_sha256 ~ '^[0-9a-f]{64}$'", name="ck_vehicle_change_digest"
        ),
        sa.CheckConstraint(
            "original_sha256 ~ '^[0-9a-f]{64}$'",
            name="ck_vehicle_change_original_digest",
        ),
    )
    op.execute(
        "CREATE FUNCTION vehicle_change_immutable() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'Vehicle change receipts are immutable'; END $$"
    )
    op.execute(
        "CREATE TRIGGER vehicle_change_no_mutation BEFORE UPDATE OR DELETE ON vehicle_change_receipts FOR EACH ROW EXECUTE FUNCTION vehicle_change_immutable()"
    )
    op.execute(
        "CREATE TRIGGER vehicle_change_no_truncate BEFORE TRUNCATE ON vehicle_change_receipts FOR EACH STATEMENT EXECUTE FUNCTION vehicle_change_immutable()"
    )


def downgrade():
    raise RuntimeError(
        "Conservar comprobantes de cambios; downgrade destructivo bloqueado"
    )
