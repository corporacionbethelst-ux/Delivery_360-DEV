"""Real authenticated HTTP rejection, private errors and unchanged valid snapshots."""

import pytest
from unittest.mock import AsyncMock
import importlib
from sqlalchemy import update
from app.models.user import User, UserRole
from app.core.security import create_access_token
from app.core.fleet_query import FLEET_QUERY_ERROR
from tests.test_delivery_financial_postgresql import payment_db  # noqa:F401

ROUTES = ["/api/v1/vehicles/inventory", "/api/v1/riders/directory"]


def headers(ids, actor="staff"):
    return {"Authorization": "Bearer " + create_access_token(ids[actor])}


def private_failure(r):
    assert r.status_code == 422, r.text
    assert r.json() == {"detail": FLEET_QUERY_ERROR}
    assert r.headers["cache-control"] == "private, no-store"
    assert {token.strip().lower() for token in r.headers["vary"].split(",")} == {
        "authorization",
        "origin",
    }
    assert "PRIVATE" not in r.text


@pytest.mark.asyncio
@pytest.mark.parametrize("route", ROUTES)
async def test_unknown_fields_fail_before_reading_a_snapshot(
    payment_db, route, monkeypatch
):
    c, _, ids = payment_db
    module = importlib.import_module(
        "app.api.v1.vehicles" if route.endswith("inventory") else "app.api.v1.riders"
    )
    name = "read_inventory" if route.endswith("inventory") else "read_rider_directory"
    snapshot = AsyncMock(side_effect=AssertionError("Snapshot must not run"))
    monkeypatch.setattr(module, name, snapshot)
    private_failure(
        c.get(route, params={"serach": "PRIVATE-QUERY"}, headers=headers(ids))
    )

    snapshot.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("route", ROUTES)
async def test_duplicate_single_value_fields_are_not_last_value_wins(payment_db, route):
    c, _, ids = payment_db
    private_failure(
        c.get(route + "?search=PRIVATE-FIRST&search=PRIVATE-LAST", headers=headers(ids))
    )
    private_failure(c.get(route + "?limit=1&limit=1", headers=headers(ids)))


@pytest.mark.asyncio
@pytest.mark.parametrize("route", ROUTES)
async def test_encoded_repeated_names_are_also_rejected(payment_db, route):
    c, _, ids = payment_db
    private_failure(
        c.get(route + "?search=PRIVATE&%73earch=PRIVATE", headers=headers(ids))
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("route", ROUTES)
async def test_bad_query_does_not_bypass_role_authorization(payment_db, route):
    c, _, ids = payment_db
    r = c.get(route, params={"unknown": "PRIVATE"}, headers=headers(ids, "owner"))
    assert r.status_code == 403
    assert "PRIVATE" not in r.text


@pytest.mark.asyncio
@pytest.mark.parametrize("route", ROUTES)
async def test_valid_single_filters_work_for_both_management_roles(payment_db, route):
    c, s, ids = payment_db
    params = {"search": "D292-NO-MATCH", "limit": 50}
    one = c.get(route, params=params, headers=headers(ids))
    assert one.status_code == 200, one.text
    data = one.json()
    assert (
        data["counts"]["total"] == 0
        and data["items"] == []
        and data["next_cursor"] is None
    )
    assert (
        data["filters"]["search_applied"] is True
        and data["snapshot_scope"] == "single_statement_per_page"
    )
    async with s() as db:
        await db.execute(
            update(User).where(User.id == ids["staff"]).values(role=UserRole.GERENTE)
        )
        await db.commit()
    two = c.get(route, params=params, headers=headers(ids))
    assert two.status_code == 200, two.text
    assert two.json()["counts"] == data["counts"]
