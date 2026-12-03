"""Actual PostgreSQL: stable order ties, coherent count/rows, prices and scope."""

from datetime import datetime
from uuid import UUID, uuid4
import pytest
from sqlalchemy import select, update, func, insert
from tests.test_delivery_financial_postgresql import payment_db  # noqa: F401
from app.core.security import create_access_token
from app.models.order import Order, OrderStatus
from app.models.delivery import Delivery
from app.models.financial import Financial
from app.models.rider import Rider, RiderStatus
from app.models.user import User, UserRole
from app.services import order_pricing


@pytest.fixture
async def catalog(payment_db):
    client, sessions, ids = payment_db
    async with sessions() as db:
        for i in range(1, 26):
            order = Order(
                id=UUID(int=i),
                customer_name="Catalog " + str(i),
                customer_phone="123",
                pickup_address="A",
                delivery_address="B",
                status=OrderStatus.PENDIENTE if i % 2 else OrderStatus.ASIGNADO,
                assigned_rider_id=None if i % 2 else ids["rider"],
                created_at=datetime(2026, 11, 1),
            )
            if i == 1:
                order_pricing.apply(
                    order,
                    order_pricing.calculate(
                        [{"quantity": "3", "unit_price": "0.10"}], None, "0.01", None
                    ),
                )
            db.add(order)
        await db.flush()
        await db.execute(
            update(Order)
            .where(Order.id == UUID(int=2))
            .values(customer_name="Cliente %_!\\ literal")
        )
        await db.execute(
            update(Order)
            .where(Order.id == UUID(int=3))
            .values(external_id="REF-EXPORT-143")
        )
        # Keep the existing linked row last regardless of its UUID.
        await db.execute(
            update(Order).where(Order.id == ids["order"]).values(created_at=None)
        )
        await db.commit()
    return client, sessions, ids


def get(client, ids, params=None, actor="staff", legacy=False):
    return client.get(
        "/api/v1/orders" + ("" if legacy else "/page"),
        params=params or {},
        headers={"Authorization": "Bearer " + create_access_token(ids[actor])},
    )


async def test_tied_pages_null_dates_and_out_of_range_preserve_count(catalog):
    client, _, ids = catalog
    a = get(client, ids, {"limit": 20}).json()
    b = get(client, ids, {"limit": 20, "offset": 20}).json()
    assert (
        a["total"] == b["total"] == 26
        and len(a["items"]) == 20
        and len(b["items"]) == 6
    )
    sequence = [r["id"] for r in a["items"] + b["items"]]
    assert sequence == [str(UUID(int=i)) for i in range(25, 0, -1)] + [
        str(ids["order"])
    ]
    assert get(client, ids, {"limit": 20}).json() == a
    assert get(client, ids, {"offset": 100}).json() == dict(
        items=[], total=26, limit=20, offset=100
    )
    empty = get(client, ids, {"status": "CANCELADO"}).json()
    assert empty == dict(items=[], total=0, limit=20, offset=0)


@pytest.mark.parametrize(
    "params",
    [
        {"unassigned": "true"},
        {"unassigned": "false"},
        {"status": "ASIGNADO"},
        {"status": "PENDIENTE", "unassigned": "true"},
        {"status": "EN_RUTA"},
        {"status": "CANCELADO"},
    ],
)
async def test_count_and_rows_share_all_filters(catalog, params):
    client, _, ids = catalog
    response = get(client, ids, {**params, "limit": 200})
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == len(data["items"])
    for row in data["items"]:
        if "status" in params:
            assert row["status"] == params["status"]
        if "unassigned" in params:
            assert (row["assigned_rider_id"] is None) == (
                params["unassigned"] == "true"
            )
    if params.get("unassigned") == "true":
        assert data["total"] == 13
    if params.get("unassigned") == "false":
        assert data["total"] == 13


async def test_price_and_linked_delivery_are_not_reconstructed(catalog):
    client, sessions, ids = catalog
    data = get(client, ids, {"limit": 200}).json()
    rows = {r["id"]: r for r in data["items"]}
    price = rows[str(UUID(int=1))]["pricing"]
    assert (
        price["total"] == "0.31"
        and price["subtotal"] == "0.30"
        and price["delivery_fee"] == "0.01"
        and price["revision"] == 1
    )
    assert rows[str(UUID(int=2))]["pricing"] is None
    linked = rows[str(ids["order"])]
    assert (
        linked["delivery"]["id"] == str(ids["delivery"])
        and linked["delivery"]["order_id"] == linked["id"]
    )
    assert linked["assigned_rider"]["id"] == str(ids["rider"])
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(Financial)) == 1
        assert await db.scalar(select(func.count()).select_from(Delivery)) == 1


