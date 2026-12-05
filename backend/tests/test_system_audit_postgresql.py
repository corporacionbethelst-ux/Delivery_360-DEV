"""Real PostgreSQL snapshots, stable ties and complete audit export boundaries."""

import csv
import io
from datetime import datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy import event, update

from tests.test_delivery_financial_postgresql import payment_db  # noqa: F401
from app.models.audit_log import AuditLog, ActionType
from app.core.security import create_access_token


@pytest.fixture
async def audit_data(payment_db):
    client, sessions, ids = payment_db
    async with sessions() as db:
        connection = await db.connection()
        await connection.run_sync(
            lambda sync: AuditLog.__table__.create(sync, checkfirst=True)
        )
        for n in range(1, 8):
            db.add(
                AuditLog(
                    id=UUID(int=n),
                    action_type=ActionType.UPDATE,
                    created_at=datetime(2026, 11, 9, 4),
                    resource_type="audit157",
                    success=True,
                    status_code=200,
                )
            )
        await db.commit()
    token = create_access_token(ids["staff"])
    return client, sessions, {"Authorization": "Bearer " + token}


def get(data, suffix="", **params):
    client, _, headers = data
    return client.get(
        "/api/v1/audit" + suffix,
        params={"resource_type": "audit157", **params},
        headers=headers,
    )


async def test_postgresql_stable_ties_and_count_on_empty_offset(audit_data):
    first = get(audit_data, limit=3).json()
    second = get(audit_data, limit=3, offset=3).json()
    assert first["total"] == second["total"] == 7
    assert [r["id"] for r in first["items"] + second["items"]] == [
        str(UUID(int=n)) for n in range(7, 1, -1)
    ]
    assert get(audit_data, limit=3, offset=99).json() == dict(
        items=[], total=7, limit=3, offset=99
    )


async def test_postgresql_export_refuses_partial_results_and_exact_limit_passes(
    audit_data,
):
    response = get(audit_data, "/export", limit=6)
    assert (
        response.status_code == 409
        and "text/csv" not in response.headers["content-type"]
    )
    accepted = get(audit_data, "/export", limit=7)
    assert accepted.status_code == 200
    rows = list(csv.DictReader(io.StringIO(accepted.text)))
    assert [r["id"] for r in rows] == [str(UUID(int=n)) for n in range(7, 0, -1)]


@pytest.mark.parametrize(
    "instant",
    ["2026-11-09T04:00:00Z", "2026-11-09T00:00:00-04:00", "2026-11-09T06:00:00+02:00"],
)
async def test_postgresql_offset_dates_preserve_the_instant(audit_data, instant):
    response = get(audit_data, date_from=instant, date_to=instant)
    assert response.status_code == 200 and response.json()["total"] == 7


async def test_postgresql_completed_snapshot_is_unchanged_by_a_later_insert(audit_data):
    client, sessions, headers = audit_data
    engine = sessions.kw["bind"].sync_engine
    statements = []

    def capture(conn, cursor, statement, parameters, context, executemany):
        if "audit_count" in statement and "audit_rows" in statement:
            statements.append(statement)

    event.listen(engine, "before_cursor_execute", capture)
    try:
        response = get(audit_data, limit=20)
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    body = response.json()
    assert (
        response.status_code == 200
        and len(statements) == 1
        and body["total"] == len(body["items"]) == 7
    )
    # A later transaction changes the next snapshot, never the completed page.
    async with sessions() as db:
        db.add(
            AuditLog(
                id=UUID(int=8),
                action_type=ActionType.UPDATE,
                created_at=datetime(2026, 11, 9, 4),
                resource_type="audit157",
                success=True,
            )
        )
        await db.commit()
    later = get(audit_data, limit=20).json()
    assert body["total"] == 7 and later["total"] == len(later["items"]) == 8


async def test_postgresql_summary_separates_warning_from_success_flag(audit_data):
    client, sessions, headers = audit_data
    async with sessions() as db:
        await db.execute(
            update(AuditLog).values(created_at=datetime.utcnow() - timedelta(days=8))
        )
        for n, action, success, code in [
            (20, ActionType.UPDATE, True, 200),
            (21, ActionType.ACCESS_DENIED, True, 403),
            (22, ActionType.UPDATE, False, 200),
        ]:
            db.add(
                AuditLog(
                    id=UUID(int=n),
                    action_type=action,
                    success=success,
                    status_code=code,
                    created_at=datetime.utcnow(),
                )
            )
        await db.commit()
    response = client.get("/api/v1/audit/summary", headers=headers)
    body = response.json()
    assert response.status_code == 200 and body["total"] == 3
    assert body["by_status"] == {"SUCCESS": 1, "WARNING": 1, "FAILURE": 1}
    assert body["by_success"] == {"True": 2, "False": 1}


@pytest.mark.parametrize("term", ["%", "_", "!", "\\"])
async def test_postgresql_literal_search_is_shared_by_count_rows_and_csv(
    audit_data, term
):
    _, sessions, _ = audit_data
    async with sessions() as db:
        db.add(
            AuditLog(
                id=UUID(int=10),
                action_type=ActionType.UPDATE,
                resource_type="audit157",
                description="Literal %_!\\",
                created_at=datetime.utcnow(),
            )
        )
        await db.commit()
    response = get(audit_data, search=term)
    assert (
        response.status_code == 200
        and response.json()["total"] == 1
        and response.json()["items"][0]["id"] == str(UUID(int=10))
    )
    exported = get(audit_data, "/export", search=term, limit=1)
    assert (
        exported.status_code == 200
        and len(list(csv.DictReader(io.StringIO(exported.text)))) == 1
    )
