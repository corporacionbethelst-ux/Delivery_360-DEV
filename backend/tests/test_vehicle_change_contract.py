from uuid import UUID
import pytest
from pydantic import ValidationError
from app.core.vehicle_change import canonical, digest, snapshot_digest
from app.schemas.vehicle_change import VehicleChangePayload

VEHICLE = UUID("11111111-1111-4111-8111-111111111111")


def body(**changes):
    return dict(expected_revision="a" * 64, changes=changes)


def test_sparse_null_and_absent_are_distinct():
    assert canonical(body(color=" Blue ")) == body(color="Blue")
    assert canonical(body(notes=None)) == body(notes=None)
    assert digest(VEHICLE, body(notes=None)) != digest(VEHICLE, body(notes=""))
    assert set(
        VehicleChangePayload.model_validate(body(color="Blue")).model_dump(mode="json")[
            "changes"
        ]
    ) == {"color"}


@pytest.mark.parametrize(
    "changes",
    [
        {},
        dict(plate="NEW"),
        dict(status="BAJA"),
        dict(rider_id=None),
        dict(type="AUTO"),
        dict(model=None),
        dict(model=" "),
        dict(year=None),
        dict(year=True),
        dict(year="2026"),
        dict(year=1800),
        dict(color="x" * 51),
        dict(notes="x" * 5001),
        dict(notes="😀" * 2501),
        dict(model="😀" * 51),
        dict(color="😀" * 26),
        dict(insurance_expiry="2026-02-30"),
    ],
)
def test_new_protocol_rejects_nonadministrative_or_invalid_intents(changes):
    with pytest.raises(ValidationError):
        canonical(body(**changes))


@pytest.mark.parametrize("revision", ["", "x" * 64, "A" * 64, "a" * 63, None])
def test_revision_requires_exact_content_token(revision):
    with pytest.raises(ValidationError):
        canonical(dict(expected_revision=revision, changes={"color": "Blue"}))


def test_dates_defaults_and_vehicle_identity():
    assert canonical(body(insurance_expiry="2027-01-01")) == body(
        insurance_expiry="2027-01-01"
    )
    assert digest(VEHICLE, body(model=" Model ", color="Blue")) == digest(
        VEHICLE, body(color="Blue", model="Model")
    )
    assert digest(VEHICLE, body(color="Blue")) != digest(
        UUID(int=2), body(color="Blue")
    )
    assert snapshot_digest({"after": 1, "before": 2}) == snapshot_digest(
        {"before": 2, "after": 1}
    )
