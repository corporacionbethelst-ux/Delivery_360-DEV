"""Bounded operational zone metadata; excludes money and rider identities."""

from datetime import datetime
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field


class ZoneDirectoryFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    active: bool | None
    priority: bool | None
    search_applied: bool


class ZoneDirectoryCounts(BaseModel):
    model_config = ConfigDict(extra="forbid")
    total: int = Field(ge=0)
    active: int = Field(ge=0)
    inactive: int = Field(ge=0)
    priority: int = Field(ge=0)
    with_center: int = Field(ge=0)


class ZoneDirectoryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    name: str
    code: str
    is_active: bool
    is_priority: bool
    has_center: bool
    riders_count: int = Field(ge=0)
    active_orders_count: int = Field(ge=0)


class ZoneDirectoryPage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal[1] = 1
    metric_scope: Literal["direct_zone_id"] = "direct_zone_id"
    snapshot_scope: Literal["single_statement_per_page"] = "single_statement_per_page"
    generated_at: datetime
    filters: ZoneDirectoryFilters
    counts: ZoneDirectoryCounts
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0, le=2147483647)
    items: list[ZoneDirectoryItem]
    has_more: bool
