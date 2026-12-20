"""Conditional operational state, independent of money, statistics and timestamps.

This fingerprint is not a credential, event counter or idempotency receipt.
Returning to identical metadata yields the same revision.
"""

import hashlib
import hmac
import json
import re

from fastapi import HTTPException
from app.models.zone import Zone


def zone_metadata_snapshot(zone: Zone) -> dict:
    return {
        "id": str(zone.id),
        "name": zone.name,
        "code": zone.code,
        "description": zone.description,
        "estimated_time_min": float(zone.estimated_time_min),
        "is_active": zone.is_active,
        "is_priority": zone.is_priority,
        "color_hex": zone.color_hex,
        "center_lat": float(zone.center_lat) if zone.center_lat is not None else None,
        "center_lng": float(zone.center_lng) if zone.center_lng is not None else None,
    }


def zone_metadata_revision(zone: Zone) -> str:
    return hashlib.sha256(
        json.dumps(
            zone_metadata_snapshot(zone),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
            allow_nan=False,
        ).encode()
    ).hexdigest()


def zone_metadata_view(zone: Zone) -> dict:
    return {
        **zone_metadata_snapshot(zone),
        "metadata_revision": zone_metadata_revision(zone),
    }


def metadata_precondition(value: str | None) -> str:
    if value is None:
        raise HTTPException(
            428, "Consulta la ficha antes de modificar o eliminar la zona"
        )
    token = (
        value[1:-1]
        if len(value) == 66 and value.startswith('"') and value.endswith('"')
        else value
    )
    if not re.fullmatch(r"[a-f0-9]{64}", token):
        raise HTTPException(422, "Revisión de metadatos inválida")
    return token


def ensure_zone_metadata_revision(zone: Zone, expected: str) -> None:
    if not hmac.compare_digest(zone_metadata_revision(zone), expected):
        raise HTTPException(
            409,
            {
                "code": "ZONE_METADATA_CONFLICT",
                "message": "La zona cambió. Consulta la ficha y revisa los datos antes de continuar.",
            },
        )
