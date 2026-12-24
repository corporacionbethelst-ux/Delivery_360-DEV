"""Canonical sparse intent; revisions describe content, not an event counter."""

import hashlib
import json
from uuid import UUID
from app.schemas.vehicle_change import VehicleChangePayload


def canonical(payload: dict) -> dict:
    model = VehicleChangePayload.model_validate(payload)
    return dict(
        expected_revision=model.expected_revision,
        changes=model.changes.model_dump(mode="json", exclude_unset=True),
    )


def digest(vehicle: UUID, payload: dict) -> str:
    content = dict(version=1, vehicle_id=str(vehicle), **canonical(payload))
    return hashlib.sha256(
        json.dumps(
            content,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode()
    ).hexdigest()


def snapshot_digest(value: dict) -> str:
    return hashlib.sha256(
        json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode()
    ).hexdigest()
