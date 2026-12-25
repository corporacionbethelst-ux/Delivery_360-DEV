"""Real zone pagination above500, coherent original metrics and legacy compatibility."""

from types import SimpleNamespace
import pytest
from sqlalchemy import select, text, event, update
from app.models.zone import Zone
from app.models.rider import Rider
from app.models.user import User, UserRole
from app.core.security import create_access_token
from app.services.zone_directory import directory
from app.api.v1 import zones as api
from tests.test_delivery_financial_postgresql import payment_db  # noqa:F401


@pytest.fixture
async def zone_directory_db(payment_db):
    c, s, ids = payment_db
    async with s() as db:
        rows = [
            Zone(
                name=f"Zone293-{i:04d}",
                code=f"Z293-{i:04d}",
                is_active=i % 2 == 0,
                is_priority=i % 3 == 0,
                center_lat=10 if i % 5 == 0 else None,
                center_lng=-66 if i % 5 == 0 else None,
            )
            for i in range(507)
        ]
        db.add_all(rows)
        await db.flush()
        ids["zones"] = [r.id for r in rows]
        await db.commit()
    return c, s, ids


def headers(ids, actor="staff"):
    return {"Authorization": "Bearer " + create_access_token(ids[actor])}


@pytest.mark.asyncio
async def test_all507zones_are_reachable_with_full_counts(zone_directory_db):
    c, _, ids = zone_directory_db
    seen = []
    for offset in range(0, 507, 100):
        r = c.get(
            "/api/v1/zones/directory",
            params=dict(search="Zone293-", limit=100, offset=offset),
            headers=headers(ids),
        )
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["counts"] == dict(
            total=507, active=254, inactive=253, priority=169, with_center=102
        )
        assert (
            d["offset"] == offset
            and d["limit"] == 100
            and d["snapshot_scope"] == "single_statement_per_page"
        )
        assert d["has_more"] is (offset + len(d["items"]) < 507)
        assert r.headers["cache-control"] == "private, no-store"
        assert {v.strip().lower() for v in r.headers["vary"].split(",")} == {
            "authorization",
            "origin",
        }
        assert not any(
            k in d["items"][0]
            for k in [
                "delivery_fee_base",
                "tariff_base_usd",
                "center_lat",
                "metadata_revision",
            ]
        )
        seen += [row["id"] for row in d["items"]]
    assert len(seen) == len(set(seen)) == 507 and set(seen) == {
        str(i) for i in ids["zones"]
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["directory", "legacy"])
async def test_bounded_readonly_statements_including_all_per_zone_metrics(
    zone_directory_db, kind
):
    _, s, _ = zone_directory_db
    async with s() as db:
        await db.execute(text("SET TRANSACTION READ ONLY"))
        connection = await db.connection()
        statements = []

        def observe(conn, cursor, statement, params, context, many):
            statements.append(statement)

        event.listen(connection.sync_connection, "before_cursor_execute", observe)
        try:
            if kind == "directory":
                result = await directory(db, search="Zone293-", limit=100)
                assert result["counts"]["total"] == 507 and len(result["items"]) == 100
            else:
                result = await api.list_zones(
                    search="Zone293-",
                    active_only=False,
                    limit=100,
                    page=1,
                    db=db,
                    current_user=SimpleNamespace(role=UserRole.GERENTE),
                )
                assert len(result) == 100
        finally:
            event.remove(connection.sync_connection, "before_cursor_execute", observe)
        assert (
            len(statements) == (1 if kind == "directory" else 2)
            and not db.new
            and not db.dirty
            and not db.deleted
        )


