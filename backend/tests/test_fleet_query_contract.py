"""Both fleet read endpoints reject names that would otherwise be ignored."""

import pytest
from fastapi import HTTPException
from starlette.requests import Request
from app.core.fleet_query import (
    ensure_unique_fleet_query,
    VEHICLE_INVENTORY_FIELDS,
    RIDER_DIRECTORY_FIELDS,
    FLEET_QUERY_ERROR,
)

KINDS = [VEHICLE_INVENTORY_FIELDS, RIDER_DIRECTORY_FIELDS]


def request(query):
    return Request(
        dict(
            type="http", method="GET", path="/", headers=[], query_string=query.encode()
        )
    )


def rejected(query, fields):
    with pytest.raises(HTTPException) as exc:
        ensure_unique_fleet_query(request(query), fields)
    assert exc.value.status_code == 422
    assert exc.value.detail == FLEET_QUERY_ERROR
    assert exc.value.headers == {
        "Cache-Control": "private, no-store",
        "Vary": "Authorization",
    }
    assert "PRIVATE" not in str(exc.value.detail)


@pytest.mark.parametrize("fields", KINDS)
@pytest.mark.parametrize("name", ["serach", "include_private", ""])
def test_unknown_names_are_private_and_not_silently_ignored(fields, name):
    rejected(name + "=PRIVATE-QUERY", fields)


@pytest.mark.parametrize("fields", KINDS)
@pytest.mark.parametrize("value", ["ACTIVO", "INACTIVO"])
def test_repeated_status_is_rejected_even_when_the_value_is_identical(fields, value):
    rejected("status=ACTIVO&status=" + value, fields)


@pytest.mark.parametrize("fields", KINDS)
def test_percent_decoded_names_cannot_hide_repetition(fields):
    rejected("status=ACTIVO&%73tatus=ACTIVO", fields)


@pytest.mark.parametrize("fields", KINDS)
@pytest.mark.parametrize("full", [False, True])
def test_empty_and_single_known_fields_keep_their_previous_meaning(fields, full):
    query = "&".join(name + "=value" for name in sorted(fields)) if full else ""
    ensure_unique_fleet_query(request(query), fields)
