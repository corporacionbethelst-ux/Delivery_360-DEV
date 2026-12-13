"""Storage pressure must never erase a charged budget or admit untracked calls."""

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


def take(limiter, key="known", strategy="sliding_window", limit=2, window=60):
    return limiter.is_allowed(key, limit, window, strategy)


@pytest.mark.parametrize("strategy", ["fixed_window", "sliding_window"])
def test_cardinality_pressure_keeps_known_budget_and_rejects_all_untracked(
    clock, strategy
):
    limiter = RateLimiter(max_local_buckets=2)
    assert take(limiter, strategy=strategy)[0]
    assert take(limiter, "second", strategy)[0]
    for i in range(1000):
        allowed, info = take(limiter, f"unknown-{i}", strategy)
        assert not allowed and info["remaining"] == 0 and info["retry_after"] >= 1
    assert len(limiter._local_storage) == len(limiter._local.expirations) == 2
    assert take(limiter, strategy=strategy)[0]
    assert not take(limiter, strategy=strategy)[0]


@pytest.mark.parametrize(
    "strategy,deadline", [("fixed_window", 1020), ("sliding_window", 1060)]
)
def test_idle_identifiers_expire_on_unrelated_traffic_at_boundary(
    clock, strategy, deadline
):
    limiter = RateLimiter(max_local_buckets=1)
    assert take(limiter, "abandoned", strategy)[0]
    clock.now = deadline - 0.01
    assert not take(limiter, "replacement", strategy)[0]
    clock.now = deadline
    assert take(limiter, "replacement", strategy)[0]
    assert len(limiter._local_storage) == len(limiter._local.expirations) == 1


def test_event_pressure_does_not_append_or_charge_denied_attempts(clock):
    limiter = RateLimiter(max_local_events=2)
    assert take(limiter, "first", limit=5)[0]
    assert take(limiter, "second", limit=5)[0]
    for _ in range(1000):
        assert not take(limiter, "first", limit=5)[0]
    assert limiter._local.event_count == 2 and len(limiter._local.expirations) == 2
    clock.now += 60
    assert take(limiter, "third", limit=5)[0]
    assert limiter._local.event_count == 1 and len(limiter._local_storage) == 1


def test_partial_expiration_frees_global_events_without_erasing_live_history(clock):
    limiter = RateLimiter(max_local_events=3)
    assert take(limiter, "first", limit=2)[0]
    clock.now += 10
    assert take(limiter, "first", limit=2)[0]
    assert take(limiter, "second", limit=1)[0]
    clock.now += 50
    assert take(limiter, "third", limit=1)[0]
    assert limiter._local.event_count == 3
    assert take(limiter, "first", limit=2)[0] is False  # Global event capacity.
    assert (
        take(limiter, "second", limit=1)[0] is False
    )  # Original budget still charged.
    clock.now += 10
    assert take(limiter, "first", limit=2)[0]


@pytest.mark.parametrize("strategy", ["fixed_window", "sliding_window"])
def test_denials_neither_extend_expiry_nor_accumulate_timers(clock, strategy):
    limiter = RateLimiter(max_local_buckets=1)
    assert take(limiter, strategy=strategy, limit=1)[0]
    deadline = limiter._local.expirations[0][0]
    for _ in range(10000):
        assert not take(limiter, strategy=strategy, limit=1)[0]
    assert len(limiter._local.expirations) == len(limiter._local_storage) == 1
    clock.now = deadline
    assert take(limiter, "other", strategy, limit=1)[0]


@pytest.mark.parametrize("strategy", ["fixed_window", "sliding_window"])
def test_clock_rollback_does_not_refill_or_recreate_old_window(clock, strategy):
    limiter = RateLimiter()
    assert take(limiter, strategy=strategy, limit=1)[0]
    clock.now -= 1000
    assert not take(limiter, strategy=strategy, limit=1)[0]
    assert not take(limiter, strategy=strategy, limit=1)[0]
    clock.now = 1060
    assert take(limiter, strategy=strategy, limit=1)[0]


def test_fractional_deadline_releases_without_rounding_loop(clock):
    clock.now = 1000.1
    limiter = RateLimiter(max_local_buckets=1)
    assert take(limiter)[0]
    clock.now = 1000.1 + 60
    assert take(limiter, "other")[0]
    assert limiter._local.event_count == 1


def test_strategy_and_policy_keys_cannot_collide(clock):
    limiter = RateLimiter()
    for key, strategy, limit, window in [
        ("id", "fixed_window", 1, 60),
        ("id", "sliding_window", 1, 60),
        ("sliding:id", "fixed_window", 1, 60),
        ("id", "sliding_window", 2, 60),
        ("id", "sliding_window", 1, 300),
    ]:
        assert take(limiter, key, strategy, limit, window)[0]
    assert len(limiter._local_storage) == len(limiter._local.expirations) == 5
    assert not take(limiter, "id", limit=1)[0]
    clock.now += 0.5
    assert not take(limiter, "id", limit=1)[0]
    assert take(limiter, "id", "fixed_window", limit=1)[1]["retry_after"] == 20


def test_unknown_strategy_keeps_existing_sliding_budget(clock):
    limiter = RateLimiter()
    assert take(limiter, strategy="unknown", limit=1)[0]
    assert not take(limiter, limit=1)[0]
    assert len(limiter._local_storage) == 1


