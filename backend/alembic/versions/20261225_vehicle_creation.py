"""Keep original registration receipts; do not change existing vehicles."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
revision = '20261225_vehicle_creation'
down_revision = '20261221_zone_deletion'
branch_labels = None
depends_on = None


def upgrade():
    # Historical UUIDs deliberately have no cascading FK: deletion must neither
    # erase acknowledgements nor make a repeated key recreate a deleted vehicle.
    op.create_table('vehicle_creation_receipts',
        sa.Column('actor_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('request_key', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('vehicle_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('payload_sha256', sa.String(64), nullable=False),
        sa.Column('original_snapshot', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('actor_id', 'request_key'),
        sa.UniqueConstraint('vehicle_id', name='uq_vehicle_creation_identity'),
        sa.CheckConstraint("payload_sha256 ~ '^[0-9a-f]{64}$'", name='ck_vehicle_creation_digest'))
    op.execute("CREATE FUNCTION vehicle_creation_immutable() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'Vehicle creation receipts are immutable'; END $$")
    op.execute('CREATE TRIGGER vehicle_creation_no_mutation BEFORE UPDATE OR DELETE ON vehicle_creation_receipts FOR EACH ROW EXECUTE FUNCTION vehicle_creation_immutable()')
    op.execute('CREATE TRIGGER vehicle_creation_no_truncate BEFORE TRUNCATE ON vehicle_creation_receipts FOR EACH STATEMENT EXECUTE FUNCTION vehicle_creation_immutable()')


def downgrade():
    raise RuntimeError('Conservar comprobantes de vehículos; downgrade destructivo bloqueado')
