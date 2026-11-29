"""Exercise the actual dependency allowlist before touching business queries."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from app.api.v1.deliveries import router
from app.api.v1.auth import get_current_user
from app.core.database import get_db
from app.models.user import UserRole


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role,expected",
    [
        (UserRole.GERENTE, 200),
        (UserRole.SUPERADMIN, 200),
        (UserRole.OPERADOR, 200),
        (UserRole.REPARTIDOR, 403),
        (UserRole.AUDITOR, 403),
        (UserRole.CLIENTE, 403),
    ],
)
async def test_role_allowlist_precedes_read_only_catalog_query(role, expected):
    app = FastAPI()
    app.include_router(router)
    db = MagicMock()
    db.scalar = AsyncMock(return_value=0)
    result = MagicMock()
    result.all.return_value = []
    db.execute = AsyncMock(return_value=result)
    db.commit = AsyncMock()
    db.flush = AsyncMock()

    async def database():
        yield db

    async def actor():
        return SimpleNamespace(id=uuid4(), role=role, is_active=True)

    app.dependency_overrides[get_db] = database
    app.dependency_overrides[get_current_user] = actor
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/deliveries/page?limit=20&offset=0")
    assert response.status_code == expected
    assert (
        db.execute.await_count == db.scalar.await_count == (1 if expected == 200 else 0)
    )
    if expected == 200:
        assert response.json() == {"items": [], "total": 0, "limit": 20, "offset": 0}
    db.commit.assert_not_awaited()
    db.flush.assert_not_awaited()


@pytest.mark.asyncio
async def test_missing_session_cannot_start_catalog_queries():
    app = FastAPI()
    app.include_router(router)
    db = MagicMock()

    async def database():
        yield db

    app.dependency_overrides[get_db] = database
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/deliveries/page")
    assert response.status_code == 401
    db.execute.assert_not_called()
