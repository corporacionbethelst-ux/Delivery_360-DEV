"""Async HTTP admission and owned Redis contracts; never flush shared state."""

import asyncio
from contextlib import asynccontextmanager
import os
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import urlparse
from uuid import uuid4
import pytest
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route
from app.core.async_rate_budget import AsyncRedisSlidingBudget, SLIDING_SCRIPT
from app.core.config import Settings
from app.core.rate_limiter import RateLimiter
from app.middleware import rate_limit_middleware as middleware


def adapter(client=None, **options):
    return AsyncRedisSlidingBudget(
        client or SimpleNamespace(eval=AsyncMock(return_value=[1, 4, 1001, 0])),
        **options
    )


@pytest.mark.asyncio
async def test_async_rate_budget_default_remains_local():
    assert Settings(SECRET_KEY="x" * 64).RATE_LIMIT_REDIS_ENABLED is False
    limiter = RateLimiter()
    async with limiter.redis_session(False, "invalid://never-connect"):
        assert limiter._async_budget is None
        assert (await limiter.is_allowed_async("local", 1, 60))[0]
        assert not (await limiter.is_allowed_async("local", 1, 60))[0]


@pytest.mark.asyncio
async def test_async_rate_budget_bound_cancellation_and_progress():
    entered = asyncio.Event()
    release = asyncio.Event()
    calls = []

    async def evaluate(*args):
        calls.append(args)
        if len(calls) == 2:
            entered.set()
        await release.wait()
        return [1, 4, 1001, 0]

    budget = adapter(SimpleNamespace(eval=evaluate), max_pending=2)
    tasks = [asyncio.create_task(budget.take("same", 5, 60)) for _ in range(2)]
    await asyncio.wait_for(entered.wait(), 1)
    try:
        denied = await asyncio.wait_for(
            asyncio.gather(*(budget.take("same", 5, 60) for _ in range(50))), 1
        )
        assert not any(v[0] for v in denied)
        assert len(calls) == budget.pending == 2
        tasks[0].cancel()
        with pytest.raises(asyncio.CancelledError):
            await tasks[0]
        assert budget.pending == 1
    finally:
        release.set()
        await asyncio.gather(*tasks, return_exceptions=True)
    assert budget.pending == 0
    assert (await budget.take("same", 5, 60))[0]


@pytest.mark.asyncio
async def test_async_rate_budget_deadline_does_not_retry_or_detach():
    finished = asyncio.Event()

    async def wait(*args):
        try:
            await asyncio.Event().wait()
        finally:
            finished.set()

    operation = AsyncMock(side_effect=wait)
    budget = adapter(SimpleNamespace(eval=operation), timeout_seconds=0.01)
    allowed, info = await asyncio.wait_for(budget.take("owner", 5, 60), 1)
    assert not allowed and info["retry_after"] == 1
    assert finished.is_set() and budget.pending == 0 and operation.await_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failure", [ConnectionError, TimeoutError, OSError, ValueError]
)
async def test_async_rate_budget_uncertainty_never_falls_back(failure):
    client = SimpleNamespace(eval=AsyncMock(side_effect=failure("private diagnostic")))
    limiter = RateLimiter()
    limiter._async_budget = adapter(client)
    allowed, info = await limiter.is_allowed_async("private:person", 5, 60)
    assert not allowed and info["remaining"] == 0 and info["retry_after"] == 1
    assert client.eval.await_count == 1 and not limiter._local.entries
    assert "private" not in str(info)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "value",
    [
        None,
        [],
        [1, 4, 1001],
        [True, 4, 1001, 0],
        [2, 4, 1001, 0],
        [1, 6, 1001, 0],
        [1, 4, 1001, 1],
        [0, 0, 1001, 0],
        [0, 1, 1001, 1],
        [0, 0, 1001, 61],
        [1, 4, 0, 0],
    ],
)
async def test_async_rate_budget_invalid_result_cannot_admit(value):
    budget = adapter(SimpleNamespace(eval=AsyncMock(return_value=value)))
    assert not (await budget.take("owner", 5, 60))[0]
    assert budget.pending == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "identity,limit,window",
    [(None, 5, 60), ("x", True, 60), ("x", 0, 60), ("x", 5, 0), ("x", 5, 2**31)],
)
async def test_async_rate_budget_invalid_policy_has_no_io(identity, limit, window):
    budget = adapter()
    with pytest.raises(ValueError):
        await budget.take(identity, limit, window)
    budget.client.eval.assert_not_awaited()


