"""Durable deletion identity; no Zone FK because the target is removed."""

from datetime import datetime
from uuid import UUID
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base
from app.models.order import utc_now_naive


class ZoneDeletionReceipt(Base):
    __tablename__ = "zone_deletion_receipts"
    __table_args__ = (
        CheckConstraint(
            "metadata_revision ~ '^[0-9a-f]{64}$'", name="ck_zone_deletion_revision"
        ).ddl_if(dialect="postgresql"),
    )
    actor_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    request_key: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    zone_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    metadata_revision: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=utc_now_naive, nullable=False
    )
