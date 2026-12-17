"""Real middleware decisions retain their policy while logs omit private input."""

import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

from app.core.security import create_access_token
from app.middleware import rate_limit_middleware as middleware


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "path,policy",
    [
        ("/api/v1/orders/private-resource", "/api/v1/orders"),
        ("/unknown/private-resource", "default"),
        ("/api/v1/auth/login/private-resource", "/api/v1/auth/login"),
        ("/api/v1/riders/private-resource/heartbeat", "rider-telemetry"),
        ("/health-private-resource", "default"),
        ("/api/v1/auth/register-rider/private-resource", "/api/v1/auth/register-rider"),
    ],
)
async def test_rejection_log_redacts_private_input_without_changing_budget(
    monkeypatch, caplog, path, policy
):
    probe = middleware.RateLimitMiddleware(None)
    _, limit, window = probe._get_policy(path)
    operation = AsyncMock(
        return_value=(False, dict(limit=limit, remaining=0, reset=1234, retry_after=4))
    )
    monkeypatch.setattr(
        middleware, "rate_limiter", SimpleNamespace(is_allowed_async=operation)
    )
    calls = []

    async def endpoint(request):
        calls.append(request.url.path)
        return JSONResponse({"ok": True})

    app = Starlette(routes=[Route("/{path:path}", endpoint, methods=["POST"])])
    app.add_middleware(middleware.RateLimitMiddleware)
    token = create_access_token("private-account-value")
    caplog.set_level(logging.WARNING, logger=middleware.__name__)
    async with AsyncClient(
        transport=ASGITransport(app=app, client=("203.0.113.77", 123)),
        base_url="http://test",
    ) as client:
        response = await client.post(
            path + "?lookup=private-query",
            headers={"Authorization": "Bearer " + token},
        )
    assert response.status_code == 429 and not calls
    assert response.json()["error"] == dict(
        code="RATE_LIMIT_EXCEEDED",
        message="Demasiadas solicitudes. Por favor espere antes de intentar nuevamente.",
        retry_after=4,
        limit=limit,
        remaining=0,
        reset_at=1234,
    )
    assert response.headers["Retry-After"] == "4"
    assert response.headers["X-RateLimit-Limit"] == str(limit)
    assert response.headers["X-RateLimit-Remaining"] == "0"
    assert response.headers["X-RateLimit-Reset"] == "1234"
    kwargs = operation.await_args.kwargs
    assert kwargs["max_requests"] == limit and kwargs["window_seconds"] == window
    assert kwargs["strategy"] == "sliding_window"
    assert "203.0.113.77" in kwargs["identifier"]
    if not path.startswith("/api/v1/auth/"):
        assert "private-account-value" in kwargs["identifier"]
    records = [r for r in caplog.records if r.name == middleware.__name__]
    assert len(records) == 1
    assert records[0].getMessage() == (
        f"Rate limit exceeded for policy {policy}; limit={limit} "
        f"window_seconds={window} retry_after=4"
    )
    for private in [
        "203.0.113.77",
        "private-account-value",
        "private-resource",
        "private-query",
        token,
    ]:
        assert private not in str(records[0].__dict__)


@pytest.mark.asyncio
@pytest.mark.parametrize("allowed,retry", [(True, None), (False, None)])
async def test_log_only_rejections_and_preserve_normalized_retry(
    monkeypatch, caplog, allowed, retry
):
    operation = AsyncMock(
        return_value=(
            allowed,
            dict(limit=5, remaining=0, reset=1234, retry_after=retry),
        )
    )
    monkeypatch.setattr(
        middleware, "rate_limiter", SimpleNamespace(is_allowed_async=operation)
    )

    async def endpoint(request):
        return JSONResponse({"ok": True})

    app = Starlette(routes=[Route("/api/v1/auth/login", endpoint, methods=["POST"])])
    app.add_middleware(middleware.RateLimitMiddleware)
    caplog.set_level(logging.WARNING, logger=middleware.__name__)
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.post("/api/v1/auth/login")
    records = [r for r in caplog.records if r.name == middleware.__name__]
    assert len(records) == int(not allowed)
    if allowed:
        assert response.status_code == 200 and "Retry-After" not in response.headers
    else:
        assert response.status_code == 429 and response.headers["Retry-After"] == "1"
        assert records[0].getMessage().endswith("retry_after=1")
