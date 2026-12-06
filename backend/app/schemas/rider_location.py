"""Schemas para telemetría y ubicación de repartidores."""

from pydantic import BaseModel, Field
from typing import Annotated, Optional

Latitude = Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
Longitude = Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]
NonNegativeFinite = Annotated[float, Field(ge=0, allow_inf_nan=False)]
Heading = Annotated[float, Field(ge=0, le=360, allow_inf_nan=False)]
BatteryLevel = Annotated[int, Field(ge=0, le=100)]


class LocationUpdate(BaseModel):
    """Actualización básica de coordenadas GPS."""

    lat: Latitude = Field(..., description="Latitud")
    lng: Longitude = Field(..., description="Longitud")
    accuracy: Optional[NonNegativeFinite] = Field(
        None, description="Precisión en metros"
    )


class HeartbeatRequest(LocationUpdate):
    """
    Payload completo para el heartbeat del repartidor.
    Incluye ubicación y metadatos del dispositivo.
    """

    speed: Optional[NonNegativeFinite] = Field(None, description="Velocidad en m/s")
    battery_level: Optional[BatteryLevel] = Field(
        None, description="Nivel de batería %"
    )
    heading: Optional[Heading] = Field(None, description="Dirección en grados")


class TrackingSample(LocationUpdate):
    """Validated service input; speed retains the tracking contract in km/h."""

    speed_kmh: Optional[NonNegativeFinite] = None
    heading_degrees: Optional[Heading] = None