@pytest.mark.asyncio
async def test_async_rate_budget_long_identity_has_no_io():
    budget = adapter(max_identifier_length=3)
    assert not (await budget.take("long", 5, 60))[0]
    budget.client.eval.assert_not_awaited()


@pytest.mark.parametrize(
    "options",
    [
        dict(max_pending=True),
        dict(max_pending=0),
        dict(max_pending=513),
        dict(timeout_seconds=float("nan")),
        dict(timeout_seconds=0),
        dict(timeout_seconds=3),
        dict(namespace="bad space"),
        dict(max_identifier_length=False),
    ],
)
def test_async_rate_budget_configuration_bounds(options):
    with pytest.raises(ValueError):
        adapter(**options)


@pytest.mark.asyncio
@pytest.mark.parametrize("abort", [False, True])
async def test_async_rate_budget_lifecycle_closes_on_error(monkeypatch, abort):
    client = SimpleNamespace(
        eval=AsyncMock(return_value=[1, 4, 1001, 0]), aclose=AsyncMock()
    )
    monkeypatch.setattr(Redis, "from_url", lambda *args, **kwargs: client)
    limiter = RateLimiter()
    try:
        async with limiter.redis_session(True, "redis://unused/0"):
            assert (await limiter.is_allowed_async("owner", 5, 60))[0]
            if abort:
                raise RuntimeError("abort")
    except RuntimeError:
        assert abort
    assert limiter._async_budget is None
    client.aclose.assert_awaited_once()


@pytest.mark.asyncio
async def test_async_rate_budget_second_owner_does_not_replace_first(monkeypatch):
    first = SimpleNamespace(aclose=AsyncMock())
    second = SimpleNamespace(aclose=AsyncMock())
    clients = iter([first, second])
    monkeypatch.setattr(Redis, "from_url", lambda *args, **kwargs: next(clients))
    limiter = RateLimiter()
    async with limiter.redis_session(True, "redis://unused/0"):
        active = limiter._async_budget
        with pytest.raises(RuntimeError):
            async with limiter.redis_session(True, "redis://unused/0"):
                pytest.fail("second owner accepted")
        assert limiter._async_budget is active
        second.aclose.assert_awaited_once()
        first.aclose.assert_not_awaited()
    first.aclose.assert_awaited_once()


@pytest.mark.asyncio
async def test_async_rate_budget_never_calls_legacy_blocking_client():
    class Blocking:
        def __getattr__(self, name):
            pytest.fail("blocking Redis on event loop")

    limiter = RateLimiter(Blocking())
    assert (await limiter.is_allowed_async("owner", 1, 60))[0]
    assert not (await limiter.is_allowed_async("owner", 1, 60))[0]


@asynccontextmanager
async def http_budget(monkeypatch, budget):
    limiter = RateLimiter()
    limiter._async_budget = budget
    monkeypatch.setattr(middleware, "rate_limiter", limiter)
    calls = []

    async def endpoint(request):
        calls.append(request.url.path)
        return JSONResponse({"ok": True})

    app = Starlette(
        routes=[Route("/{path:path}", endpoint, methods=["GET", "POST", "OPTIONS"])]
    )
    app.add_middleware(middleware.RateLimitMiddleware)
    async with AsyncClient(
        transport=ASGITransport(app=app, client=("192.0.2.175", 1)),
        base_url="http://test",
    ) as client:
        yield client, calls, limiter


