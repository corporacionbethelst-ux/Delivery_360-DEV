"""Legacy financial reads compare UTC instants without rewriting ledger data."""

from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import select

from app.api.v1 import financial
from app.api.v1.auth import get_current_user
from app.core.database import get_db
from app.models.financial import Financial, PaymentStatus, TransactionType
from app.models.user import UserRole
from tests.test_reconciliation_safety import reconciliation_context  # noqa: F401

PARSERS = [financial._parse_datetime_param, financial._parse_report_datetime]
STAMPS = [
    "2026-11-09T04:00:00Z",
    "2026-11-09T00:00:00-04:00",
    "2026-11-09T06:00:00+02:00",
]
OVERFLOWS = ["0001-01-01T00:00:00+01:00", "9999-12-31T23:59:59-01:00"]


@pytest.mark.parametrize("parser", PARSERS)
@pytest.mark.parametrize("stamp", STAMPS)
def test_equivalent_instants_share_the_same_utc_filter(parser, stamp):
    assert parser(stamp, "date_from") == datetime(2026, 11, 9, 4)


@pytest.mark.parametrize("parser", PARSERS)
@pytest.mark.parametrize("stamp", OVERFLOWS)
def test_utc_overflow_is_invalid_input(parser, stamp):
    with pytest.raises(HTTPException) as error:
        parser(stamp, "date_to")
    assert error.value.status_code == 400
    assert error.value.detail == "date_to inválida"


@pytest.mark.parametrize("parser", PARSERS)
@pytest.mark.parametrize(
    "stamp, expected",
    [
        ("0001-01-01T01:00:00+01:00", datetime.min),
        ("9999-12-31T22:59:59.999999-01:00", datetime.max),
    ],
)
def test_valid_utc_boundaries_are_not_clamped(parser, stamp, expected):
    assert parser(stamp, "date_from") == expected


def test_civil_dates_and_naive_timestamps_keep_legacy_meaning():
    assert financial._parse_datetime_param("2026-11-09", "date_to") == datetime(
        2026, 11, 9
    )
    assert financial._parse_report_datetime(
        "2026-11-09", "date_to", end_of_day=True
    ) == datetime(2026, 11, 9, 23, 59, 59, 999999)
    for parser in PARSERS:
        assert parser("2026-11-09T04:00:00", "date_from") == datetime(2026, 11, 9, 4)


@pytest.fixture
async def financial_client(reconciliation_context):
    db, rider_id, user = reconciliation_context
    # SQLite fixture stores no location; retain the real rider ownership lookup.
    connection = await db.connection()
    await connection.run_sync(
        lambda conn: conn.connection.dbapi_connection.create_function(
            "AsEWKB", 1, lambda value: value
        )
    )
    actor = SimpleNamespace(id=user.id, role=UserRole.GERENTE)
    app = FastAPI()
    app.include_router(financial.router, prefix="/api/v1")

    async def database():
        yield db

    async def identity():
        return actor

    app.dependency_overrides[get_db] = database
    app.dependency_overrides[get_current_user] = identity
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client, db, rider_id, actor


@pytest.mark.parametrize("stamp", STAMPS)
@pytest.mark.parametrize("scope", ["manager", "rider", "earnings"])
async def test_persisted_reads_include_only_the_requested_instant(
    financial_client, stamp, scope
):
    client, db, rider, actor = financial_client
    target = uuid4()
    for identity, stamp_utc in [
        (uuid4(), datetime(2026, 11, 9, 3, 59, 59, 999999)),
        (target, datetime(2026, 11, 9, 4)),
        (uuid4(), datetime(2026, 11, 9, 4, 0, 0, 1)),
    ]:
        db.add(
            Financial(
                id=identity,
                rider_id=rider,
                amount=Decimal("0.31"),
                currency_code="USD",
                transaction_type=TransactionType.INGRESO,
                status=PaymentStatus.PROCESADO,
                balance_before=Decimal("100.00"),
                balance_after=Decimal("100.31"),
                created_at=stamp_utc,
            )
        )
    await db.commit()

    async def state():
        return (
            await db.execute(
                select(
                    Financial.id,
                    Financial.created_at,
                    Financial.amount,
                    Financial.currency_code,
                    Financial.balance_after,
                ).order_by(Financial.id)
            )
        ).all()

    before = await state()
    actor.role = UserRole.GERENTE if scope == "manager" else UserRole.REPARTIDOR
    path = (
        "/financial/riders/me/earnings"
        if scope == "earnings"
        else "/financial/transactions"
    )
    response = await client.get(
        "/api/v1" + path, params={"date_from": stamp, "date_to": stamp}
    )
    assert response.status_code == 200
    body = response.json()
    rows = body["items"] if scope == "earnings" else body
    assert [r["id"] for r in rows] == [str(target)]
    assert rows[0]["currency"] == "USD"
    assert await state() == before


@pytest.mark.parametrize("path", ["/transactions", "/reports/orders"])
@pytest.mark.parametrize("field", ["date_from", "date_to"])
@pytest.mark.parametrize("stamp", OVERFLOWS)
async def test_http_overflow_rejected_before_query(
    financial_client, path, field, stamp
):
    from sqlalchemy import event

    client, db, _, _ = financial_client
    queries = []

    def executed(*args):
        queries.append(args[2])

    engine = db.bind.sync_engine
    event.listen(engine, "before_cursor_execute", executed)
    try:
        response = await client.get("/api/v1/financial" + path, params={field: stamp})
    finally:
        event.remove(engine, "before_cursor_execute", executed)
    assert response.status_code == 400
    assert response.json() == {"detail": f"{field} inválida"}
    assert not queries
