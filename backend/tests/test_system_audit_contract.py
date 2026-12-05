"""Persisted audit filtering and exports agree with each event's displayed result."""

import csv
import io
from datetime import datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import update
from sqlalchemy import event

from app.api.v1 import audit
from app.api.v1.auth import get_current_user
from app.core.database import get_db
from app.models.audit_log import ActionType, AuditLog
from app.models.user import UserRole
from tests.fleet_audit_fixtures import create_sqlite_audit_table


@pytest.fixture
async def audit_client(db_session):
    await create_sqlite_audit_table(db_session)
    actor = SimpleNamespace(role=UserRole.GERENTE)
    app = FastAPI()
    app.include_router(audit.router, prefix="/api/v1/audit")

    async def database():
        yield db_session

    async def identity():
        return actor

    app.dependency_overrides[get_db] = database
    app.dependency_overrides[get_current_user] = identity
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client, db_session, actor


async def populate(db):
    expected = {"SUCCESS": set(), "WARNING": set(), "FAILURE": set()}
    for action in (ActionType.LOGIN, ActionType.ACCESS_DENIED):
        for success in (True, False, None):
            for code in (None, 200, 399, 400, 499, 500, 503):
                identity = uuid4()
                row = AuditLog(
                    id=identity,
                    action_type=action,
                    success=success,
                    status_code=code,
                    created_at=datetime.utcnow(),
                )
                db.add(row)
                await db.flush()
                # SQLAlchemy applies a default to explicit None on insert: exercise legacy NULL too.
                if success is None:
                    await db.execute(
                        update(AuditLog)
                        .where(AuditLog.id == identity)
                        .values(success=None)
                    )
                    await db.refresh(row)
                expected[audit._audit_status(row)].add(str(identity))
    await db.commit()
    return expected