@pytest.mark.asyncio
async def test_async_rate_budget_outage_http_contract_and_exemptions(monkeypatch):
    budget = adapter(SimpleNamespace(eval=AsyncMock(side_effect=ConnectionError())))
    async with http_budget(monkeypatch, budget) as (client, calls, limiter):
        response = await client.post("/api/v1/auth/login")
        assert response.status_code == 429 and response.headers["Retry-After"] == "1"
        assert response.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
        assert (
            response.headers["X-RateLimit-Limit"] == "5"
            and not calls
            and not limiter._local.entries
        )
        assert (await client.get("/health")).status_code == 200
        budget.client.eval.assert_awaited_once()


@pytest.fixture
async def native_budget():
    selected = os.environ.get("TEST_RATE_REDIS_URL")
    if not selected:
        pytest.skip("Explicit TEST_RATE_REDIS_URL required")
    parsed = urlparse(selected)
    if (
        parsed.scheme != "redis"
        or parsed.hostname not in ("127.0.0.1", "localhost")
        or parsed.path != "/15"
    ):
        pytest.fail("Loopback Redis test database /15 required")
    namespace = "test.rate175." + uuid4().hex
    clients = [Redis.from_url(selected, max_connections=64) for _ in range(2)]
    try:
        await clients[0].ping()
        yield clients, namespace
    finally:
        async for key in clients[0].scan_iter(match=namespace + ":*"):
            await clients[0].delete(key)
        for client in clients:
            await client.aclose()


@pytest.mark.asyncio
async def test_async_rate_budget_real_redis_two_workers_atomic_quota(native_budget):
    clients, namespace = native_budget
    budgets = [adapter(c, namespace=namespace, max_pending=64) for c in clients]
    results = await asyncio.gather(
        *(budgets[i % 2].take("same:private-user", 7, 60) for i in range(50))
    )
    assert sum(a for a, _ in results) == 7
    assert sorted(v["remaining"] for a, v in results if a) == list(range(7))
    assert all(v["retry_after"] >= 1 for a, v in results if not a)
    key = budgets[0].key("same:private-user", 7, 60)
    assert await clients[0].zcard(key) == 7 and 0 < await clients[0].pttl(key) <= 60000
    assert "private-user" not in key


@pytest.mark.asyncio
async def test_async_rate_budget_real_redis_same_time_and_exact_expiry(native_budget):
    clients, namespace = native_budget
    key = namespace + ":clock"

    async def take(second, nonce):
        script = SLIDING_SCRIPT.replace(
            "redis.call('TIME')", "{'" + str(second) + "','0'}"
        )
        return await clients[0].eval(script, 1, key, 10000, 3, nonce)

    same = await asyncio.gather(*(take(1000, str(i)) for i in range(10)))
    assert sum(v[0] for v in same) == 3 and await clients[0].zcard(key) == 3
    assert (await take(900, "backwards"))[0] == 0
    assert (await take(1009, "early"))[0] == 0
    assert (await take(1010, "boundary"))[0] == 1 and await clients[0].zcard(key) == 1


@pytest.mark.asyncio
async def test_async_rate_budget_real_redis_denial_does_not_extend_expiration(
    native_budget,
):
    clients, namespace = native_budget
    budget = adapter(clients[0], namespace=namespace)
    assert (await budget.take("one", 1, 60))[0]
    key = budget.key("one", 1, 60)
    await clients[0].pexpire(key, 10000)
    assert not (await budget.take("one", 1, 60))[0]
    assert 0 < await clients[0].pttl(key) <= 10000


@pytest.mark.asyncio
async def test_async_rate_budget_real_redis_policy_identity_window_separate(
    native_budget,
):
    clients, namespace = native_budget
    budget = adapter(clients[0], namespace=namespace)
    assert (await budget.take("login:ip", 1, 60))[0]
    assert not (await budget.take("login:ip", 1, 60))[0]
    for identity, limit, window in [
        ("reset:ip", 1, 60),
        ("login:other", 1, 60),
        ("login:ip", 2, 60),
        ("login:ip", 1, 61),
    ]:
        assert (await budget.take(identity, limit, window))[0]


