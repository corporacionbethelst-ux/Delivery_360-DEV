from uuid import uuid4
import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from app.core.vehicle_creation import canonical, digest, parse_key
from app.schemas.vehicle_creation import VehicleCreationPayload


def payload(**changes):
    return dict(
        plate=" abc123 ",
        type="MOTO",
        model=" Model ",
        color=" Blue ",
        year=2026,
        **changes,
    )


def test_effective_defaults_and_normalization_have_one_identity():
    one = payload()
    two = dict(
        plate="ABC123",
        type="MOTO",
        model="Model",
        color="Blue",
        year=2026,
        insurance_expiry=None,
        notes=None,
    )
    assert canonical(one) == two and digest(one) == digest(two)


@pytest.mark.parametrize(
    "field,value",
    [
        ("color", "Red"),
        ("year", 2025),
        ("notes", ""),
        ("insurance_expiry", "2027-01-01"),
    ],
)
def test_effective_changes_have_a_different_identity(field, value):
    one = payload()
    two = payload()
    two[field] = value
    assert digest(one) != digest(two)


@pytest.mark.parametrize("value", ["", "not-a-uuid", "x" * 100, None])
def test_bad_keys_are_private_validation_errors(value):
    with pytest.raises(HTTPException) as error:
        parse_key(value)
    assert error.value.status_code == 422


def test_uuid_equivalence():
    key = uuid4()
    assert parse_key(str(key)) == parse_key(key.hex.upper())


@pytest.mark.parametrize(
    "changes",
    [
        {"notes": "x" * 5001},
        {"unknown": "private"},
        {"model": " "},
        {"year": 2101},
        {"type": "BOAT"},
    ],
)
def test_new_protocol_rejects_ignored_or_invalid_fields(changes):
    value = payload()
    value.update(changes)
    with pytest.raises(ValidationError):
        VehicleCreationPayload.model_validate(value)