@pytest.mark.parametrize("result", ["SUCCESS", "WARNING", "FAILURE"])
async def test_list_and_export_use_disjoint_statuses_matching_serialization(
    audit_client, result
):
    client, db, _ = audit_client
    expected = await populate(db)
    response = await client.get(
        "/api/v1/audit", params={"status": result, "limit": 500}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == len(expected[result])
    assert {row["id"] for row in body["items"]} == expected[result]
    assert all(row["status"] == result for row in body["items"])
    exported = await client.get("/api/v1/audit/export", params={"status": result})
    rows = list(csv.DictReader(io.StringIO(exported.text)))
    assert {row["id"] for row in rows} == expected[result]
    assert all(row["status"] == result for row in rows)
    assert sum(len(group) for group in expected.values()) == 42


@pytest.mark.parametrize(
    "text",
    [
        "=SUM(1,1)",
        "+584120000000",
        "-2+3",
        "@SUM(A1)",
        ' \t=HYPERLINK("bad")',
        "\r\n+1",
        "\ufeff=1",
    ],
)
async def test_export_neutralizes_formulas_without_changing_persisted_text(
    audit_client, text
):
    client, db, _ = audit_client
    row = AuditLog(
        id=uuid4(),
        action_type=ActionType.UPDATE,
        success=True,
        user_email=text,
        description=text,
        resource_id=text,
        created_at=datetime.utcnow(),
    )
    db.add(row)
    await db.commit()
    response = await client.get("/api/v1/audit/export")
    assert response.status_code == 200
    exported = list(csv.DictReader(io.StringIO(response.text)))[0]
    assert exported["user_email"] == "'" + text
    assert exported["description"] == "'" + text
    assert exported["resource_id"] == "'" + text
    detail = (await client.get(f"/api/v1/audit/{row.id}")).json()
    assert detail["description"] == text
    assert detail["resource_id"] == text


async def test_csv_roundtrips_unicode_quotes_newlines_and_numeric_codes(audit_client):
    client, db, _ = audit_client
    value = 'José, "revisión"\nsegunda línea'
    row = AuditLog(
        id=uuid4(),
        action_type=ActionType.UPDATE,
        description=value,
        status_code=200,
        created_at=datetime.utcnow(),
    )
    db.add(row)
    await db.commit()
    response = await client.get("/api/v1/audit/export")
    exported = list(csv.DictReader(io.StringIO(response.text)))[0]
    assert exported["description"] == value
    assert exported["status_code"] == "200"
    assert "text/csv" in response.headers["content-type"]


async def test_caracas_calendar_bounds_include_the_last_database_microsecond(
    audit_client,
):
    client, db, _ = audit_client
    last = AuditLog(
        id=uuid4(),
        action_type=ActionType.UPDATE,
        created_at=datetime(2026, 11, 10, 3, 59, 59, 999999),
    )
    following = AuditLog(
        id=uuid4(),
        action_type=ActionType.UPDATE,
        created_at=datetime(2026, 11, 10, 4, 0, 0),
    )
    db.add_all([last, following])
    await db.commit()
    filters = {
        "date_from": "2026-11-09T04:00:00.000Z",
        "date_to": "2026-11-10T03:59:59.999999Z",
    }
    response = await client.get("/api/v1/audit", params=filters)
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["id"] == str(last.id)
    exported = await client.get("/api/v1/audit/export", params=filters)
    assert [row["id"] for row in csv.DictReader(io.StringIO(exported.text))] == [
        str(last.id)
    ]


@pytest.mark.parametrize(
    "role", [UserRole.OPERADOR, UserRole.REPARTIDOR, UserRole.CLIENTE, UserRole.AUDITOR]
)
@pytest.mark.parametrize(
    "path", ["", "/summary", "/export", "/00000000-0000-0000-0000-000000000083"]
)
async def test_all_administrative_audit_reads_keep_the_existing_role_boundary(
    audit_client, role, path
):
    client, _, actor = audit_client
    actor.role = role
    assert (await client.get("/api/v1/audit" + path)).status_code == 403


@pytest.mark.parametrize("role", [UserRole.GERENTE, UserRole.SUPERADMIN])
async def test_authorized_empty_page_summary_and_header_only_export(audit_client, role):
    client, _, actor = audit_client
    actor.role = role
    page = (await client.get("/api/v1/audit")).json()
    assert page == {"items": [], "total": 0, "limit": 50, "offset": 0}
    summary = (await client.get("/api/v1/audit/summary?days=7")).json()
    assert summary["total"] == 0 and summary["by_success"] == {}
    exported = await client.get("/api/v1/audit/export")
    assert len(exported.text.splitlines()) == 1


@pytest.mark.parametrize("offset", ["Z", "-04:00", "+02:00"])
async def test_explicit_offsets_filter_the_same_utc_instant(audit_client, offset):
    client, db, _ = audit_client
    stamp = {
        "Z": "2026-11-09T04:00:00Z",
        "-04:00": "2026-11-09T00:00:00-04:00",
        "+02:00": "2026-11-09T06:00:00+02:00",
    }[offset]
    db.add_all(
        [
            AuditLog(
                id=uuid4(),
                action_type=ActionType.UPDATE,
                created_at=datetime(2026, 11, 9, 3, 59, 59, 999999),
            ),
            AuditLog(
                id=uuid4(),
                action_type=ActionType.UPDATE,
                created_at=datetime(2026, 11, 9, 4, 0, 0),
            ),
        ]
    )
    await db.commit()
    response = await client.get(
        "/api/v1/audit", params={"date_from": stamp, "date_to": stamp}
    )
    assert response.status_code == 200 and response.json()["total"] == 1
    exported = await client.get(
        "/api/v1/audit/export", params={"date_from": stamp, "date_to": stamp}
    )
    assert len(list(csv.DictReader(io.StringIO(exported.text)))) == 1


@pytest.mark.parametrize("path", ["", "/export"])
@pytest.mark.parametrize("field", ["date_from", "date_to"])
@pytest.mark.parametrize(
    "stamp", ["0001-01-01T00:00:00+01:00", "9999-12-31T23:59:59-01:00"]
)
async def test_utc_overflow_is_invalid_input_for_list_and_csv(
    audit_client, path, field, stamp
):
    client, db, _ = audit_client
    statements = []

    def executed(*args):
        statements.append(args[2])

    engine = db.bind.sync_engine
    event.listen(engine, "before_cursor_execute", executed)
    try:
        response = await client.get("/api/v1/audit" + path, params={field: stamp})
    finally:
        event.remove(engine, "before_cursor_execute", executed)
    assert response.status_code == 400
    assert response.json() == {"detail": f"{field} inválida"}
    assert "text/csv" not in response.headers.get("content-type", "")
    assert statements == []


@pytest.mark.parametrize(
    "stamp, expected",
    [
        ("0001-01-01T01:00:00+01:00", datetime.min),
        ("9999-12-31T22:59:59.999999-01:00", datetime.max),
    ],
)
def test_utc_boundary_instants_remain_valid(stamp, expected):
    assert audit._parse_datetime(stamp, "date_from") == expected


async def test_inverted_absolute_dates_are_rejected_for_list_and_csv(audit_client):
    client, _, _ = audit_client
    for path in ["", "/export"]:
        response = await client.get(
            "/api/v1/audit" + path,
            params={
                "date_from": "2026-11-09T01:00:00-04:00",
                "date_to": "2026-11-09T04:00:00Z",
            },
        )
        assert response.status_code == 400


async def test_tied_times_have_stable_disjoint_pages_and_past_last_count(audit_client):
    client, db, _ = audit_client
    from uuid import UUID

    for n in range(1, 8):
        db.add(
            AuditLog(
                id=UUID(int=n),
                action_type=ActionType.UPDATE,
                created_at=datetime(2026, 11, 9, 4),
            )
        )
    await db.commit()
    first = (await client.get("/api/v1/audit?limit=3")).json()
    second = (await client.get("/api/v1/audit?limit=3&offset=3")).json()
    assert first["total"] == second["total"] == 7
    assert [r["id"] for r in first["items"] + second["items"]] == [
        str(UUID(int=n)) for n in range(7, 1, -1)
    ]
    assert (await client.get("/api/v1/audit?limit=3&offset=99")).json() == dict(
        items=[], total=7, limit=3, offset=99
    )


async def test_export_overflow_returns_conflict_instead_of_partial_csv(audit_client):
    client, db, _ = audit_client
    for n in range(3):
        db.add(
            AuditLog(
                id=uuid4(), action_type=ActionType.UPDATE, created_at=datetime.utcnow()
            )
        )
    await db.commit()
    rejected = await client.get("/api/v1/audit/export?limit=2")
    assert (
        rejected.status_code == 409
        and "text/csv" not in rejected.headers["content-type"]
    )
    accepted = await client.get("/api/v1/audit/export?limit=3")
    assert (
        accepted.status_code == 200
        and len(list(csv.DictReader(io.StringIO(accepted.text)))) == 3
    )


async def test_summary_classification_matches_rows_and_uses_one_read(audit_client):
    client, db, _ = audit_client
    expected = await populate(db)
    calls = []

    def count_sql(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            calls.append(statement)

    engine = db.bind.sync_engine
    event.listen(engine, "before_cursor_execute", count_sql)
    try:
        response = await client.get("/api/v1/audit/summary")
    finally:
        event.remove(engine, "before_cursor_execute", count_sql)
    body = response.json()
    assert response.status_code == 200 and len(calls) == 1
    assert body["by_status"] == {key: len(values) for key, values in expected.items()}
    assert (
        body["total"]
        == sum(body["by_status"].values())
        == sum(body["by_action"].values())
        == sum(body["by_success"].values())
        == 42
    )


async def test_page_count_and_rows_use_one_statement(audit_client):
    client, db, _ = audit_client
    await populate(db)
    calls = []

    def count_sql(conn, cursor, statement, parameters, context, executemany):
        calls.append(statement)

    engine = db.bind.sync_engine
    event.listen(engine, "before_cursor_execute", count_sql)
    try:
        response = await client.get("/api/v1/audit?limit=3")
    finally:
        event.remove(engine, "before_cursor_execute", count_sql)
    assert (
        response.status_code == 200
        and response.json()["total"] == 42
        and len(response.json()["items"]) == 3
    )
    assert len(calls) == 1 and "audit_count" in calls[0] and "audit_rows" in calls[0]


@pytest.mark.parametrize("term", ["%", "_", "!", "\\"])
async def test_search_is_literal_in_pages_and_export(audit_client, term):
    client, db, _ = audit_client
    identity = uuid4()
    db.add_all(
        [
            AuditLog(
                id=identity,
                action_type=ActionType.UPDATE,
                description="Literal %_!\\",
                created_at=datetime.utcnow(),
            ),
            AuditLog(
                id=uuid4(),
                action_type=ActionType.UPDATE,
                description="Ordinary audit",
                created_at=datetime.utcnow(),
            ),
        ]
    )
    await db.commit()
    response = await client.get("/api/v1/audit", params={"search": term})
    assert response.status_code == 200 and response.json()["total"] == 1
    assert response.json()["items"][0]["id"] == str(identity)
    exported = await client.get(
        "/api/v1/audit/export", params={"search": term, "limit": 1}
    )
    assert (
        exported.status_code == 200
        and len(list(csv.DictReader(io.StringIO(exported.text)))) == 1
    )
