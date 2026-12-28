"""Real HTTP owner history and PostgreSQL projection/snapshot regression."""

from datetime import datetime, timedelta
import pytest
from app.models.order import Order, OrderStatus
from app.models.delivery import Delivery, DeliveryStatus
from tests.test_rider_read_graphs_postgresql import (
    pg_read_graphs,
    headers,
)  # noqa: F401
from tests.test_delivery_financial_postgresql import payment_db  # noqa: F401
from tests.test_rider_read_graphs import Statements


@pytest.mark.asyncio
async def test_http_history_is_real_owner_scoped_and_sorted_by_completion(
    pg_read_graphs,
):
    client, sessions, ids, engine = pg_read_graphs
    async with sessions() as db:
        for n in range(13):
            order = Order(
                customer_name=f"History {n}",
                customer_phone="123",
                pickup_address="A",
                delivery_address="B",
                assigned_rider_id=ids["rider"],
                status=OrderStatus.ENTREGADO,
            )
            db.add(order)
            await db.flush()
            db.add(
                Delivery(
                    order_id=order.id,
                    rider_id=ids["rider"],
                    status=DeliveryStatus.COMPLETADA,
                    created_at=datetime(2026, 12, 1) - timedelta(days=n),
                    completed_at=(
                        datetime(2026, 10, 1) + timedelta(hours=n) if n < 12 else None
                    ),
                )
            )
        db.add(
            Order(
                customer_name="No delivery",
                customer_phone="123",
                pickup_address="A",
                delivery_address="B",
                assigned_rider_id=ids["rider"],
                status=OrderStatus.ENTREGADO,
            )
        )
        await db.commit()
    with Statements(engine) as statements:
        response = client.get(
            "/api/v1/deliveries/my/completed?limit=10&offset=0",
            headers=headers(ids["owner"]),
        )
    assert response.status_code == 200, response.text
    data = response.json()
    assert (
        data["total"] == 13 and data["undated_count"] == 1 and len(data["items"]) == 10
    )
    assert data["items"][0]["customer_name"] == "History 11"
    assert all(row["rider_id"] == str(ids["rider"]) for row in data["items"])
    assert len([s for s in statements if "rider_completed_totals" in s]) == 1
    last = client.get(
        "/api/v1/deliveries/my/completed?limit=10&offset=10",
        headers=headers(ids["owner"]),
    ).json()
    assert (
        last["total"] == 13
        and len(last["items"]) == 3
        and last["items"][-1]["completed_at"] is None
    )
    assert (
        client.get(
            "/api/v1/deliveries/my/completed", headers=headers(ids["staff"])
        ).status_code
        == 403
    )
    assert client.get("/api/v1/deliveries/my/completed").status_code == 401


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "query",
    [
        "rider_id=x",
        "limit=0",
        "limit=51",
        "offset=-1",
        "limit=10&limit=5",
        "offset=0&offset=10",
    ],
)
async def test_http_history_rejects_unsupported_or_invalid_queries(
    pg_read_graphs, query
):
    client, _, ids, _ = pg_read_graphs
    response = client.get(
        "/api/v1/deliveries/my/completed?" + query, headers=headers(ids["owner"])
    )
    assert response.status_code == 422, response.text
