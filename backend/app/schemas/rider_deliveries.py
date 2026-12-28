"""Owner-scoped completed delivery history; monetary values use the exact bonus API."""

from datetime import datetime
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field


class RiderCompletedDelivery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    order_id: UUID
    rider_id: UUID
    status: Literal["COMPLETADA"] = "COMPLETADA"
    customer_name: str | None
    external_id: str | None
    completed_at: datetime | None


class RiderCompletedPage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal[1] = 1
    scope: Literal["own_completed_deliveries"] = "own_completed_deliveries"
    owner_rider_id: UUID
    items: list[RiderCompletedDelivery]
    total: int = Field(ge=0)
    undated_count: int = Field(ge=0)
    limit: int = Field(ge=1, le=50)
    offset: int = Field(ge=0, le=2147483647)
    timezone: str
    generated_at: datetime
