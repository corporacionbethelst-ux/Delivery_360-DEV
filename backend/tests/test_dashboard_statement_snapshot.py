"""A real intervening commit must not split totals, series and previews."""

from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select, text, update

from app.models.delivery import Delivery, DeliveryStatus
from app.models.order import Order, OrderStatus
from app.models.rider import Rider, RiderStatus
from app.models.user import User
from app.services.dashboard_service import DashboardService
from tests.test_operational_dashboard import (
    CLOCK,
    NOW,
    dashboard_db,  # noqa: F401
    delivery,
    order,
)
from tests.test_wallet_postgresql import pg_wallets  # noqa: F401


class CommitAfterRead:
    """Commit on another connection after the first SQL result is buffered.

    The former implementation then read series/previews from a newer snapshot.
    This deterministic boundary avoids timing-sensitive sleeps or SQL mocking.
    """

    def __init__(self, db, commit):
        self.db, self.commit = db, commit
        self.reads = 0

    async def execute(self, statement):
        result = await self.db.execute(statement)
        self.reads += 1
        if self.reads == 1:
            await self.commit()
        return result


@pytest.mark.parametrize("operator", [False, True])
@pytest.mark.parametrize("days", [1, 7, 31])
@pytest.mark.parametrize("change", ["insert", "complete"])
@pytest.mark.asyncio
async def test_intervening_commit_cannot_mix_snapshot_cohorts(
    dashboard_db, operator, days, change
):
    _, sessions, ids = dashboard_db
    async with sessions() as db:
        parent = order(status=OrderStatus.PENDIENTE)
        db.add(parent)
        await db.flush()
        active = Delivery(
            order_id=parent.id,
            rider_id=ids["rider"],
            status=DeliveryStatus.INICIADA,
            started_at=CLOCK - timedelta(hours=1),
        )
        db.add(active)
        await db.execute(
            update(Rider)
            .where(Rider.id == ids["rider"])
            .values(
                status=RiderStatus.ACTIVO,
                is_online=True,
                last_lat=10,
                last_lng=-66,
                last_location_at=CLOCK,
            )
        )
        await db.commit()
        parent_id, delivery_id = parent.id, active.id

    async def writer():
        async with sessions() as db:
            if change == "insert":
                await delivery(
                    db,
                    ids["rider"],
                    completed=CLOCK - timedelta(minutes=1),
                    started=CLOCK - timedelta(minutes=11),
                    sla=True,
                )
            else:
                await db.execute(
                    update(Order)
                    .where(Order.id == parent_id)
                    .values(
                        status=OrderStatus.ENTREGADO,
                    )
                )
                await db.execute(
                    update(Delivery)
                    .where(Delivery.id == delivery_id)
                    .values(
                        status=DeliveryStatus.COMPLETADA,
                        completed_at=CLOCK - timedelta(minutes=1),
                        sla_compliant=True,
                    )
                )
            await db.execute(
                update(Rider)
                .where(Rider.id == ids["rider"])
                .values(
                    status=RiderStatus.OCUPADO,
                    last_lat=11,
                    last_lng=-67,
                )
            )
            await db.commit()

    async with sessions() as db:
        observer = CommitAfterRead(db, writer)
        before = await DashboardService(observer).snapshot(
            days, operator=operator, now=NOW
        )
        # These assertions fail on the old implementation even without counting SQL.
        assert (
            before.summary.orders_created
            == sum(p.orders_created for p in before.series)
            == 1
        )
        assert (
            before.summary.completed_deliveries
            == sum(p.completed_deliveries for p in before.series)
            == 0
        )
        assert before.summary.available_riders == 1
        assert before.summary.active_deliveries == 1
        if operator:
            assert [p.id for p in before.pending_orders] == [parent_id]
            assert before.pending_orders[0].status == "PENDIENTE"
            assert [(p.lat, p.lng) for p in before.riders_online] == [(10, -66)]
        else:
            assert before.pending_orders == before.riders_online == []
        assert observer.reads == 1
        # A second explicit consultation sees the committed update at READ COMMITTED.
        after = await DashboardService(db).snapshot(days, operator=operator, now=NOW)
        assert (
            after.summary.completed_deliveries
            == sum(p.completed_deliveries for p in after.series)
            == 1
        )
        assert (
            after.summary.orders_created
            == sum(p.orders_created for p in after.series)
            == (2 if change == "insert" else 1)
        )
        assert after.summary.available_riders == 0
        if operator:
            assert [(p.lat, p.lng) for p in after.riders_online] == [(11, -67)]
            assert len(after.pending_orders) == (2 if change == "insert" else 0)


