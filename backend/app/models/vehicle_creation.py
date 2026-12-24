"""Immutable historical identity; survives deletion of a vehicle or its actor."""

from datetime import datetime
from uuid import UUID
from sqlalchemy import DateTime, String, JSON, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base
from app.core.json_types import JsonValue
from app.models.vehicle import utc_now_naive


class VehicleCreation(Base):
    __tablename__ = "vehicle_creation_receipts"
    actor_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    request_key: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    vehicle_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    original_snapshot: Mapped[JsonValue] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=utc_now_naive, nullable=False
    )
    __table_args__ = (
        UniqueConstraint("vehicle_id", name="uq_vehicle_creation_identity"),
    )