@pytest.mark.asyncio
async def test_direct_metrics_are_distinct_from_legacy_code_name_matching(
    zone_directory_db,
):
    c, s, ids = zone_directory_db
    async with s() as db:
        first = await db.get(Zone, ids["zones"][0])
        await db.execute(
            update(Rider)
            .where(Rider.id == ids["rider"])
            .values(zone_id=first.id, operating_zone=first.code.lower())
        )
        await db.commit()
    d = c.get(
        "/api/v1/zones/directory",
        params={"search": "Zone293-0000"},
        headers=headers(ids),
    ).json()
    assert len(d["items"]) == 1
    item = d["items"][0]
    assert item["riders_count"] == item["active_orders_count"] == 1
    async with s() as db:
        zone = await db.get(Zone, ids["zones"][0])
        assert await api._zone_stats(db, zone) == (
            item["riders_count"],
            item["active_orders_count"],
        )
        await db.execute(
            update(Rider)
            .where(Rider.id == ids["rider"])
            .values(zone_id=None, operating_zone=zone.name.lower())
        )
        await db.commit()
    d = c.get(
        "/api/v1/zones/directory",
        params={"search": "Zone293-0000"},
        headers=headers(ids),
    ).json()
    assert d["items"][0]["riders_count"] == d["items"][0]["active_orders_count"] == 0
    legacy = c.get(
        "/api/v1/zones", params={"search": "Zone293-0000"}, headers=headers(ids)
    )
    assert legacy.status_code == 200
    old = legacy.json()[0]
    assert (
        old["riders_count"] == old["active_orders_count"] == 1
        and "metadata_revision" in old
        and "delivery_fee_base" in old
    )


@pytest.mark.asyncio
async def test_search_wildcards_are_literal_and_bound(zone_directory_db):
    c, s, ids = zone_directory_db
    async with s() as db:
        db.add(Zone(name="Literal%_!'", code="L293"))
        await db.commit()
    r = c.get(
        "/api/v1/zones/directory", params={"search": "%_!'"}, headers=headers(ids)
    )
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["counts"]["total"] == 1 and d["items"][0]["name"] == "Literal%_!'"


@pytest.mark.asyncio
async def test_active_and_priority_filters_are_for_the_entire_selection(
    zone_directory_db,
):
    c, _, ids = zone_directory_db
    r = c.get(
        "/api/v1/zones/directory",
        params=dict(search="Zone293-", active="false", priority="false"),
        headers=headers(ids),
    )
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["counts"] == dict(
        total=169, active=0, inactive=169, priority=0, with_center=34
    )
    assert all(not row["is_active"] and not row["is_priority"] for row in d["items"])


@pytest.mark.asyncio
async def test_past_end_page_retains_totals_and_never_claims_more(zone_directory_db):
    c, _, ids = zone_directory_db
    r = c.get(
        "/api/v1/zones/directory",
        params=dict(search="Zone293-", offset=1000),
        headers=headers(ids),
    )
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["items"] == [] and d["counts"]["total"] == 507 and not d["has_more"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "query",
    [
        "unknown=PRIVATE",
        "search=PRIVATE&search=PRIVATE",
        "%73earch=PRIVATE&search=PRIVATE",
        "limit=50&limit=50",
        "offset=0&offset=0",
    ],
)
async def test_unknown_or_repeated_names_are_rejected_privately(
    zone_directory_db, query
):
    c, _, ids = zone_directory_db
    r = c.get("/api/v1/zones/directory?" + query, headers=headers(ids))
    assert (
        r.status_code == 422
        and "PRIVATE" not in r.text
        and r.headers["cache-control"] == "private, no-store"
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role,code",
    [(UserRole.SUPERADMIN, 200), (UserRole.GERENTE, 200), (UserRole.OPERADOR, 403)],
)
async def test_directory_roles_do_not_change_legacy_operator_access(
    zone_directory_db, role, code
):
    c, s, ids = zone_directory_db
    async with s() as db:
        await db.execute(update(User).where(User.id == ids["staff"]).values(role=role))
        await db.commit()
    assert c.get("/api/v1/zones/directory", headers=headers(ids)).status_code == code
    assert (
        c.get("/api/v1/zones", params={"limit": 1}, headers=headers(ids)).status_code
        == 200
    )


@pytest.mark.asyncio
async def test_legacy_batch_preserves_unicode_python_uppercase(zone_directory_db):
    c, s, ids = zone_directory_db
    async with s() as db:
        zone = Zone(name="straße", code="UNICODE293")
        db.add(zone)
        await db.flush()
        await db.execute(
            update(Rider)
            .where(Rider.id == ids["rider"])
            .values(zone_id=None, operating_zone="STRASSE")
        )
        await db.commit()
    r = c.get("/api/v1/zones", params={"search": "straße"}, headers=headers(ids))
    assert r.status_code == 200, r.text
    d = r.json()
    assert len(d) == 1 and d[0]["riders_count"] == d[0]["active_orders_count"] == 1
