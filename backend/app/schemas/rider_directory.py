"""Minimal operational directory; no contacts, location, balances or eligibility claim."""

from datetime import datetime
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field
from app.models.rider import RiderStatus


class RiderDirectoryFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: RiderStatus | None
    online: bool | None
    account_active: bool | None
    search_applied: bool


class RiderDirectoryCounts(BaseModel):
    model_config = ConfigDict(extra="forbid")
    total: int = Field(ge=0)
    active: int = Field(ge=0)
    pending: int = Field(ge=0)
    inactive: int = Field(ge=0)
    busy: int = Field(ge=0)
    suspended: int = Field(ge=0)
    status_unknown: int = Field(ge=0)
    online: int = Field(ge=0)
    online_unknown: int = Field(ge=0)
    accounts_active: int = Field(ge=0)
    accounts_unknown: int = Field(ge=0)
    order_linked: int = Field(ge=0)
    company_linked: int = Field(ge=0)
    undated: int = Field(ge=0)


class RiderDirectoryRow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    full_name: str
    status: RiderStatus | None
    is_online: bool | None
    account_active: bool | None
    order_linked: bool
    company_linked: bool
    undated: bool


class RiderDirectoryPage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal[1] = 1
    snapshot_scope: Literal["single_statement_per_page"] = "single_statement_per_page"
    generated_at: datetime
    filters: RiderDirectoryFilters
    counts: RiderDirectoryCounts
    limit: int = Field(ge=1, le=100)
    items: list[RiderDirectoryRow]
    next_cursor: str | None
