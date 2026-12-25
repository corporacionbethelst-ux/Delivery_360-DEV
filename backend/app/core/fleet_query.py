"""Reject ignored or ambiguous query names without disclosing their contents."""

from collections.abc import Collection
from fastapi import HTTPException, Request

VEHICLE_INVENTORY_FIELDS = frozenset(
    {"limit", "cursor", "type", "status", "search", "available_only"}
)
RIDER_DIRECTORY_FIELDS = frozenset(
    {"limit", "cursor", "status", "online", "account_active", "search"}
)
FLEET_QUERY_ERROR = (
    "Filtros de flota no válidos: utiliza parámetros conocidos "
    "y una sola aparición de cada uno."
)


def ensure_unique_fleet_query(request: Request, allowed: Collection[str]) -> None:
    seen: set[str] = set()
    for name, _ in request.query_params.multi_items():
        if name not in allowed or name in seen:
            raise HTTPException(
                status_code=422,
                detail=FLEET_QUERY_ERROR,
                headers={"Cache-Control": "private, no-store", "Vary": "Authorization"},
            )
        seen.add(name)