@pytest.mark.asyncio
async def test_snapshot_preserves_caller_transaction_and_rollback(dashboard_db):
    _, sessions, ids = dashboard_db
    async with sessions() as db:
        original = await db.scalar(
            select(User.first_name).where(User.id == ids["manager"])
        )
        await db.execute(
            update(User)
            .where(User.id == ids["manager"])
            .values(first_name="Not committed")
        )
        transaction = db.sync_session.get_transaction()
        await DashboardService(db).snapshot(7, operator=True, now=NOW)
        assert db.sync_session.get_transaction() is transaction and transaction.is_active
        assert (
            await db.scalar(select(text("current_setting('transaction_isolation')")))
            == "read committed"
        )
        await db.rollback()
    async with sessions() as db:
        assert (
            await db.scalar(select(User.first_name).where(User.id == ids["manager"]))
            == original
        )


@pytest.mark.asyncio
async def test_preview_ties_limits_null_dates_and_private_shape(dashboard_db):
    _, sessions, ids = dashboard_db
    async with sessions() as db:
        queue = [order(created_at=CLOCK) for _ in range(22)]
        db.add_all(queue)
        await db.flush()
        # NULL creation dates follow dated entries, as on the former query.
        await db.execute(
            update(Order).where(Order.id == queue[-1].id).values(created_at=None)
        )
        for _ in range(50):
            user_id, rider_id = uuid4(), uuid4()
            db.add(
                User(
                    id=user_id,
                    email=f"{user_id}@snapshot.test",
                    hashed_password="unused",
                    first_name="Test",
                    last_name="Test",
                )
            )
            await db.flush()
            await db.execute(
                text(
                    "INSERT INTO riders (id,user_id,status,is_online,last_lat,last_lng,last_location_at) VALUES (:id,:user_id,'ACTIVO',true,10,-66,:clock)"
                ),
                {"id": rider_id, "user_id": user_id, "clock": CLOCK},
            )
        await db.execute(
            update(Rider)
            .where(Rider.id.in_([ids["rider"], ids["other_rider"]]))
            .values(
                status=RiderStatus.ACTIVO,
                is_online=True,
                last_lat=10,
                last_lng=-66,
                last_location_at=CLOCK,
            )
        )
        await db.commit()
    async with sessions() as db:
        first = await DashboardService(db).snapshot(1, operator=True, now=NOW)
        second = await DashboardService(db).snapshot(1, operator=True, now=NOW)
        assert first == second
        expected = sorted(q.id for q in queue[:-1])[:20]
        assert [q.id for q in first.pending_orders] == expected
        assert len(first.pending_orders) == 20 and first.queue_truncated
        assert first.summary.pending_orders == 22
        assert first.summary.riders_online == 52
        assert len(first.riders_online) == 50 and first.positions_truncated
        assert [r.id for r in first.riders_online] == sorted(
            r.id for r in first.riders_online
        )
        data = first.model_dump(mode="json")
        assert all(
            set(item) == {"id", "number", "status", "address", "priority"}
            for item in data["pending_orders"]
        )
        assert all(
            set(item) == {"id", "lat", "lng", "recorded_at"}
            for item in data["riders_online"]
        )
        assert all(item["recorded_at"].endswith("Z") for item in data["riders_online"])