async def test_rider_filter_keeps_contradictory_delivery_evidence(catalog):
    client, sessions, ids = catalog
    async with sessions() as db:
        other_user = User(
            email="other@order-page.test",
            hashed_password="unused",
            first_name="Other",
            last_name="Rider",
            role=UserRole.REPARTIDOR,
            is_active=True,
        )
        db.add(other_user)
        await db.flush()
        other_rider = Rider(user_id=other_user.id, status=RiderStatus.ACTIVO)
        db.add(other_rider)
        await db.flush()
        other_id = other_rider.id
        await db.execute(
            update(Delivery)
            .where(Delivery.id == ids["delivery"])
            .values(rider_id=other_id)
        )
        await db.commit()
    data = get(client, ids, {"rider_id": str(ids["rider"]), "limit": 200}).json()
    assert data["total"] == 13 and all(
        r["assigned_rider_id"] == str(ids["rider"]) for r in data["items"]
    )
    linked = next(r for r in data["items"] if r["id"] == str(ids["order"]))
    assert linked["delivery"]["rider_id"] == str(other_id) and linked[
        "assigned_rider_id"
    ] == str(ids["rider"])
    assert get(client, ids, {"rider_id": str(other_id)}).json()["total"] == 0
    assert get(client, ids, {"rider_id": str(uuid4())}).json()["total"] == 0


async def test_legacy_list_has_same_stable_order_and_owner_scope(catalog):
    client, _, ids = catalog
    page = get(client, ids, {"limit": 200}).json()["items"]
    legacy = get(client, ids, {"limit": 200}, legacy=True)
    assert legacy.status_code == 200 and legacy.json() == page
    own = get(client, ids, {"limit": 200}, actor="owner", legacy=True)
    assert (
        own.status_code == 200
        and len(own.json()) == 13
        and all(r["assigned_rider_id"] == str(ids["rider"]) for r in own.json())
    )
    assert get(client, ids, actor="owner").status_code == 403


async def test_server_page_can_reach_beyond_the_legacy_client_cap(catalog):
    client, sessions, ids = catalog
    async with sessions() as db:
        await db.execute(
            insert(Order),
            [
                dict(
                    id=UUID(int=i),
                    customer_name="Large catalog",
                    customer_phone="123",
                    pickup_address="A",
                    delivery_address="B",
                    status=OrderStatus.PENDIENTE,
                    created_at=datetime(2026, 11, 2),
                )
                for i in range(1000, 2001)
            ],
        )
        await db.commit()
    response = get(client, ids, {"limit": 200, "offset": 1000})
    assert response.status_code == 200
    data = response.json()
    assert (
        data["total"] == 1027
        and len(data["items"]) == 27
        and data["offset"] == 1000
        and data["limit"] == 200
    )
    assert data["items"][0]["id"] == str(UUID(int=1000)) and data["items"][-1][
        "id"
    ] == str(ids["order"])
    assert get(client, ids, {"offset": 1027}).json() == dict(
        items=[], total=1027, limit=20, offset=1027
    )


@pytest.mark.parametrize(
    "term,expected",
    [
        ("%", [2]),
        ("_", [2]),
        ("!", [2]),
        ("\\", [2]),
        ("REF-export-143", [3]),
        (str(UUID(int=25)), [25]),
        ("'; DROP TABLE orders; --", []),
    ],
)
async def test_search_is_literal_and_shared_by_page_and_export(catalog, term, expected):
    client, _, ids = catalog
    page = get(client, ids, {"search": term, "limit": 200})
    assert page.status_code == 200
    response = client.get(
        "/api/v1/orders/export-snapshot",
        params={"search": term},
        headers={"Authorization": "Bearer " + create_access_token(ids["staff"])},
    )
    assert response.status_code == 200
    a, b = page.json(), response.json()
    assert a["items"] == b["items"] and a["total"] == b["total"] == len(expected)
    assert {r["id"] for r in a["items"]} == {str(UUID(int=i)) for i in expected}
    assert (
        b["scope"] == "complete_filtered_query"
        and b["offset"] == 0
        and b["limit"] == 1000
    )


async def test_rider_name_search_and_combined_filters_use_canonical_assigned_user(
    catalog,
):
    client, _, ids = catalog
    a = get(client, ids, {"search": "Owner Test", "limit": 200}).json()
    assert a["total"] == 13
    b = get(
        client,
        ids,
        {
            "search": "Catalog 1",
            "status": "PENDIENTE",
            "unassigned": "true",
            "limit": 200,
        },
    ).json()
    assert b["total"] == 6 and all(
        r["status"] == "PENDIENTE" and r["assigned_rider_id"] is None
        for r in b["items"]
    )


