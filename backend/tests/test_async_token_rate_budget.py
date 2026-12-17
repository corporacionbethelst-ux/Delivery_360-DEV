"""Atomic integer token debt; loopback Redis fixtures never flush shared state."""

import asyncio
import random
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from app.core.async_rate_budget import AsyncRedisSlidingBudget
from app.core.rate_limiter import RateLimiter
from tests.test_async_rate_budget import native_budget, http_budget  # noqa: F401
from tests.test_async_fixed_rate_budget import ClockRedis
from tests.redis_model_observation import ObservedClockRedis


def fixture(native):
    clients, namespace = native
    clock = SimpleNamespace(ms=600000)
    return (
        clients,
        clock,
        [
            AsyncRedisSlidingBudget(ClockRedis(c, clock), namespace=namespace)
            for c in clients
        ],
    )


@pytest.mark.asyncio
async def test_async_token_local_default_and_owned_routing(monkeypatch):
    from app.core import rate_limiter as core

    monkeypatch.setattr(core, "time", SimpleNamespace(time=lambda: 600.0))
    limiter = RateLimiter()
    async with limiter.redis_session(False, "invalid://never-used"):
        assert (await limiter.is_allowed_async("one", 1, 60, "token_bucket"))[0]
        assert not (await limiter.is_allowed_async("one", 1, 60, "token_bucket"))[0]
    owned = SimpleNamespace(take_token=AsyncMock(return_value=(False, {"token": True})))
    limiter._async_budget = owned
    assert await limiter.is_allowed_async("two", 5, 60, "token_bucket") == (
        False,
        {"token": True},
    )
    owned.take_token.assert_awaited_once_with("two", 5, 60)
    assert len(limiter._local.entries) == 1


@pytest.mark.asyncio
async def test_async_token_three_strategies_share_admission_and_cancellation():
    entered, release = asyncio.Event(), asyncio.Event()
    calls = []

    async def evaluate(*args):
        calls.append(args)
        if len(calls) == 3:
            entered.set()
        await release.wait()
        return [1, 4, 660, 0]

    budget = AsyncRedisSlidingBudget(SimpleNamespace(eval=evaluate), max_pending=3)
    tasks = [
        asyncio.create_task(take("one", 5, 60))
        for take in (budget.take, budget.take_fixed, budget.take_token)
    ]
    await asyncio.wait_for(entered.wait(), 1)
    try:
        for take in (budget.take, budget.take_fixed, budget.take_token):
            assert not (await take("other", 5, 60))[0]
        assert len(calls) == budget.pending == 3
        tasks[2].cancel()
        with pytest.raises(asyncio.CancelledError):
            await tasks[2]
        assert budget.pending == 2
    finally:
        release.set()
        await asyncio.gather(*tasks, return_exceptions=True)
    assert budget.pending == 0


@pytest.mark.asyncio
async def test_async_token_deadline_does_not_detach_or_retry():
    stopped = asyncio.Event()

    async def wait(*args):
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()

    operation = AsyncMock(side_effect=wait)
    budget = AsyncRedisSlidingBudget(
        SimpleNamespace(eval=operation), timeout_seconds=0.01
    )
    assert not (await budget.take_token("one", 5, 60))[0]
    assert stopped.is_set() and budget.pending == 0 and operation.await_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failure", [ConnectionError, TimeoutError, ValueError, OSError]
)
async def test_async_token_uncertainty_never_uses_local_credit(failure):
    limiter = RateLimiter()
    operation = AsyncMock(side_effect=failure("private diagnostic"))
    limiter._async_budget = AsyncRedisSlidingBudget(SimpleNamespace(eval=operation))
    allowed, info = await limiter.is_allowed_async("private:one", 5, 60, "token_bucket")
    assert not allowed and info["retry_after"] == 1 and info["remaining"] == 0
    assert not limiter._local.entries and operation.await_count == 1
    assert "private" not in str(info)


