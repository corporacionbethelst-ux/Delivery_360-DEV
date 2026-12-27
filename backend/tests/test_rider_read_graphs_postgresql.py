"""Actual HTTP authentication and bounded profile/order reads on PostgreSQL."""

from datetime import date
from types import SimpleNamespace

import pytest
from sqlalchemy import select, update
from sqlalchemy.orm import joinedload

from tests.test_delivery_financial_postgresql import payment_db  # noqa: F401
from tests.test_rider_read_graphs import Statements, profile_reference, order_reference
from app.api.v1.riders import get_my_rider_profile
from app.core.security import create_access_token
from app.models.user import User, UserRole
from app.models.rider import Rider
from app.models.vehicle import Vehicle


@pytest.fixture
async def pg_read_graphs(payment_db):
    client, sessions, original = payment_db
    ids = {**original, "user": original["owner"]}
    async with sessions() as db:
        vehicle = Vehicle(
            type="MOTO",
            status="ACTIVO",
            plate="READ-GRAPH-301",
            model="Read test",
            color="Blue",
            year=2026,
            insurance_expiry=date(2027, 1, 1),
            rider_id=ids["staff"],
            notes="Private administrative metadata " * 4096,
        )
        db.add(vehicle)
        await db.flush()
        ids["vehicle"] = vehicle.id
        await db.execute(
            update(Rider)
            .where(Rider.id == ids["rider"])
            .values(assigned_vehicle_id=vehicle.id, vehicle_ownership_type="EMPRESA")
        )
        await db.commit()
    return client, sessions, ids, sessions.kw["bind"]


def headers(uid):
    return {"Authorization": "Bearer " + create_access_token(uid)}


@pytest.mark.asyncio
@pytest.mark.parametrize("assigned", [False, True])
async def test_http_profile_preserves_wire_and_has_one_business_read(
    pg_read_graphs, assigned
):
    client, sessions, ids, engine = pg_read_graphs
    if not assigned:
        async with sessions() as db:
            await db.execute(
                update(Rider)
                .where(Rider.id == ids["rider"])
                .values(assigned_vehicle_id=None, vehicle_ownership_type="PROPIO")
            )
            await db.commit()
    expected = await profile_reference(sessions, ids["user"])
    with Statements(engine) as statements:
        response = client.get("/api/v1/riders/me", headers=headers(ids["user"]))
    assert response.status_code == 200, response.text
    assert response.json() == expected
    reads = [q for q in statements if q.startswith("select ")]
    assert len(reads) == 3, reads  # Account, live rider status, complete profile.
    assert all(" from vehicles " not in q for q in reads)
    assert "vehicles_1.notes" not in reads[-1]
    assert "asewkb(" not in reads[-1]
    assert "riders.wallet_balance" not in reads[-1]
    assert all(q.startswith("select ") for q in statements)


@pytest.mark.asyncio
@pytest.mark.parametrize("actor", ["owner", "staff"])
@pytest.mark.parametrize("legacy", [False, True])
async def test_http_orders_keep_owner_finance_and_bounded_reads(
    pg_read_graphs, actor, legacy
):
    client, sessions, ids, engine = pg_read_graphs
    rid = ids["rider"] if actor == "owner" else None
    expected = await order_reference(sessions, rid)
    path = "/api/v1/orders"
    if not legacy:
        path += "/my/page" if actor == "owner" else "/page"
    with Statements(engine) as statements:
        response = client.get(path, headers=headers(ids[actor]))
    assert response.status_code == 200, response.text
    result = response.json()
    assert (result if legacy else result["items"]) == expected
    if not legacy:
        assert result["total"] == len(expected)
        if actor == "owner":
            assert result["owner_rider_id"] == str(ids["rider"])
    reads = [q for q in statements if q.startswith(("select ", "with "))]
    assert len(reads) == (4 if actor == "owner" else 2), reads
    assert all(" from vehicles " not in q for q in reads)
    assert "hashed_password" not in reads[-1] and "reset_token" not in reads[-1]
    assert all(q.startswith(("select ", "with ")) for q in statements)


@pytest.mark.asyncio
async def test_committed_profile_and_vehicle_changes_refresh_existing_entities(
    pg_read_graphs,
):
    _, sessions, ids, engine = pg_read_graphs
    actor = SimpleNamespace(id=ids["user"], role=UserRole.REPARTIDOR)
    async with sessions() as reader:
        stale = await reader.scalar(
            select(Rider)
            .options(joinedload(Rider.user), joinedload(Rider.assigned_vehicle))
            .where(Rider.id == ids["rider"])
        )
        old = await get_my_rider_profile(reader, actor)
        await reader.commit()
        async with sessions() as writer:
            await writer.execute(
                update(User)
                .where(User.id == ids["user"])
                .values(first_name="Committed", phone="+584129999999")
            )
            await writer.execute(
                update(Vehicle)
                .where(Vehicle.id == ids["vehicle"])
                .values(color="Red", status="MANTENIMIENTO")
            )
            await writer.commit()
        assert stale.user.first_name != "Committed"
        assert stale.assigned_vehicle.color == "Blue"
        expected = await profile_reference(sessions, ids["user"])
        with Statements(engine) as statements:
            result = await get_my_rider_profile(reader, actor)
        assert result == expected and len(statements) == 1
        assert result["profile_revision"] != old["profile_revision"]
        assert (
            result["assigned_vehicle"]["revision"]
            != old["assigned_vehicle"]["revision"]
        )
        assert result["assignment_revision"] == old["assignment_revision"]
        assert not reader.dirty