async def test_complete_export_accepts_exact_cap_and_refuses_overflow_without_partial_rows(
    catalog,
):
    client, sessions, ids = catalog
    async with sessions() as db:
        await db.execute(
            insert(Order),
            [
                dict(
                    id=UUID(int=i),
                    customer_name="Bulk export",
                    customer_phone="123",
                    pickup_address="A",
                    delivery_address="B",
                    status=OrderStatus.PENDIENTE,
                )
                for i in range(1000, 1974)
            ],
        )
        await db.commit()

    def export(params=None):
        return client.get(
            "/api/v1/orders/export-snapshot",
            params=params or {},
            headers={"Authorization": "Bearer " + create_access_token(ids["staff"])},
        )

    response = export()
    assert response.status_code == 200
    data = response.json()
    assert (
        data["total"] == len(data["items"]) == 1000
        and data["scope"] == "complete_filtered_query"
    )
    exact = next(r for r in data["items"] if r["id"] == str(UUID(int=1)))
    assert exact["pricing"]["total"] == "0.31"
    async with sessions() as db:
        db.add(
            Order(
                customer_name="Overflow",
                customer_phone="123",
                pickup_address="A",
                delivery_address="B",
                status=OrderStatus.PENDIENTE,
            )
        )
        await db.commit()
    response = export()
    assert response.status_code == 409 and "items" not in response.json()
    filtered = export({"search": "REF-EXPORT-143"})
    assert filtered.status_code == 200 and filtered.json()["total"] == 1


async def test_owned_page_real_postgresql_filters_rows_and_count(catalog):
    client, _, ids = catalog
    headers = {"Authorization": "Bearer " + create_access_token(ids["owner"])}
    first = client.get("/api/v1/orders/my/page?limit=5", headers=headers)
    assert first.status_code == 200
    data = first.json()
    assert data["total"] == 13 and len(data["items"]) == 5
    assert data["owner_rider_id"] == str(ids["rider"])
    assert all(row["assigned_rider_id"] == str(ids["rider"]) for row in data["items"])
    last = client.get(
        "/api/v1/orders/my/page?limit=5&offset=10", headers=headers
    ).json()
    assert last["total"] == 13 and len(last["items"]) == 3
    assert last["items"][-1]["id"] == str(ids["order"])
    assert not {x["id"] for x in data["items"]} & {x["id"] for x in last["items"]}
    empty = client.get("/api/v1/orders/my/page?offset=600", headers=headers).json()
    assert empty["total"] == 13 and empty["items"] == []
    filtered = client.get(
        "/api/v1/orders/my/page?status=ASIGNADO&search=Catalog", headers=headers
    ).json()
    assert filtered["total"] == 11
    foreign = client.get(
        "/api/v1/orders/my/page?search=" + str(UUID(int=1)), headers=headers
    ).json()
    assert foreign["total"] == 0 and foreign["items"] == []
    assert client.get("/api/v1/orders/page", headers=headers).status_code == 403


async def test_owned_page_other_rider_and_missing_profile_are_isolated(catalog):
    client, sessions, ids = catalog
    async with sessions() as db:
        other = User(
            email="other-rider149@test.local",
            hashed_password="unused",
            first_name="Other",
            last_name="Rider",
            role=UserRole.REPARTIDOR,
            is_active=True,
        )
        missing = User(
            email="missing-rider149@test.local",
            hashed_password="unused",
            first_name="Missing",
            last_name="Profile",
            role=UserRole.REPARTIDOR,
            is_active=True,
        )
        db.add_all([other, missing])
        await db.flush()
        profile = Rider(user_id=other.id, status=RiderStatus.ACTIVO)
        db.add(profile)
        await db.flush()
        await db.execute(
            update(Order)
            .where(Order.id == UUID(int=2))
            .values(assigned_rider_id=profile.id)
        )
        await db.commit()
    headers = {"Authorization": "Bearer " + create_access_token(other.id)}
    own = client.get("/api/v1/orders/my/page", headers=headers).json()
    assert own["total"] == 1 and own["items"][0]["id"] == str(UUID(int=2))
    assert own["owner_rider_id"] == str(profile.id)
    assert (
        client.get(
            "/api/v1/orders/my/page?rider_id=" + str(ids["rider"]), headers=headers
        ).status_code
        == 422
    )
    absent = {"Authorization": "Bearer " + create_access_token(missing.id)}
    assert client.get("/api/v1/orders/my/page", headers=absent).status_code == 403


async def test_owned_page_exceeds_previous_500_row_window_with_exact_money(catalog):
    client, sessions, ids = catalog
    async with sessions() as db:
        for i in range(505):
            order = Order(
                customer_name="Rider149 " + str(i),
                customer_phone="123",
                pickup_address="A",
                delivery_address="B",
                status=OrderStatus.ASIGNADO,
                assigned_rider_id=ids["rider"],
                created_at=datetime(2026, 11, 2),
            )
            order_pricing.apply(
                order,
                order_pricing.calculate(
                    [{"quantity": "3", "unit_price": "0.10"}], None, "0.01", None
                ),
            )
            db.add(order)
        await db.commit()
    headers = {"Authorization": "Bearer " + create_access_token(ids["owner"])}
    response = client.get(
        "/api/v1/orders/my/page?search=Rider149&limit=20&offset=500", headers=headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 505 and len(data["items"]) == 5
    assert all(
        row["assigned_rider_id"] == str(ids["rider"])
        and row["pricing"]["total"] == "0.31"
        for row in data["items"]
    )