@pytest.mark.asyncio
async def test_async_rate_budget_real_redis_http_auth_policy_and_preflight(
    monkeypatch, native_budget
):
    clients, namespace = native_budget
    budget = adapter(clients[0], namespace=namespace)
    async with http_budget(monkeypatch, budget) as (client, calls, limiter):
        headers = {
            "Origin": "http://example.test",
            "Access-Control-Request-Method": "POST",
        }
        for _ in range(8):
            assert (
                await client.options("/api/v1/auth/login", headers=headers)
            ).status_code == 200
            assert (await client.get("/health")).status_code == 200
        for remaining in range(4, -1, -1):
            r = await client.post(
                "/api/v1/auth/login", headers={"Authorization": "Bearer rotated"}
            )
            assert (
                r.status_code == 200
                and int(r.headers["X-RateLimit-Remaining"]) == remaining
            )
        r = await client.post("/api/v1/auth/login?variant=1")
        assert r.status_code == 429 and int(r.headers["Retry-After"]) >= 1
        assert calls.count("/api/v1/auth/login") == 13 and not limiter._local.entries
        assert (await client.post("/api/v1/auth/forgot-password")).status_code == 200
        assert (await client.post("/api/v1/auth/forgot-password/")).status_code == 200
        assert (await client.post("/api/v1/auth/forgot-password")).status_code == 429


@pytest.mark.asyncio
async def test_async_rate_budget_real_redis_lost_ack_denies_without_extra_credit(
    native_budget,
):
    clients, namespace = native_budget

    async def lost(*args):
        await clients[0].eval(*args)
        raise TimeoutError("reply lost after commit")

    limiter = RateLimiter()
    limiter._async_budget = adapter(
        SimpleNamespace(eval=AsyncMock(side_effect=lost)), namespace=namespace
    )
    assert not (await limiter.is_allowed_async("owner", 1, 60))[0]
    assert not limiter._local.entries
    limiter._async_budget = adapter(clients[1], namespace=namespace)
    assert not (await limiter.is_allowed_async("owner", 1, 60))[0]
    assert await clients[1].zcard(limiter._async_budget.key("owner", 1, 60)) == 1


@pytest.mark.asyncio
async def test_async_rate_budget_real_redis_corrupt_state_denies_without_deleting(
    native_budget,
):
    clients, namespace = native_budget
    budget = adapter(clients[0], namespace=namespace)
    key = budget.key("owner", 1, 60)
    await clients[0].set(key, "unexpected-state", ex=60)
    assert not (await budget.take("owner", 1, 60))[0]
    assert await clients[0].get(key) == b"unexpected-state"


@pytest.mark.asyncio
@pytest.mark.parametrize("enabled", [False, True])
async def test_async_rate_budget_application_lifespan_wires_optional_backend(
    monkeypatch, enabled
):
    from app import main
    from app.core import rate_limiter as core

    limiter = RateLimiter()
    client = SimpleNamespace(
        eval=AsyncMock(return_value=[1, 4, 1001, 0]), aclose=AsyncMock()
    )
    monkeypatch.setattr(core, "rate_limiter", limiter)
    monkeypatch.setattr(Redis, "from_url", lambda *args, **kwargs: client)
    monkeypatch.setattr(main.settings, "RATE_LIMIT_REDIS_ENABLED", enabled)
    monkeypatch.setattr(main.settings, "TRACKING_SCHEDULER_ENABLED", False)
    monkeypatch.setattr(main, "engine", SimpleNamespace(dispose=AsyncMock()))
    async with main.lifespan(main.app):
        assert (limiter._async_budget is not None) == enabled
        assert (await limiter.is_allowed_async("owner", 5, 60))[0]
    assert limiter._async_budget is None
    assert client.aclose.await_count == int(enabled)
