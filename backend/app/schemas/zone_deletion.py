"""Private acknowledgement for an actor-owned, completed deletion."""

from typing import Literal
from pydantic import BaseModel


class ZoneDeletionResult(BaseModel):
    id: str
    message: Literal["Zona eliminada exitosamente"]
    metadata_revision: str


class ZoneDeletionReceiptResponse(BaseModel):
    version: Literal[1]
    request_key: str
    actor_id: str
    zone_id: str
    metadata_revision: str
    created_at: str
    result: ZoneDeletionResult
