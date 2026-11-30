"""Real dependency policy and query bounds without a business database."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.dialects import postgresql
from app.api.v1.orders import router
from app.api.v1.auth import get_current_user
from app.core.database import get_db
from app.models.user import UserRole


def application(role=UserRole.GERENTE, authenticated=True):
    app = FastAPI()
    app.include_router(router)
    db = MagicMock()
    result = MagicMock()
    result.all.return_value = [(0, None)]
    result.scalars.return_value.all.return_value = []
    db.execute = AsyncMock(return_value=result)
    db.commit = AsyncMock()
    db.flush = AsyncMock()

    async def database():
        yield db

    async def actor():
        return SimpleNamespace(id=uuid4(), role=role, is_active=True)

    app.dependency_overrides[get_db] = database
    if authenticated:
        app.dependency_overrides[get_current_user] = actor
    return app, db


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role,status",
    [
        (UserRole.GERENTE, 200),
        (UserRole.SUPERADMIN, 200),
        (UserRole.OPERADOR, 200),
        (UserRole.REPARTIDOR, 403),
        (UserRole.AUDITOR, 403),
        (UserRole.CLIENTE, 403),
    ],
)
async def test_page_allowlist_before_business_query(role, status):
    app, db = application(role)
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/orders/page?limit=20&offset=0")
    assert response.status_code == status
    assert db.execute.await_count == (1 if status == 200 else 0)
    if status == 200:
        assert response.json() == dict(items=[], total=0, limit=20, offset=0)
        statement = db.execute.await_args.args[0]
        sql = str(statement.compile(dialect=postgresql.dialect()))
        assert (
            "order_catalog_count" in sql
            and "order_catalog_rows" in sql
            and "LEFT OUTER JOIN" in sql
        )
        assert "NULLS LAST" in sql and "orders.id DESC" in sql
    db.commit.assert_not_awaited()
    db.flush.assert_not_awaited()


@pytest.mark.asyncio
async def test_missing_session_cannot_start_page_query():
    app, db = application(authenticated=False)
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/orders/page")
    assert response.status_code == 401
    db.execute.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "path",
    [
        "/orders/page?limit=0",
        "/orders/page?limit=-1",
        "/orders/page?limit=201",
        "/orders/page?offset=-1",
        "/orders/page?offset=2147483648",
        "/orders/page?status=INVALID",
        "/orders/page?rider_id=bad",
        "/orders/page?unassigned=invalid",
        "/orders?limit=0",
        "/orders?limit=-1",
        "/orders?limit=201",
        "/orders?offset=-1",
        "/orders?offset=2147483648",
    ],
)
async def test_invalid_scope_is_rejected_before_query(path):
    app, db = application()
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get(path)
    assert response.status_code == 422
    db.execute.assert_not_called()


@pytest.mark.asyncio
async def test_contradictory_assignment_filter_does_not_query():
    app, db = application()
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get(
            "/orders/page", params={"rider_id": str(uuid4()), "unassigned": "true"}
        )
    assert response.status_code == 400
    db.execute.assert_not_called()


@pytest.mark.asyncio
async def test_auditor_retains_legacy_reader_without_new_managed_page_access():
    app, db = application(UserRole.AUDITOR)
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        legacy = await client.get("/orders?limit=20&offset=0")
        managed = await client.get("/orders/page")
    assert legacy.status_code == 200 and legacy.json() == []
    assert managed.status_code == 403 and db.execute.await_count == 1
