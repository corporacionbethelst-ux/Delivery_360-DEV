"""Pydantic schemas for delivery zones."""

from datetime import datetime
from typing import Optional, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
import re

HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


class ZoneBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    code: str = Field(..., min_length=1, max_length=20)
    description: Optional[str] = Field(None, max_length=1000)
    delivery_fee_base: float = Field(0, ge=0)
    cost_per_km: float = Field(0, ge=0)
    estimated_time_min: float = Field(30, ge=1, le=240)
    # FASE 3: Multiplicador de bono para repartidores (default 1.0 = sin cambio)
    bonus_multiplier: float = Field(1.0, ge=0.1, le=5.0)
    is_priority: bool = False
    is_active: bool = True
    color_hex: str = Field("#6b7280", min_length=7, max_length=7)
    center_lat: Optional[float] = Field(None, ge=-90, le=90)
    center_lng: Optional[float] = Field(None, ge=-180, le=180)

    @field_validator("name", "code", "description", mode="before")
    @classmethod
    def strip_text(cls, value):
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("code", mode="after")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        return value.upper()

    @field_validator("color_hex", mode="after")
    @classmethod
    def validate_color(cls, value: str) -> str:
        if not HEX_COLOR_RE.match(value):
            raise ValueError("color_hex debe tener formato hexadecimal #RRGGBB")
        return value.lower()


class ZoneCreate(ZoneBase):
    pass


class ZoneUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    code: Optional[str] = Field(None, min_length=1, max_length=20)
    description: Optional[str] = Field(None, max_length=1000)
    delivery_fee_base: Optional[float] = Field(None, ge=0)
    cost_per_km: Optional[float] = Field(None, ge=0)
    estimated_time_min: Optional[float] = Field(None, ge=1, le=240)
    # FASE 3: Multiplicador de bono para repartidores (opcional)
    bonus_multiplier: Optional[float] = Field(None, ge=0.1, le=5.0)
    is_priority: Optional[bool] = None
    is_active: Optional[bool] = None
    color_hex: Optional[str] = Field(None, min_length=7, max_length=7)
    center_lat: Optional[float] = Field(None, ge=-90, le=90)
    center_lng: Optional[float] = Field(None, ge=-180, le=180)

    @field_validator("name", "code", "description", mode="before")
    @classmethod
    def strip_optional_text(cls, value):
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value

    @field_validator("code", mode="after")
    @classmethod
    def normalize_optional_code(cls, value: Optional[str]) -> Optional[str]:
        return value.upper() if value else value

    @field_validator("color_hex", mode="after")
    @classmethod
    def validate_optional_color(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        if not HEX_COLOR_RE.match(value):
            raise ValueError("color_hex debe tener formato hexadecimal #RRGGBB")
        return value.lower()


class ZoneResponse(ZoneBase):
    id: str
    metadata_revision: Optional[str] = None
    riders_count: int = 0
    active_orders_count: int = 0
    created_at: str
    updated_at: Optional[str] = None
    # FASE 3: Incluir bonus_multiplier en la respuesta
    bonus_multiplier: float = 1.0

    model_config = ConfigDict(from_attributes=True)


class ZoneMetadataUpdate(BaseModel):
    """Sparse operational fields only; money and explicit nulls remain separate."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    code: Optional[str] = Field(None, min_length=1, max_length=20)
    description: Optional[str] = Field(None, max_length=1000)
    estimated_time_min: Optional[float] = Field(None, ge=1, le=240)
    is_priority: Optional[bool] = Field(None, strict=True)
    is_active: Optional[bool] = Field(None, strict=True)
    color_hex: Optional[str] = Field(None, min_length=7, max_length=7)
    center_lat: Optional[float] = Field(None, ge=-90, le=90)
    center_lng: Optional[float] = Field(None, ge=-180, le=180)

    @field_validator("name", "code", "description", mode="before")
    @classmethod
    def strip_text(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("code")
    @classmethod
    def uppercase_code(cls, value):
        return value.upper() if value is not None else value

    @field_validator("color_hex")
    @classmethod
    def color(cls, value):
        if value is not None and not HEX_COLOR_RE.fullmatch(value):
            raise ValueError("Color inválido")
        return value.lower() if value is not None else value

    @field_validator("description")
    @classmethod
    def empty_description(cls, value):
        return value or None

    @field_validator(
        "name", "code", "estimated_time_min", "is_priority", "is_active", "color_hex"
    )
    @classmethod
    def nonnullable(cls, value):
        if value is None:
            raise ValueError("Este dato no puede ser nulo")
        return value

    @model_validator(mode="after")
    def nonempty(self):
        if not self.model_fields_set:
            raise ValueError("Indica al menos un dato operativo")
        return self


class ZoneMetadataResponse(BaseModel):
    id: str
    name: str
    code: str
    description: Optional[str]
    estimated_time_min: float
    is_active: bool
    is_priority: bool
    color_hex: str
    center_lat: Optional[float]
    center_lng: Optional[float]
    metadata_revision: str


class ZoneTariffInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(..., strict=True, ge=0, le=2147483646)
    currency: Literal["USD"]
    base_usd: str
    per_km_usd: str

    @field_validator("base_usd", "per_km_usd", mode="before")
    @classmethod
    def exact_money(cls, value):
        from app.services.bonus_settings_exact import exact_parameter

        return exact_parameter(value, incoming=True)


class ZoneBonusFactorInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(..., strict=True, ge=0, le=2147483646)
    factor: str

    @field_validator("factor", mode="before")
    @classmethod
    def exact_factor(cls, value):
        from app.services.zone_bonus_factors import factor_text

        return factor_text(value, incoming=True)
