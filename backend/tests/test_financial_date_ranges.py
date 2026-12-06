"""Invalid financial periods must not look like a valid empty report."""

import pytest
from sqlalchemy import event, select, update

from app.models.financial import Financial
from app.models.user import UserRole
from tests.test_financial_filter_timezones import financial_client  # noqa: F401
from tests.test_reconciliation_safety import reconciliation_context  # noqa: F401

SCOPES = [
    ("/transactions", UserRole.GERENTE),
    ("/transactions", UserRole.REPARTIDOR),
    ("/riders/me/earnings", UserRole.REPARTIDOR),
    ("/reports/orders", UserRole.GERENTE),
    ("/reconciliation", UserRole.GERENTE),
]


async def ledger(db):
    return (
        await db.execute(
            select(
                Financial.id,
                Financial.amount,
                Financial.currency_code,
                Financial.balance_before,
                Financial.balance_after,
                Financial.created_at,
            ).order_by(Financial.id)
        )
    ).all()


@pytest.mark.parametrize("path,role", SCOPES)
@pytest.mark.parametrize(
    "start,end",
    [
        ("2026-11-10", "2026-11-09"),
        ("2026-11-09T01:00:00-04:00", "2026-11-09T04:00:00Z"),
    ],
)
async def test_inverted_period_is_rejected_without_financial_queries(
    financial_client, path, role, start, end
):
    client, db, _, actor = financial_client
    actor.role = role
    before = await ledger(db)
    statements = []

    def executed(*args):
        statements.append(args[2])

    engine = db.bind.sync_engine
    event.listen(engine, "before_cursor_execute", executed)
    try:
        response = await client.get(
            "/api/v1/financial" + path,
            params={"date_from": start, "date_to": end},
        )
    finally:
        event.remove(engine, "before_cursor_execute", executed)
    assert response.status_code == 400
    assert response.json() == {"detail": "El inicio no puede ser posterior al final"}
    # Resolving the authenticated rider is still allowed before validation.
    if role == UserRole.REPARTIDOR:
        assert len(statements) == 1 and "FROM riders" in statements[0]
    else:
        assert not statements
    assert await ledger(db) == before


@pytest.mark.parametrize(
    "path,role",
    [
        ("/transactions", UserRole.OPERADOR),
        ("/reports/orders", UserRole.OPERADOR),
        ("/reconciliation", UserRole.OPERADOR),
        ("/riders/me/earnings", UserRole.GERENTE),
    ],
)
async def test_invalid_period_does_not_override_access_denial(
    financial_client, path, role
):
    client, db, _, actor = financial_client
    actor.role = role
    before = await ledger(db)
    response = await client.get(
        "/api/v1/financial" + path,
        params={"date_from": "2026-11-10", "date_to": "2026-11-09"},
    )
    assert response.status_code == 403
    assert await ledger(db) == before


@pytest.mark.parametrize("path,role", SCOPES[:3])
@pytest.mark.parametrize("field", ["date_from", "date_to"])
@pytest.mark.parametrize("currency", ["USD", None])
async def test_open_period_keeps_existing_row_and_original_money(
    financial_client, path, role, field, currency
):
    client, db, _, actor = financial_client
    actor.role = role
    # The shared fixture defaults to USD; explicitly prepare legacy NULL too.
    if currency is None:
        await db.execute(update(Financial).values(currency_code=None))
        await db.commit()
    before = await ledger(db)
    assert len(before) == 1
    response = await client.get(
        "/api/v1/financial" + path,
        params={field: "2026-10-24T06:00:00-04:00"},
    )
    assert response.status_code == 200
    body = response.json()
    rows = body["items"] if path.endswith("earnings") else body
    assert [r["id"] for r in rows] == [str(before[0].id)]
    assert rows[0]["amount"] == 100 and rows[0]["currency"] == currency
    assert await ledger(db) == before


@pytest.mark.parametrize("path,role", SCOPES[:3])
async def test_period_order_uses_utc_instants_instead_of_local_clock_text(
    financial_client, path, role
):
    client, db, _, actor = financial_client
    actor.role = role
    before = await ledger(db)
    response = await client.get(
        "/api/v1/financial" + path,
        params={
            "date_from": "2026-11-09T04:00:00Z",
            "date_to": "2026-11-09T01:00:00-04:00",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert (body["items"] if path.endswith("earnings") else body) == []
    assert await ledger(db) == before