def test_default_capacity_never_tracks_unbounded_identities(clock):
    limiter = RateLimiter()
    admitted = sum(take(limiter, f"id-{i}", limit=1)[0] for i in range(4160))
    assert admitted == 4096
    assert len(limiter._local_storage) == 4096
    assert not take(limiter, "id-0", limit=1)[0]
    clock.now += 60
    assert take(limiter, "new", limit=1)[0]
    assert len(limiter._local_storage) == 1


def test_long_identity_is_rejected_without_allocation_or_evicting_known(clock):
    limiter = RateLimiter(max_identifier_length=5)
    assert take(limiter)[0]
    for size in [6, 1000, 100000]:
        assert not take(limiter, "x" * size)[0]
        assert len(limiter._local_storage) == 1
    assert take(limiter)[0] and not take(limiter)[0]


@pytest.mark.parametrize(
    "name", ["max_local_buckets", "max_local_events", "max_identifier_length"]
)
@pytest.mark.parametrize("value", [0, -1, True, 1.5])
def test_invalid_storage_configuration_fails_early(name, value):
    with pytest.raises(ValueError):
        RateLimiter(**{name: value})


@pytest.mark.parametrize(
    "limit,window",
    [
        (0, 60),
        (-1, 60),
        (True, 60),
        (1.5, 60),
        (1, 0),
        (1, -1),
        (1, True),
        (1, 1.5),
        (2**31, 60),
        (1, 2**31),
    ],
)
def test_invalid_policy_does_not_allocate_or_change_charged_budget(
    clock, limit, window
):
    limiter = RateLimiter()
    assert take(limiter)[0]
    with pytest.raises(ValueError):
        take(limiter, limit=limit, window=window)
    assert take(limiter)[0] and not take(limiter)[0]
    assert len(limiter._local_storage) == 1


@pytest.mark.parametrize("strategy", ["fixed_window", "sliding_window"])
def test_threaded_admission_is_atomic_and_within_capacity(clock, strategy):
    limiter = RateLimiter(max_local_buckets=1, max_local_events=7)
    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(
            pool.map(lambda _: take(limiter, strategy=strategy, limit=7)[0], range(128))
        )
    assert sum(results) == 7 and len(limiter._local_storage) == 1
    assert limiter._local.event_count == (7 if strategy == "sliding_window" else 0)


class OfflineRedis:
    def __getattr__(self, name):
        def unavailable(*args, **kwargs):
            raise OSError("synthetic Redis outage")

        return unavailable


def test_event_capacity_rejects_novel_identities_without_allocating(clock):
    limiter = RateLimiter(max_local_events=1)
    assert take(limiter)[0]
    for i in range(1000):
        assert not take(limiter, f"other-{i}")[0]
    assert len(limiter._local_storage) == len(limiter._local.expirations) == 1
    assert limiter._local.event_count == 1


def test_short_window_expiration_does_not_release_a_long_window(clock):
    limiter = RateLimiter(max_local_buckets=2)
    assert take(limiter, "short", limit=1, window=60)[0]
    assert take(limiter, "long", limit=1, window=300)[0]
    clock.now += 60
    assert take(limiter, "new", limit=1, window=60)[0]
    assert not take(limiter, "long", limit=1, window=300)[0]
    assert len(limiter._local_storage) == len(limiter._local.expirations) == 2


@pytest.mark.parametrize(
    "strategy,admitted", [("fixed_window", 7), ("sliding_window", 4)]
)
def test_concurrent_novel_identities_cannot_exceed_either_cap(
    clock, strategy, admitted
):
    limiter = RateLimiter(max_local_buckets=7, max_local_events=4)
    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(
            pool.map(lambda i: take(limiter, str(i), strategy)[0], range(128))
        )
    assert sum(results) == admitted
    assert len(limiter._local_storage) == len(limiter._local.expirations) == admitted
    assert limiter._local.event_count <= 4


@pytest.mark.parametrize("invalid", [float("nan"), float("inf"), float("-inf")])
def test_invalid_clock_cannot_corrupt_or_refill_history(clock, invalid):
    limiter = RateLimiter()
    assert take(limiter, limit=1)[0]
    clock.now = invalid
    with pytest.raises(ValueError):
        take(limiter, limit=1)
    clock.now = 1000
    assert not take(limiter, limit=1)[0]
    assert limiter._local.event_count == 1


@pytest.mark.parametrize("strategy", ["fixed_window", "sliding_window"])
def test_redis_failure_uses_same_bounded_local_budget(clock, strategy):
    limiter = RateLimiter(OfflineRedis(), max_local_buckets=1)
    assert take(limiter, strategy=strategy, limit=1)[0]
    assert not take(limiter, "other", strategy, limit=1)[0]
    assert not take(limiter, strategy=strategy, limit=1)[0]


@pytest.mark.asyncio
async def test_storage_pressure_uses_existing_http_429_contract_and_cors_bypass(
    clock, monkeypatch
):
    limiter = RateLimiter(max_local_buckets=1, max_local_events=2)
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
        assert (await client.post("/api/v1/auth/forgot-password")).status_code == 200
        denied = await client.post("/api/v1/auth/login")
        assert (
            denied.status_code == 429
            and denied.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
        )
        assert (
            int(denied.headers["Retry-After"]) >= 1
            and denied.headers["X-RateLimit-Remaining"] == "0"
        )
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
        assert (await client.post("/api/v1/auth/forgot-password")).status_code == 200
        assert (await client.post("/api/v1/auth/forgot-password")).status_code == 429
        assert "/api/v1/auth/login" not in calls and limiter._local.event_count == 2
        clock.now += 300
        assert (await client.post("/api/v1/auth/login")).status_code == 200
        assert len(limiter._local_storage) == 1 and limiter._local.event_count == 1