@pytest.mark.asyncio
@pytest.mark.parametrize("reply", [[2, 4, 660, 0], [True, 4, 660, 0], [0, 1, 660, 1]])
async def test_async_token_invalid_reply_fails_closed(reply):
    budget = AsyncRedisSlidingBudget(
        SimpleNamespace(eval=AsyncMock(return_value=reply))
    )
    assert not (await budget.take_token("one", 5, 60))[0]
    assert budget.pending == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("limit,window", [(True, 60), (0, 60), (1, 0), (2**31, 60)])
async def test_async_token_policy_validation_precedes_io(limit, window):
    operation = AsyncMock()
    budget = AsyncRedisSlidingBudget(SimpleNamespace(eval=operation))
    with pytest.raises(ValueError):
        await budget.take_token("one", limit, window)
    operation.assert_not_awaited()


@pytest.mark.asyncio
async def test_async_token_identity_bound_precedes_io():
    operation = AsyncMock()
    budget = AsyncRedisSlidingBudget(
        SimpleNamespace(eval=operation), max_identifier_length=2
    )
    assert not (await budget.take_token("long", 5, 60))[0]
    operation.assert_not_awaited()


@pytest.mark.asyncio
async def test_async_token_real_redis_two_workers_exact_burst(native_budget):
    clients, clock, budgets = fixture(native_budget)
    results = await asyncio.gather(
        *(budgets[i % 2].take_token("one", 7, 60) for i in range(50))
    )
    assert sum(a for a, _ in results) == 7
    assert sorted(info["remaining"] for a, info in results if a) == list(range(7))
    assert all(info["reset"] == 660 for _, info in results if info["remaining"] == 0)
    key = budgets[0].token_key("one", 7, 60)
    assert await clients[0].hgetall(key) == {
        b"debt": b"420000",
        b"checked_ms": b"600000",
    }
    assert 0 < await clients[0].pttl(key) <= 60000


@pytest.mark.asyncio
async def test_async_token_real_redis_fractional_boundary_no_denial_mutation(
    native_budget,
):
    clients, clock, budgets = fixture(native_budget)
    b = budgets[0]
    for _ in range(3):
        assert (await b.take_token("one", 3, 10))[0]
    key = b.token_key("one", 3, 10)
    original = await clients[0].hgetall(key)
    ttl = await clients[0].pttl(key)
    clock.ms += 3333
    denied, info = await b.take_token("one", 3, 10)
    assert not denied and info["retry_after"] == 1
    assert await clients[0].hgetall(key) == original
    assert 0 < await clients[0].pttl(key) <= ttl
    clock.ms += 1
    assert (await b.take_token("one", 3, 10))[0]
    assert await clients[0].hget(key, "debt") == b"29998"
    assert not (await b.take_token("one", 3, 10))[0]
    clock.ms = 620000
    allowed, info = await b.take_token("one", 3, 10)
    assert allowed and info["remaining"] == 2


@pytest.mark.asyncio
async def test_async_token_real_redis_backwards_clock_keeps_state_and_ttl(
    native_budget,
):
    clients, clock, budgets = fixture(native_budget)
    b = budgets[0]
    assert (await b.take_token("one", 3, 60))[0]
    key = b.token_key("one", 3, 60)
    original = await clients[0].hgetall(key)
    ttl = await clients[0].pttl(key)
    clock.ms -= 1
    allowed, info = await b.take_token("one", 3, 60)
    assert not allowed and info["retry_after"] == 1
    assert await clients[0].hgetall(key) == original
    assert 0 < await clients[0].pttl(key) <= ttl


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "state",
    [
        {"debt": "1"},
        {"checked_ms": "600000"},
        {"other": "1"},
        {"debt": "-1", "checked_ms": "600000"},
        {"debt": "1.5", "checked_ms": "600000"},
        {"debt": "01", "checked_ms": "600000"},
        {"debt": "999999999999999999999999999999", "checked_ms": "600000"},
        {"debt": "300001", "checked_ms": "600000"},
        {"debt": "1", "checked_ms": "nan"},
        {"debt": "1", "checked_ms": "600000", "extra": "1"},
    ],
)
async def test_async_token_real_redis_corrupt_state_is_not_repaired(
    native_budget, state
):
    clients, clock, budgets = fixture(native_budget)
    b = budgets[0]
    key = b.token_key("one", 5, 60)
    await clients[0].hset(key, mapping=state)
    await clients[0].pexpire(key, 60000)
    original = await clients[0].hgetall(key)
    ttl = await clients[0].pttl(key)
    assert not (await b.take_token("one", 5, 60))[0]
    assert await clients[0].hgetall(key) == original
    assert 0 < await clients[0].pttl(key) <= ttl


