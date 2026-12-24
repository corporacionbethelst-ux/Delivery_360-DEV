"""505 matching profiles, NULL legacy fields, joined flags and one read-only statement."""

from datetime import datetime
import pytest
from sqlalchemy import event, update, text
from app.models.user import User, UserRole
from app.models.rider import Rider, RiderStatus
from app.models.vehicle import Vehicle
from app.core.security import create_access_token
from app.services.rider_directory import directory
from tests.test_delivery_financial_postgresql import payment_db  # noqa:F401


@pytest.fixture
async def directory_db(payment_db):
    c, s, ids = payment_db
    async with s() as db:
        users = [
            User(
                email=f"d290-{i}@directory.test",
                hashed_password="unused",
                first_name="D290FIX",
                last_name=str(i).zfill(4),
                role=UserRole.REPARTIDOR,
                is_active=i % 2 == 0,
            )
            for i in range(505)
        ]
        db.add_all(users)
        await db.flush()
        states = list(RiderStatus)
        rows = [
            Rider(
                user_id=u.id,
                status=states[i % 5],
                is_online=i % 2 == 0,
                created_at=datetime(2026, 1, 1),
            )
            for i, u in enumerate(users)
        ]
        db.add_all(rows)
        await db.flush()
        ids["directory_riders"] = [r.id for r in rows]
        ids["directory_users"] = [u.id for u in users]
        await db.commit()
    return c, s, ids


def headers(ids, actor="staff"):
    return {"Authorization": "Bearer " + create_access_token(ids[actor])}


@pytest.mark.asyncio
async def test_complete_totals_and_all505_rows_without_duplicates(directory_db):
    c, _, ids = directory_db
    seen = []
    cursor = None
    while True:
        params = {"search": "D290FIX", "limit": 100}
        if cursor:
            params["cursor"] = cursor
        r = c.get("/api/v1/riders/directory", params=params, headers=headers(ids))
        assert r.status_code == 200, r.text
        d = r.json()
        assert (
            d["counts"]["total"] == 505
            and [
                d["counts"][k]
                for k in ["active", "pending", "inactive", "busy", "suspended"]
            ]
            == [101] * 5
        )
        assert d["counts"]["online"] == d["counts"]["accounts_active"] == 253
        assert d["counts"]["status_unknown"] == d["counts"]["undated"] == 0
        assert (
            r.headers["cache-control"] == "private, no-store"
            and "authorization" in r.headers["vary"].lower()
        )
        seen += [v["id"] for v in d["items"]]
        cursor = d["next_cursor"]
        for v in d["items"]:
            assert set(v) == {
                "id",
                "full_name",
                "status",
                "is_online",
                "account_active",
                "order_linked",
                "company_linked",
                "undated",
            }
        if not cursor:
            break
    assert len(seen) == len(set(seen)) == 505 and seen == sorted(seen)


@pytest.mark.asyncio
async def test_one_statement_and_readonly_transaction(directory_db):
    _, s, _ = directory_db
    async with s() as db:
        await db.execute(text("SET TRANSACTION READ ONLY"))
        conn = await db.connection()
        statements = []

        def observe(conn, cursor, sql, params, context, many):
            statements.append(sql)

        event.listen(conn.sync_connection, "before_cursor_execute", observe)
        try:
            r = await directory(db, search="D290FIX", limit=7)
        finally:
            event.remove(conn.sync_connection, "before_cursor_execute", observe)
        assert (
            len(statements) == 1
            and r.counts.total == 505
            and len(r.items) == 7
            and not db.new
            and not db.dirty
            and not db.deleted
        )
        await db.rollback()


@pytest.mark.asyncio
async def test_null_fields_remain_visible_and_undated_rows_sort_last(directory_db):
    _, s, ids = directory_db
    id = ids["directory_riders"][0]
    async with s() as db:
        await db.execute(
            update(Rider)
            .where(Rider.id == id)
            .values(status=None, is_online=None, created_at=None)
        )
        await db.execute(
            update(User)
            .where(User.id == ids["directory_users"][0])
            .values(is_active=None)
        )
        await db.commit()
    seen = []
    key = None
    while True:
        async with s() as db:
            r = await directory(db, search="D290FIX", limit=100, cursor=key)
        assert (
            r.counts.total == 505
            and r.counts.status_unknown
            == r.counts.online_unknown
            == r.counts.accounts_unknown
            == r.counts.undated
            == 1
        )
        seen += r.items
        key = r.next_cursor
        if not key:
            break
    assert (
        len(seen) == 505
        and seen[-1].id == id
        and seen[-1].status is seen[-1].is_online is seen[-1].account_active is None
        and seen[-1].undated
    )


