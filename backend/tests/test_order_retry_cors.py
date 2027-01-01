"""Browser clients can read scheduling hints on real, early middleware replies."""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient

from app.core.config import settings
from app.main import create_app
from app.middleware import rate_limit_middleware as rate
from app.middleware.cors_middleware import get_default_cors_config, setup_cors_middleware

ORIGIN = "https://orders.example.test"
EXPOSED = {"retry-after", "date", "x-request-id", "etag",
           "x-ratelimit-limit", "x-ratelimit-remaining", "x-ratelimit-reset"}


@pytest.mark.asyncio
@pytest.mark.parametrize("origin,allowed", [(ORIGIN, True), ("https://other.example.test", False)])
async def test_mounted_429_keeps_origin_policy_and_exposes_retry_hints(monkeypatch, origin, allowed):
    monkeypatch.setattr(settings, "BACKEND_CORS_ORIGINS", json.dumps([ORIGIN]))
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    operation = AsyncMock(return_value=(False, dict(limit=30, remaining=0, reset=1234, retry_after=2)))
    monkeypatch.setattr(rate, "rate_limiter", SimpleNamespace(is_allowed_async=operation))
    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/v1/orders/page?limit=1&offset=0", headers={"Origin": origin})
    assert response.status_code == 429 and response.headers["Retry-After"] == "2"
    assert response.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
    exposed = {s.strip().lower() for s in response.headers["Access-Control-Expose-Headers"].split(",")}
    assert exposed == EXPOSED
    assert "authorization" not in exposed and "set-cookie" not in exposed and "*" not in exposed
    assert (response.headers.get("Access-Control-Allow-Origin") == origin) is allowed
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert operation.await_count == 1
    assert operation.await_args.kwargs["max_requests"] == 30
    assert operation.await_args.kwargs["window_seconds"] == 60


@pytest.mark.asyncio
async def test_preflight_does_not_consume_budget_and_the_following_get_still_does(monkeypatch):
    monkeypatch.setattr(settings, "BACKEND_CORS_ORIGINS", json.dumps([ORIGIN]))
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    operation = AsyncMock(return_value=(False, dict(limit=30, remaining=0, reset=1234, retry_after=3)))
    monkeypatch.setattr(rate, "rate_limiter", SimpleNamespace(is_allowed_async=operation))
    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        preflight = await client.options("/api/v1/orders/page", headers={
            "Origin": ORIGIN, "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        })
        assert preflight.status_code == 200
        operation.assert_not_awaited()
        response = await client.get("/api/v1/orders/page", headers={"Origin": ORIGIN})
    assert response.status_code == 429
    assert response.headers["Access-Control-Allow-Origin"] == ORIGIN
    assert response.headers["Retry-After"] == "3"
    assert operation.await_count == 1


@pytest.mark.asyncio
async def test_http_date_hints_remain_available_on_a_503_without_exposing_credentials(monkeypatch):
    monkeypatch.setattr(settings, "BACKEND_CORS_ORIGINS", json.dumps([ORIGIN]))
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    operation = AsyncMock(return_value=(True, dict(limit=30, remaining=29, reset=1234)))
    monkeypatch.setattr(rate, "rate_limiter", SimpleNamespace(is_allowed_async=operation))
    app = create_app()

    @app.get("/retry-cors-fixture")
    async def unavailable():
        return JSONResponse(status_code=503, content={"detail": "not for UI"}, headers={
            "Retry-After": "Fri, 01 Jan 2027 00:00:02 GMT",
            "Date": "Fri, 01 Jan 2027 00:00:00 GMT",
        })

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/retry-cors-fixture", headers={"Origin": ORIGIN})
    assert response.status_code == 503 and response.headers["Retry-After"].endswith("00:00:02 GMT")
    assert response.headers["Date"].endswith("00:00:00 GMT")
    assert response.headers["Access-Control-Allow-Origin"] == ORIGIN
    assert EXPOSED == {v.strip().lower() for v in response.headers["Access-Control-Expose-Headers"].split(",")}


@pytest.mark.asyncio
async def test_exported_default_configuration_and_explicit_exposure_override():
    from fastapi import FastAPI
    config = get_default_cors_config()
    assert EXPOSED == {h.lower() for h in config["expose_headers"]}
    app = FastAPI()
    setup_cors_middleware(app, allow_origins=[ORIGIN], expose_headers=["X-Only"])
    @app.get("/")
    async def ok():
        return {"ok": True}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/", headers={"Origin": ORIGIN})
    assert response.status_code == 200
    assert response.headers["Access-Control-Expose-Headers"] == "X-Only"
    assert response.headers["Access-Control-Allow-Origin"] == ORIGIN
