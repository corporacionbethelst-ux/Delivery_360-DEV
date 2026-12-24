"""Versioned original registration, separate from the mutable inventory DTO."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.models.enums import VehicleType
from app.services.vehicle_plates import normalize_vehicle_plate


class VehicleCreationPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", use_enum_values=True)
    plate: str = Field(min_length=1, max_length=20)
    type: VehicleType
    model: str = Field(min_length=1, max_length=100)
    color: str = Field(min_length=1, max_length=50)
    year: int = Field(ge=1900, le=2100)
    insurance_expiry: date | None = None
    notes: str | None = Field(default=None, max_length=5000)

    @field_validator("plate", mode="before")
    @classmethod
    def plate_normalized(cls, value):
        return normalize_vehicle_plate(value)

    @field_validator("model", "color", mode="before")
    @classmethod
    def text_normalized(cls, value):
        return value.strip() if isinstance(value, str) else value


class VehicleCreationReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal[1]
    actor_id: UUID
    request_key: UUID
    vehicle_id: UUID
    created_at: datetime
    original: VehicleCreationPayload
    current_state_verified: Literal[False]
