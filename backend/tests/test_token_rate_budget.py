"""Real local token accounting, continuous replenishment and bounded failover."""

from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

from app.core import rate_limiter as core
from app.core.rate_limiter import RateLimiter
from app.middleware import rate_limit_middleware as middleware
from app.middleware.rate_limit_middleware import RateLimitMiddleware


@pytest.fixture
def clock(monkeypatch):
    state = SimpleNamespace(now=1000.0)
    monkeypatch.setattr(core, "time", SimpleNamespace(time=lambda: state.now))
    return state


def take(limiter, key="known", limit=2, window=60):
    return limiter.is_allowed(key, limit, window, "token_bucket")


@pytest.mark.parametrize("limit,window", [(1, 60), (2, 60), (3, 1), (5, 60), (8, 1)])
def test_token_budget_counts_burst_then_rejects_with_retry(clock, limit, window):
    limiter = RateLimiter()
    for remaining in range(limit - 1, -1, -1):
        allowed, info = take(limiter, limit=limit, window=window)
        assert (
            allowed and info["remaining"] == remaining and info["retry_after"] is None
        )
    allowed, info = take(limiter, limit=limit, window=window)
    assert not allowed and info["remaining"] == 0 and info["retry_after"] >= 1
    assert info["reset"] == 1000 + window
    status = limiter.local_storage_status()
    assert (
        status["retained_token_budgets"]
        == status["retained_budgets"]
        == status["retained_timers"]
        == 1
    )
    assert status["retained_events"] == 0


@pytest.mark.parametrize("limit,window,step", [(2, 60, 30), (5, 60, 12), (8, 1, 0.125)])
def test_token_refill_only_admits_available_credit_not_previous_elapsed_time(
    clock, limit, window, step
):
    limiter = RateLimiter()
    for _ in range(limit):
        assert take(limiter, limit=limit, window=window)[0]
    clock.now += step
    assert take(limiter, limit=limit, window=window)[0]
    for _ in range(100):
        assert not take(limiter, limit=limit, window=window)[0]
    clock.now += step
    assert take(limiter, limit=limit, window=window)[0]
    assert not take(limiter, limit=limit, window=window)[0]


def test_fractional_credit_is_carried_over_many_replenishments(clock):
    limiter = RateLimiter()
    for _ in range(8):
        assert take(limiter, limit=8, window=1)[0]
    for i in range(1, 257):
        clock.now = 1000 + i / 8
        assert take(limiter, limit=8, window=1)[0]
        assert not take(limiter, limit=8, window=1)[0]
        assert limiter.local_storage_status()["retained_timers"] == 1


def test_nonbinary_credit_is_never_rounded_into_an_extra_token(clock):
    clock.now = 0.0
    limiter = RateLimiter()
    for _ in range(3):
        assert take(limiter, limit=3, window=1)[0]
    clock.now = 1 / 3
    assert not take(limiter, limit=3, window=1)[0]
    clock.now = 0.333333335
    assert take(limiter, limit=3, window=1)[0]
    assert not take(limiter, limit=3, window=1)[0]


@pytest.mark.parametrize("limit,window", [(1, 60), (2, 60), (5, 60), (8, 1)])
def test_fully_refilled_idle_bucket_releases_its_slot(clock, limit, window):
    limiter = RateLimiter(max_local_buckets=1)
    assert take(limiter, limit=limit, window=window)[0]
    clock.now += window / limit - 0.001
    assert not take(limiter, "other", limit, window)[0]
    clock.now = 1000 + window / limit
    assert take(limiter, "other", limit, window)[0]
    assert limiter.local_storage_status()["retained_budgets"] == 1


def test_early_timer_cannot_erase_later_token_consumption(clock):
    limiter = RateLimiter(max_local_buckets=1)
    assert take(limiter, limit=5)[0]
    clock.now = 1006.0
    assert take(limiter, limit=5)[0]
    clock.now = 1012.0
    assert not take(limiter, "other", limit=5)[0]
    assert limiter._local.expirations[0][0] == 1024.0
    clock.now = 1023.99
    assert not take(limiter, "other", limit=5)[0]
    clock.now = 1024.0
    assert take(limiter, "other", limit=5)[0]


def test_denials_and_partial_refills_never_accumulate_timers(clock):
    limiter = RateLimiter()
    assert take(limiter, limit=1)[0]
    for _ in range(10000):
        assert not take(limiter, limit=1)[0]
    before = limiter.local_storage_status()
    for i in range(1, 600):
        clock.now = 1000 + i / 10
        assert not take(limiter, limit=1)[0]
    assert limiter.local_storage_status() == before
    clock.now = 1060.0
    assert take(limiter, limit=1)[0]


@pytest.mark.parametrize("rollback", [0.5, 1000])
def test_clock_rollback_cannot_refill_spent_tokens(clock, rollback):
    limiter = RateLimiter()
    for _ in range(2):
        assert take(limiter)[0]
    clock.now -= rollback
    assert not take(limiter)[0]
    clock.now = 1000.0
    assert not take(limiter)[0]
    clock.now = 1030.0
    assert take(limiter)[0]
    assert not take(limiter)[0]


@pytest.mark.parametrize("invalid", [float("nan"), float("inf"), float("-inf")])
def test_invalid_clock_preserves_token_history(clock, invalid):
    limiter = RateLimiter()
    assert take(limiter, limit=1)[0]
    before = limiter.local_storage_status()
    clock.now = invalid
    with pytest.raises(ValueError):
        take(limiter, limit=1)
    clock.now = 1000.0
    assert not take(limiter, limit=1)[0]
    assert limiter.local_storage_status() == before


