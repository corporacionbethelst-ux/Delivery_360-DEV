"""Persist actor-owned zone deletion receipts without changing existing zones."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261221_zone_deletion"
down_revision = "20261130_order_creation"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "zone_deletion_receipts",
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("request_key", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("zone_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("metadata_revision", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("actor_id", "request_key"),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="RESTRICT"),
        sa.CheckConstraint(
            "metadata_revision ~ '^[0-9a-f]{64}$'", name="ck_zone_deletion_revision"
        ),
    )
    op.execute(
        """CREATE FUNCTION zone_deletion_receipt_immutable() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'Zone deletion receipts are immutable'; END $$"""
    )
    op.execute(
        """CREATE TRIGGER zone_deletion_receipt_no_mutation BEFORE UPDATE OR DELETE ON zone_deletion_receipts FOR EACH ROW EXECUTE FUNCTION zone_deletion_receipt_immutable()"""
    )
    op.execute(
        """CREATE TRIGGER zone_deletion_receipt_no_truncate BEFORE TRUNCATE ON zone_deletion_receipts FOR EACH STATEMENT EXECUTE FUNCTION zone_deletion_receipt_immutable()"""
    )


def downgrade():
    raise RuntimeError(
        "Conservar comprobantes de eliminación; no se admite downgrade destructivo"
    )
