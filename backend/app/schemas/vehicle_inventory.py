"""One-statement inventory pages; totals describe all matching rows, not a page."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field
from app.models.enums import VehicleType, VehicleStatus


class InventoryFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: VehicleType | None
    status: VehicleStatus | None
    available_only: bool
    search_applied: bool


class InventoryCounts(BaseModel):
    model_config = ConfigDict(extra="forbid")
    total: int = Field(ge=0)
    active: int = Field(ge=0)
    maintenance: int = Field(ge=0)
    inactive: int = Field(ge=0)
    available: int = Field(ge=0)
    insurance_expired: int = Field(ge=0)
    insurance_missing: int = Field(ge=0)


class InventoryVehicle(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    plate: str
    type: VehicleType
    model: str
    color: str
    year: int
    status: VehicleStatus
    insurance_expiry: date | None
    available: bool


class VehicleInventoryPage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal[1] = 1
    snapshot_scope: Literal["single_statement_per_page"] = "single_statement_per_page"
    generated_at: datetime
    filters: InventoryFilters
    counts: InventoryCounts
    limit: int = Field(ge=1, le=100)
    items: list[InventoryVehicle]
    next_cursor: str | None