@pytest.mark.asyncio
async def test_async_token_real_redis_wrong_type_is_not_replaced(native_budget):
    clients, clock, budgets = fixture(native_budget)
    key = budgets[0].token_key("one", 5, 60)
    await clients[0].set(key, "original", px=60000)
    assert not (await budgets[0].take_token("one", 5, 60))[0]
    assert await clients[0].get(key) == b"original"


@pytest.mark.asyncio
async def test_async_token_real_redis_strategy_namespace_and_policy_isolation(
    native_budget,
):
    clients, clock, budgets = fixture(native_budget)
    b = budgets[0]
    other = AsyncRedisSlidingBudget(
        ClockRedis(clients[1], clock), namespace=b.namespace + ":token"
    )
    assert (await b.take("one", 1, 60))[0]
    assert (await b.take_fixed("one", 1, 60))[0]
    assert (await b.take_token("one", 1, 60))[0]
    assert (await other.take("one", 1, 60))[0]
    assert (await b.take_token("one", 2, 60))[0]
    keys = [
        b.key("one", 1, 60),
        b.fixed_key("one", 1, 60),
        b.token_key("one", 1, 60),
        other.key("one", 1, 60),
        b.token_key("one", 2, 60),
    ]
    assert len(set(keys)) == 5 and all("one" not in key for key in keys)
    assert [await clients[0].type(key) for key in keys] == [
        b"zset",
        b"hash",
        b"hash",
        b"zset",
        b"hash",
    ]


@pytest.mark.asyncio
async def test_async_token_real_redis_committed_lost_ack_is_not_replayed(native_budget):
    clients, clock, budgets = fixture(native_budget)
    real = budgets[0].client
    calls = 0

    async def lose(*args):
        nonlocal calls
        calls += 1
        await real.eval(*args)
        raise ConnectionError("lost acknowledgement")

    budgets[0].client = SimpleNamespace(eval=lose)
    assert not (await budgets[0].take_token("one", 1, 60))[0]
    assert not (await budgets[1].take_token("one", 1, 60))[0]
    assert calls == 1