@pytest.mark.asyncio
async def test_literal_search_filters_and_empty_selection(directory_db):
    _, s, ids = directory_db
    async with s() as db:
        await db.execute(
            update(User)
            .where(User.id == ids["directory_users"][0])
            .values(last_name="literal %_!")
        )
        await db.commit()
    async with s() as db:
        assert (await directory(db, search="%_!")).counts.total == 1
        assert (await directory(db, search="D290FIX", online=False)).counts.total == 252
        assert (
            await directory(db, search="D290FIX", account_active=True)
        ).counts.total == 253
        assert (
            await directory(db, search="D290FIX", status="ACTIVO")
        ).counts.total == 101
        r = await directory(db, search="does not exist")
        assert r.counts.total == 0 and r.items == [] and r.next_cursor is None


@pytest.mark.asyncio
async def test_flags_are_recorded_links_not_eligibility(directory_db):
    _, s, ids = directory_db
    async with s() as db:
        v = Vehicle(
            plate="D290LINK",
            type="MOTO",
            status="MANTENIMIENTO",
            model="Test",
            color="Blue",
            year=2026,
        )
        db.add(v)
        await db.flush()
        await db.execute(
            update(Rider)
            .where(Rider.id == ids["directory_riders"][0])
            .values(
                assigned_vehicle_id=v.id,
                vehicle_ownership_type="EMPRESA",
                current_order_id=ids["order"],
            )
        )
        await db.execute(
            update(Rider)
            .where(Rider.id == ids["directory_riders"][1])
            .values(assigned_vehicle_id=v.id, vehicle_ownership_type=None)
        )
        await db.commit()
    async with s() as db:
        r = await directory(db, search="D290FIX", limit=100)
    assert r.counts.company_linked == r.counts.order_linked == 1


@pytest.mark.asyncio
async def test_permissions_strict_queries_binding_and_legacy_list(directory_db):
    c, s, ids = directory_db
    h = headers(ids)
    assert (
        c.get("/api/v1/riders/directory", headers=headers(ids, "owner")).status_code
        == 403
    )
    for params in [
        {"status": "BAD"},
        {"online": "invalid"},
        {"limit": 101},
        {"cursor": "bad"},
        {"search": "x" * 101},
    ]:
        assert (
            c.get("/api/v1/riders/directory", params=params, headers=h).status_code
            == 422
        )
    one = c.get(
        "/api/v1/riders/directory", params={"search": "D290FIX", "limit": 1}, headers=h
    ).json()
    assert (
        c.get(
            "/api/v1/riders/directory",
            params={"search": "other", "cursor": one["next_cursor"]},
            headers=h,
        ).status_code
        == 422
    )
    async with s() as db:
        await db.execute(
            update(User).where(User.id == ids["staff"]).values(role=UserRole.GERENTE)
        )
        await db.commit()
    assert c.get("/api/v1/riders/directory", headers=h).status_code == 200
    legacy = c.get("/api/v1/riders", headers=h)
    assert (
        legacy.status_code == 200
        and isinstance(legacy.json(), list)
        and len(legacy.json()) == 506
    )


@pytest.mark.asyncio
async def test_following_page_observes_a_new_snapshot(directory_db):
    _, s, ids = directory_db
    async with s() as db:
        first = await directory(db, search="D290FIX", limit=1)
    async with s() as db:
        await db.execute(
            update(Rider)
            .where(Rider.id == ids["directory_riders"][0])
            .values(is_online=False)
        )
        await db.commit()
    async with s() as db:
        second = await directory(
            db, search="D290FIX", limit=1, cursor=first.next_cursor
        )
    assert (
        first.counts.online == 253
        and second.counts.online == 252
        and second.counts.total == 505
    )
