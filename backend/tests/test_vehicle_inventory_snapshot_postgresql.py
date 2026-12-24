"""Real coherent counts above500rows, strict filters, pagination and live assignment sides."""

from datetime import datetime, date, timedelta
from uuid import uuid4
import pytest
from sqlalchemy import event, update, text
from app.models.vehicle import Vehicle
from app.models.rider import Rider
from app.models.user import User, UserRole
from app.core.security import create_access_token
from app.services.vehicle_inventory import inventory
from tests.test_delivery_financial_postgresql import payment_db  # noqa:F401


@pytest.fixture
async def fleet_inventory(payment_db):
    c, s, ids = payment_db
    async with s() as db:
        rows = [
            Vehicle(
                plate="I280" + str(i).zfill(6),
                type="MOTO" if i % 2 == 0 else "AUTO",
                model="Model",
                color="Blue",
                year=2026,
                status=["ACTIVO", "MANTENIMIENTO", "BAJA"][i % 3],
                created_at=datetime(2026, 1, 1),
                insurance_expiry=date(2000, 1, 1) if i % 2 else None,
            )
            for i in range(507)
        ]
        db.add_all(rows)
        await db.flush()
        ids["vehicles"] = [v.id for v in rows]
        await db.commit()
    return c, s, ids


def headers(ids, actor="staff"):
    return {"Authorization": "Bearer " + create_access_token(ids[actor])}


@pytest.mark.asyncio
async def test_full_counts_are_not_the_first500_rows(fleet_inventory):
    c, s, ids = fleet_inventory
    r = c.get("/api/v1/vehicles/inventory?limit=100", headers=headers(ids))
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["counts"] == dict(
        total=507,
        active=169,
        maintenance=169,
        inactive=169,
        available=169,
        insurance_expired=253,
        insurance_missing=254,
    )
    assert (
        len(d["items"]) == 100
        and d["next_cursor"]
        and d["snapshot_scope"] == "single_statement_per_page"
    )
    assert r.headers["cache-control"] == "private, no-store"
    seen = []
    key = None
    while True:
        params = {"limit": 100}
        if key:
            params["cursor"] = key
        r = c.get("/api/v1/vehicles/inventory", params=params, headers=headers(ids))
        assert r.status_code == 200, r.text
        d = r.json()
        seen += [v["id"] for v in d["items"]]
        key = d["next_cursor"]
        if not key:
            break
    assert len(seen) == len(set(seen)) == 507 and seen == sorted(seen)


@pytest.mark.asyncio
async def test_readonly_uses_one_statement_for_counts_and_rows(fleet_inventory):
    _, s, _ = fleet_inventory
    async with s() as db:
        await db.execute(text("SET TRANSACTION READ ONLY"))
        connection = await db.connection()
        statements = []

        def observe(conn, cursor, statement, params, context, many):
            statements.append(statement)

        event.listen(connection.sync_connection, "before_cursor_execute", observe)
        try:
            r = await inventory(db, limit=7)
        finally:
            event.remove(connection.sync_connection, "before_cursor_execute", observe)
        assert (
            len(statements) == 1
            and r.counts.total == 507
            and len(r.items) == 7
            and not db.new
            and not db.dirty
            and not db.deleted
        )
        await db.rollback()


@pytest.mark.asyncio
async def test_filters_and_escaped_wildcards(fleet_inventory):
    _, s, ids = fleet_inventory
    async with s() as db:
        await db.execute(
            update(Vehicle)
            .where(Vehicle.id == ids["vehicles"][0])
            .values(model="Literal %_!")
        )
        await db.commit()
    async with s() as db:
        assert (await inventory(db, type="MOTO")).counts.total == 254
        assert (await inventory(db, status="BAJA")).counts.total == 169
        assert (await inventory(db, search="%_!")).counts.total == 1
        empty = await inventory(db, search="not present")
        assert (
            empty.counts.total == 0 and empty.items == [] and empty.next_cursor is None
        )


@pytest.mark.asyncio
async def test_availability_checks_both_sides_and_status(fleet_inventory):
    _, s, ids = fleet_inventory
    async with s() as db:
        await db.execute(
            update(Vehicle)
            .where(Vehicle.id == ids["vehicles"][0])
            .values(rider_id=ids["owner"])
        )
        await db.execute(
            update(Rider)
            .where(Rider.id == ids["rider"])
            .values(assigned_vehicle_id=ids["vehicles"][3])
        )
        await db.commit()
    async with s() as db:
        r = await inventory(db, available_only=True)
        assert r.counts.total == r.counts.available == 167 and all(
            v.available for v in r.items
        )


@pytest.mark.asyncio
async def test_cursor_cannot_be_reused_with_other_filters(fleet_inventory):
    c, _, ids = fleet_inventory
    h = headers(ids)
    d = c.get("/api/v1/vehicles/inventory?limit=1", headers=h).json()
    assert (
        c.get(
            "/api/v1/vehicles/inventory",
            params={"cursor": d["next_cursor"], "type": "AUTO"},
            headers=h,
        ).status_code
        == 422
    )
    for params in [
        {"type": "ALL"},
        {"status": "UNKNOWN"},
        {"limit": 101},
        {"search": "x" * 101},
        {"cursor": "bad"},
    ]:
        assert (
            c.get("/api/v1/vehicles/inventory", params=params, headers=h).status_code
            == 422
        )


@pytest.mark.asyncio
async def test_permissions_and_legacy_list_unchanged(fleet_inventory):
    c, s, ids = fleet_inventory
    assert (
        c.get("/api/v1/vehicles/inventory", headers=headers(ids, "owner")).status_code
        == 403
    )
    async with s() as db:
        await db.execute(
            update(User).where(User.id == ids["staff"]).values(role=UserRole.GERENTE)
        )
        await db.commit()
    assert c.get("/api/v1/vehicles/inventory", headers=headers(ids)).status_code == 200
    r = c.get("/api/v1/vehicles?limit=500", headers=headers(ids))
    assert r.status_code == 200 and isinstance(r.json(), list) and len(r.json()) == 500


@pytest.mark.asyncio
async def test_new_page_is_a_new_snapshot_after_mutation(fleet_inventory):
    _, s, ids = fleet_inventory
    async with s() as db:
        old = await inventory(db, limit=1)
    async with s() as db:
        await db.execute(
            update(Vehicle)
            .where(Vehicle.id == ids["vehicles"][0])
            .values(status="BAJA")
        )
        await db.commit()
    async with s() as db:
        new = await inventory(db, limit=1, cursor=old.next_cursor)
    assert (
        old.counts.active == 169
        and new.counts.active == 168
        and new.counts.total == 507
    )
