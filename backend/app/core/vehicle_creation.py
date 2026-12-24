"""Canonical effective registration input; not a signature or permission grant."""

import hashlib
import json
from uuid import UUID
from fastapi import HTTPException
from app.schemas.vehicle_creation import VehicleCreationPayload


def parse_key(value: str) -> UUID:
    try:
        if not isinstance(value, str) or len(value) not in (32, 36):
            raise ValueError("Invalid key")
        return UUID(value)
    except (ValueError, AttributeError) as exc:
        raise HTTPException(
            status_code=422, detail="Idempotency-Key debe ser un UUID"
        ) from exc


def canonical(payload: dict) -> dict:
    return VehicleCreationPayload.model_validate(payload).model_dump(mode="json")


def digest(payload: dict) -> str:
    content = json.dumps(
        {"version": 1, "original": canonical(payload)},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )
    return hashlib.sha256(content.encode("utf-8")).hexdigest()