@pytest.mark.asyncio
async def test_async_token_real_redis_server_time_and_expiry(native_budget):
    clients, namespace = native_budget
    b = AsyncRedisSlidingBudget(clients[0], namespace=namespace)
    assert (await b.take_token("one", 1, 1))[0]
    key = b.token_key("one", 1, 1)
    state = await clients[0].hgetall(key)
    sec, micros = await clients[0].time()
    assert 0 <= sec * 1000 + micros // 1000 - int(state[b"checked_ms"]) < 1000
    await clients[0].pexpire(key, 1)
    await asyncio.sleep(0.01)
    assert not await clients[0].exists(key)
    assert (await b.take_token("one", 1, 1))[0]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "limit,window",
    [
        (1, 60),
        (3, 60),
        (999983, 999979),
        (2**31 - 1, 60),
        (2**31 - 1, 2**31 - 1),
        (1, 2**31 - 1),
    ],
)
async def test_async_token_real_redis_integer_reference_large_policy(
    native_budget, limit, window
):
    clients, clock, budgets = fixture(native_budget)
    b = budgets[0]
    b.client = ObservedClockRedis(clients[0], clock)
    cost = window * 1000
    capacity = limit * cost
    key = b.token_key("one", limit, window)
    debt = capacity
    checked = clock.ms
    await clients[0].hset(key, mapping={"debt": str(debt), "checked_ms": str(checked)})
    await clients[0].pexpire(key, cost)
    rng = random.Random(177)
    for step in range(150):
        clock.ms += rng.randrange(10)
        actual = max(0, debt - (clock.ms - checked) * limit)
        allowed = actual + cost <= capacity
        charged = actual + cost if allowed else actual
        remaining = (capacity - charged) // cost
        reset = -(-(clock.ms * limit + charged) // (limit * 1000))
        retry = (
            None
            if allowed
            else max(1, -(-(actual + cost - capacity) // (limit * 1000)))
        )
        assert await b.take_token("one", limit, window) == (
            allowed,
            dict(
                limit=limit,
                remaining=remaining if allowed else 0,
                reset=reset,
                retry_after=retry,
            ),
        ), (step, b.client.last_observation)
        if allowed:
            debt, checked = charged, clock.ms
            assert await clients[0].hget(key, "debt") == str(debt).encode()


@pytest.mark.asyncio
async def test_async_token_real_redis_http_429_headers_and_preflight(
    native_budget, monkeypatch
):
    clients, namespace = native_budget
    clock = SimpleNamespace(ms=600000)
    b = AsyncRedisSlidingBudget(ClockRedis(clients[0], clock), namespace=namespace)
    async with http_budget(monkeypatch, b) as (client, calls, limiter):
        original = limiter.is_allowed_async

        async def token(
            identifier, max_requests=100, window_seconds=60, strategy="sliding_window"
        ):
            return await original(
                identifier, max_requests, window_seconds, "token_bucket"
            )

        monkeypatch.setattr(limiter, "is_allowed_async", token)
        for _ in range(5):
            assert (await client.post("/api/v1/auth/login")).status_code == 200
        response = await client.post("/api/v1/auth/login")
        assert response.status_code == 429
        assert response.headers["Retry-After"] == "12"
        assert response.headers["X-RateLimit-Remaining"] == "0"
        assert response.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
        before = len(calls)
        assert (
            await client.options(
                "/api/v1/auth/login",
                headers={
                    "Origin": "https://example.test",
                    "Access-Control-Request-Method": "POST",
                },
            )
        ).status_code == 200
        assert len(calls) == before + 1


@pytest.mark.asyncio
@pytest.mark.parametrize("offset", [-1, 0, 1])
async def test_async_token_real_redis_large_integer_boundary_no_float_credit(
    native_budget, offset
):
    clients, clock, budgets = fixture(native_budget)
    b = budgets[0]
    limit = window = 2**31 - 1
    cost = window * 1000
    capacity = limit * cost
    debt = capacity - cost + offset
    key = b.token_key("one", limit, window)
    await clients[0].hset(key, mapping={"debt": str(debt), "checked_ms": str(clock.ms)})
    original = await clients[0].hgetall(key)
    allowed, info = await b.take_token("one", limit, window)
    assert allowed is (offset <= 0) and info["remaining"] == 0
    if offset > 0:
        # A double-only debt implementation admits here despite one unit deficit.
        assert float(debt) + float(cost) <= float(capacity)
        assert info["retry_after"] == 1
        assert await clients[0].hgetall(key) == original
    else:
        assert await clients[0].hget(key, "debt") == str(debt + cost).encode()


@pytest.mark.asyncio
async def test_async_token_real_redis_cancel_after_commit_does_not_restore_credit(
    native_budget,
):
    clients, clock, budgets = fixture(native_budget)
    committed = asyncio.Event()
    real = budgets[0].client

    async def wait_after_commit(*args):
        await real.eval(*args)
        committed.set()
        await asyncio.Event().wait()

    budgets[0].client = SimpleNamespace(eval=wait_after_commit)
    task = asyncio.create_task(budgets[0].take_token("one", 1, 60))
    await asyncio.wait_for(committed.wait(), 1)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert budgets[0].pending == 0
    assert not (await budgets[1].take_token("one", 1, 60))[0]
