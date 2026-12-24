"""Administrative edits only; ownership, plate, type and operational status are excluded."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
    model_serializer,
)


class VehicleAdministrativePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: str | None = Field(default=None, min_length=1, max_length=100)
    color: str | None = Field(default=None, min_length=1, max_length=50)
    year: int | None = Field(default=None, ge=1900, le=2100, strict=True)
    insurance_expiry: date | None = None
    notes: str | None = Field(default=None, max_length=5000)

    @field_validator("model", "color", mode="before")
    @classmethod
    def text(cls, value):
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def selected(self):
        if not self.model_fields_set or any(
            getattr(self, k) is None
            for k in self.model_fields_set & {"model", "color", "year"}
        ):
            raise ValueError("Seleccione campos administrativos válidos")
        return self

    @model_serializer
    def sparse(self):
        return {name: getattr(self, name) for name in self.model_fields_set}


class VehicleAdministrativeState(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: str = Field(min_length=1, max_length=100)
    color: str = Field(min_length=1, max_length=50)
    year: int = Field(ge=1900, le=2100, strict=True)
    insurance_expiry: date | None
    notes: str | None = Field(max_length=5000)


class VehicleChangePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    changes: VehicleAdministrativePatch


class VehicleChangeOriginal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    result_revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    changes: VehicleAdministrativePatch
    before: VehicleAdministrativeState
    after: VehicleAdministrativeState


class VehicleChangeReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal[1]
    actor_id: UUID
    request_key: UUID
    vehicle_id: UUID
    created_at: datetime
    original: VehicleChangeOriginal
    current_state_verified: Literal[False]