def test_all_three_strategies_share_the_same_capacity_without_key_collisions(clock):
    limiter = RateLimiter(max_local_buckets=3, max_local_events=1)
    for kind in ["sliding_window", "fixed_window", "token_bucket"]:
        assert limiter.is_allowed("same", 1, 60, kind)[0]
        assert not limiter.is_allowed("same", 1, 60, kind)[0]
    assert not take(limiter, "new")[0]
    status = limiter.local_storage_status()
    assert (
        status["retained_budgets"] == status["retained_timers"] == 3
        and status["retained_events"] == 1
    )


def test_sliding_event_pressure_does_not_reject_constant_space_token_budget(clock):
    limiter = RateLimiter(max_local_events=1)
    assert limiter.is_allowed("slide", 1, 60)[0]
    assert take(limiter)[0] and take(limiter)[0] and not take(limiter)[0]
    assert limiter.local_storage_status()["retained_events"] == 1


def test_token_cap_rejects_new_identities_without_erasing_known_credit(clock):
    limiter = RateLimiter(max_local_buckets=2)
    assert take(limiter)[0] and take(limiter, "second")[0]
    for i in range(1000):
        assert not take(limiter, f"new-{i}")[0]
    assert take(limiter)[0] and not take(limiter)[0]
    assert limiter.local_storage_status()["retained_timers"] == 2


def test_token_identity_length_bound_does_not_allocate_or_reset_known_state(clock):
    limiter = RateLimiter(max_identifier_length=5)
    assert take(limiter)[0]
    for size in [6, 1000, 100000]:
        assert not take(limiter, "x" * size)[0]
    assert take(limiter)[0] and not take(limiter)[0]
    assert limiter.local_storage_status()["retained_budgets"] == 1


@pytest.mark.parametrize(
    "limit,window", [(2**31 - 1, 1), (1, 2**31 - 1), (2**31 - 1, 2**31 - 1)]
)
def test_large_valid_policies_keep_exact_counters_without_event_logs(
    clock, limit, window
):
    limiter = RateLimiter()
    allowed, info = take(limiter, limit=limit, window=window)
    assert allowed and info["remaining"] == limit - 1
    assert limiter.local_storage_status()["retained_events"] == 0


class OfflineRedis:
    def hgetall(self, *args):
        raise OSError("synthetic Redis outage")


@pytest.mark.parametrize("limit", [1, 2, 5])
def test_redis_outage_cannot_turn_token_policy_into_unlimited_admission(clock, limit):
    limiter = RateLimiter(OfflineRedis(), max_local_buckets=1)
    for _ in range(limit):
        assert take(limiter, limit=limit)[0]
    assert not take(limiter, limit=limit)[0]
    assert not take(limiter, "other", limit=limit)[0]
    assert limiter.local_storage_status()["retained_token_budgets"] == 1


def test_token_burst_admission_is_atomic_across_threads(clock):
    limiter = RateLimiter()
    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(lambda _: take(limiter, limit=7)[0], range(128)))
    assert sum(results) == 7
    assert limiter.local_storage_status()["retained_budgets"] == 1


def test_concurrent_token_identities_cannot_exceed_shared_storage(clock):
    limiter = RateLimiter(max_local_buckets=7)
    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(lambda i: take(limiter, str(i), 1)[0], range(128)))
    assert sum(results) == 7
    assert (
        limiter.local_storage_status()["retained_budgets"]
        == limiter.local_storage_status()["retained_timers"]
        == 7
    )


@pytest.mark.asyncio
async def test_token_policy_has_real_http_retry_and_preserves_exemptions(
    clock, monkeypatch
):
    class TokenPolicy(RateLimiter):
        def is_allowed(
            self,
            identifier,
            max_requests=100,
            window_seconds=60,
            strategy="sliding_window",
        ):
            return super().is_allowed(
                identifier, max_requests, window_seconds, "token_bucket"
            )

    limiter = TokenPolicy()
    monkeypatch.setattr(middleware, "rate_limiter", limiter)
    calls = []

    async def endpoint(request):
        calls.append(request.url.path)
        return JSONResponse({"ok": True})

    app = Starlette(
        routes=[Route("/{path:path}", endpoint, methods=["GET", "POST", "OPTIONS"])]
    )
    app.add_middleware(RateLimitMiddleware)
    async with AsyncClient(
        transport=ASGITransport(app=app, client=("192.0.2.1", 1)),
        base_url="http://test",
    ) as client:
        for _ in range(5):
            assert (await client.post("/api/v1/auth/login")).status_code == 200
        denied = await client.post("/api/v1/auth/login")
        assert (
            denied.status_code == 429
            and denied.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
        )
        assert (
            denied.headers["Retry-After"] == "12"
            and denied.headers["X-RateLimit-Remaining"] == "0"
        )
        before = limiter.local_storage_status()
        assert (await client.get("/health")).status_code == 200
        assert (
            await client.options(
                "/any",
                headers={
                    "Origin": "https://example.com",
                    "Access-Control-Request-Method": "POST",
                },
            )
        ).status_code == 200
        assert limiter.local_storage_status() == before
        clock.now = 1012.0
        assert (await client.post("/api/v1/auth/login")).status_code == 200
        assert (await client.post("/api/v1/auth/login")).status_code == 429
        assert len([p for p in calls if p == "/api/v1/auth/login"]) == 6
