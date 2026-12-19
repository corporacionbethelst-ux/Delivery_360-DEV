"""Shared fixed-window admission, owned Redis state and fail-closed boundaries."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from app.core.async_rate_budget import AsyncRedisSlidingBudget
from app.core.rate_limiter import RateLimiter
from tests.test_async_rate_budget import native_budget, http_budget  # noqa: F401


class ClockRedis:
    """Control only TIME; all data and Lua operations still run on real Redis."""

    def __init__(self, client, clock):
        self.client = client
        self.clock = clock

    async def eval(self, script, *args):
        second, micros = divmod(self.clock.ms, 1000)
        frozen = "{'" + str(second) + "','" + str(micros * 1000) + "'}"
        return await self.client.eval(
            script.replace("redis.call('TIME')", frozen), *args
        )


def fixed_fixture(native, *, timeout_seconds=0.25):
    clients, namespace = native
    clock = SimpleNamespace(ms=600000)
    return (
        clients,
        clock,
        [
            AsyncRedisSlidingBudget(
                ClockRedis(c, clock),
                namespace=namespace,
                timeout_seconds=timeout_seconds,
            )
            for c in clients
        ],
    )


@pytest.mark.asyncio
async def test_async_fixed_local_default_is_preserved(monkeypatch):
    from app.core import rate_limiter as core

    monkeypatch.setattr(core, "time", SimpleNamespace(time=lambda: 600.0))
    limiter = RateLimiter()
    async with limiter.redis_session(False, "invalid://never-used"):
        assert (await limiter.is_allowed_async("owner", 2, 60, "fixed_window"))[0]
        assert (await limiter.is_allowed_async("owner", 2, 60, "fixed_window"))[0]
        allowed, info = await limiter.is_allowed_async("owner", 2, 60, "fixed_window")
        assert not allowed and info == dict(
            limit=2, remaining=0, reset=660, retry_after=60
        )


@pytest.mark.asyncio
async def test_async_fixed_routing_uses_owned_async_budget_without_local_credit():
    limiter = RateLimiter()
    budget = SimpleNamespace(
        take_fixed=AsyncMock(return_value=(False, {"fixed": True})),
        take=AsyncMock(return_value=(True, {"sliding": True})),
    )
    limiter._async_budget = budget
    assert await limiter.is_allowed_async("one", 5, 60, "fixed_window") == (
        False,
        {"fixed": True},
    )
    budget.take_fixed.assert_awaited_once_with("one", 5, 60)
    assert await limiter.is_allowed_async("one", 5, 60) == (True, {"sliding": True})
    assert not limiter._local.entries


@pytest.mark.asyncio
async def test_async_fixed_and_sliding_share_one_reservation_and_cancellation_bound():
    entered = asyncio.Event()
    release = asyncio.Event()
    calls = []

    async def evaluate(*args):
        calls.append(args)
        if len(calls) == 2:
            entered.set()
        await release.wait()
        return [1, 4, 660, 0]

    budget = AsyncRedisSlidingBudget(SimpleNamespace(eval=evaluate), max_pending=2)
    tasks = [
        asyncio.create_task(budget.take_fixed("one", 5, 60)),
        asyncio.create_task(budget.take("two", 5, 60)),
    ]
    await asyncio.wait_for(entered.wait(), 1)
    try:
        assert not (await budget.take_fixed("three", 5, 60))[0]
        assert not (await budget.take("four", 5, 60))[0]
        assert len(calls) == budget.pending == 2
        tasks[0].cancel()
        with pytest.raises(asyncio.CancelledError):
            await tasks[0]
        assert budget.pending == 1
    finally:
        release.set()
        await asyncio.gather(*tasks, return_exceptions=True)
    assert budget.pending == 0 and len(calls) == 2


@pytest.mark.asyncio
async def test_async_fixed_deadline_leaves_no_detached_work_or_retry():
    finished = asyncio.Event()

    async def wait(*args):
        try:
            await asyncio.Event().wait()
        finally:
            finished.set()

    operation = AsyncMock(side_effect=wait)
    budget = AsyncRedisSlidingBudget(
        SimpleNamespace(eval=operation), timeout_seconds=0.01
    )
    assert not (await asyncio.wait_for(budget.take_fixed("one", 5, 60), 1))[0]
    assert finished.is_set() and budget.pending == 0 and operation.await_count == 1
    budget.client = SimpleNamespace(eval=AsyncMock(return_value=[1, 4, 660, 0]))
    assert (await budget.take("other", 5, 60))[0]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failure", [ConnectionError, TimeoutError, ValueError, OSError]
)
async def test_async_fixed_uncertainty_never_uses_alternative_credit(failure):
    limiter = RateLimiter()
    operation = AsyncMock(side_effect=failure("private diagnostic"))
    limiter._async_budget = AsyncRedisSlidingBudget(SimpleNamespace(eval=operation))
    allowed, info = await limiter.is_allowed_async(
        "private:owner", 5, 60, "fixed_window"
    )
    assert not allowed and info["retry_after"] == 1 and info["remaining"] == 0
    assert not limiter._local.entries and operation.await_count == 1
    assert "private" not in str(info)


@pytest.mark.asyncio
async def test_async_fixed_bad_reply_cannot_admit():
    budget = AsyncRedisSlidingBudget(
        SimpleNamespace(eval=AsyncMock(return_value=[2, 4, 660, 0]))
    )
    assert not (await budget.take_fixed("one", 5, 60))[0]
    assert budget.pending == 0


@pytest.mark.asyncio
async def test_async_fixed_identity_bound_rejects_before_io():
    operation = AsyncMock()
    budget = AsyncRedisSlidingBudget(
        SimpleNamespace(eval=operation), max_identifier_length=3
    )
    assert not (await budget.take_fixed("long", 5, 60))[0]
    operation.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("limit,window", [(True, 60), (0, 60), (1, 0), (2**31, 60)])
async def test_async_fixed_policy_validation_precedes_io(limit, window):
    operation = AsyncMock()
    budget = AsyncRedisSlidingBudget(SimpleNamespace(eval=operation))
    with pytest.raises(ValueError):
        await budget.take_fixed("one", limit, window)
    operation.assert_not_awaited()


@pytest.mark.asyncio
async def test_async_fixed_real_redis_two_workers_share_exact_quota(native_budget):
    # This checks Lua atomicity, not hosted-runner connection latency. A late ACK
    # may debit Redis but fail closed at the production 250ms deadline. Separate
    # deadline/uncertainty tests retain that contract; keep every quota assertion.
    clients, clock, budgets = fixed_fixture(native_budget, timeout_seconds=2)
    results = await asyncio.gather(
        *(budgets[i % 2].take_fixed("one", 7, 60) for i in range(50))
    )
    assert sum(allowed for allowed, _ in results) == 7
    assert sorted(info["remaining"] for allowed, info in results if allowed) == list(
        range(7)
    )
    assert all(info["reset"] == 660 for _, info in results)
    assert all(info["retry_after"] == 60 for allowed, info in results if not allowed)
    key = budgets[0].fixed_key("one", 7, 60)
    assert await clients[0].hgetall(key) == {b"period": b"10", b"count": b"7"}
    assert 0 < await clients[0].pttl(key) <= 60000


@pytest.mark.asyncio
async def test_async_fixed_real_redis_exact_boundary_and_fractional_retry(
    native_budget,
):
    clients, clock, budgets = fixed_fixture(native_budget)
    budget = budgets[0]
    assert (await budget.take_fixed("one", 1, 10))[0]
    clock.ms = 608001
    allowed, info = await budget.take_fixed("one", 1, 10)
    assert not allowed and info["retry_after"] == 2 and info["reset"] == 610
    clock.ms = 609999
    allowed, info = await budget.take_fixed("one", 1, 10)
    assert not allowed and info["retry_after"] == 1
    clock.ms = 610000
    assert (await budget.take_fixed("one", 1, 10))[0]
    assert await clients[0].hgetall(budget.fixed_key("one", 1, 10)) == {
        b"period": b"61",
        b"count": b"1",
    }


@pytest.mark.asyncio
async def test_async_fixed_real_redis_clock_rollback_does_not_reset_quota(
    native_budget,
):
    clients, clock, budgets = fixed_fixture(native_budget)
    budget = budgets[0]
    assert (await budget.take_fixed("one", 2, 10))[0]
    key = budget.fixed_key("one", 2, 10)
    before = await clients[0].hgetall(key)
    clock.ms = 599000
    assert not (await budget.take_fixed("one", 2, 10))[0]
    assert await clients[0].hgetall(key) == before
    clock.ms = 600000
    assert (await budget.take_fixed("one", 2, 10))[0]
    assert not (await budget.take_fixed("one", 2, 10))[0]


@pytest.mark.asyncio
async def test_async_fixed_real_redis_rejection_never_extends_ttl_or_counter(
    native_budget,
):
    clients, clock, budgets = fixed_fixture(native_budget)
    budget = budgets[0]
    assert (await budget.take_fixed("one", 1, 60))[0]
    key = budget.fixed_key("one", 1, 60)
    before = await clients[0].hgetall(key)
    await clients[0].pexpire(key, 10000)
    for _ in range(10):
        assert not (await budget.take_fixed("one", 1, 60))[0]
    assert (
        await clients[0].hgetall(key) == before
        and 0 < await clients[0].pttl(key) <= 10000
    )


@pytest.mark.asyncio
async def test_async_fixed_real_redis_older_period_starts_one_new_quota(native_budget):
    clients, clock, budgets = fixed_fixture(native_budget)
    budget = budgets[0]
    key = budget.fixed_key("one", 2, 10)
    await clients[0].hset(key, mapping={"period": 59, "count": 2})
    allowed, info = await budget.take_fixed("one", 2, 10)
    assert allowed and info["remaining"] == 1
    assert await clients[0].hgetall(key) == {b"period": b"60", b"count": b"1"}


@pytest.mark.asyncio
async def test_async_fixed_real_redis_policies_and_sliding_state_are_separate(
    native_budget,
):
    clients, clock, budgets = fixed_fixture(native_budget)
    budget = budgets[0]
    assert (await budget.take_fixed("private:one", 1, 60))[0]
    assert not (await budget.take_fixed("private:one", 1, 60))[0]
    assert (await budget.take("private:one", 1, 60))[0]
    for name, limit, window in [
        ("private:two", 1, 60),
        ("private:one", 2, 60),
        ("private:one", 1, 61),
    ]:
        assert (await budget.take_fixed(name, limit, window))[0]
    keys = [budget.key("private:one", 1, 60), budget.fixed_key("private:one", 1, 60)]
    assert keys[0] != keys[1] and not any("private" in key for key in keys)
    assert (
        await clients[0].type(keys[0]) == b"zset"
        and await clients[0].type(keys[1]) == b"hash"
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "state",
    [
        {"period": 10},
        {"count": 1},
        {"period": 10, "count": 0},
        {"period": 10, "count": -1},
        {"period": 10, "count": 6},
        {"period": "10.5", "count": 1},
        {"period": 10, "count": "1.5"},
        "wrong-type",
    ],
)
async def test_async_fixed_real_redis_corrupt_state_denies_without_repair(
    native_budget, state
):
    clients, clock, budgets = fixed_fixture(native_budget)
    budget = budgets[0]
    key = budget.fixed_key("one", 5, 60)
    if isinstance(state, dict):
        await clients[0].hset(key, mapping=state)
    else:
        await clients[0].set(key, state)
    before = await clients[0].dump(key)
    assert not (await budget.take_fixed("one", 5, 60))[0]
    assert await clients[0].dump(key) == before


@pytest.mark.asyncio
async def test_async_fixed_real_redis_lost_ack_cannot_mint_local_credit(native_budget):
    clients, clock, budgets = fixed_fixture(native_budget)
    original = budgets[0].client

    async def lost(*args):
        await original.eval(*args)
        raise TimeoutError("reply lost after commit")

    limiter = RateLimiter()
    limiter._async_budget = AsyncRedisSlidingBudget(
        SimpleNamespace(eval=lost), namespace=budgets[0].namespace
    )
    assert not (await limiter.is_allowed_async("one", 1, 60, "fixed_window"))[0]
    assert not limiter._local.entries
    limiter._async_budget = budgets[1]
    assert not (await limiter.is_allowed_async("one", 1, 60, "fixed_window"))[0]
    assert await clients[0].hget(budgets[0].fixed_key("one", 1, 60), "count") == b"1"


@pytest.mark.asyncio
async def test_async_fixed_real_redis_large_policy_retains_integer_precision(
    native_budget,
):
    clients, clock, budgets = fixed_fixture(native_budget)
    budget = budgets[0]
    maximum = 2**31 - 1
    key = budget.fixed_key("one", maximum, maximum)
    await clients[0].hset(key, mapping={"period": 0, "count": maximum - 1})
    allowed, info = await budget.take_fixed("one", maximum, maximum)
    assert allowed and info["remaining"] == 0 and info["reset"] == maximum
    assert not (await budget.take_fixed("one", maximum, maximum))[0]
    assert await clients[0].hget(key, "count") == str(maximum).encode()


@pytest.mark.asyncio
async def test_async_fixed_real_redis_uses_server_time_without_client_clock(
    native_budget,
):
    clients, namespace = native_budget
    before = await clients[0].time()
    window = int(before[0]) // 2 + 3600
    budget = AsyncRedisSlidingBudget(clients[0], namespace=namespace)
    allowed, info = await budget.take_fixed("one", 2, window)
    after = await clients[0].time()
    stored = await clients[0].hgetall(budget.fixed_key("one", 2, window))
    assert allowed and int(stored[b"period"]) in {
        int(before[0]) // window,
        int(after[0]) // window,
    }
    assert info["reset"] == (int(stored[b"period"]) + 1) * window
    assert (
        0 < await clients[0].pttl(budget.fixed_key("one", 2, window)) <= window * 1000
    )


@pytest.mark.asyncio
async def test_async_fixed_real_redis_http_contract_when_caller_selects_fixed(
    monkeypatch, native_budget
):
    clients, clock, budgets = fixed_fixture(native_budget)
    async with http_budget(monkeypatch, budgets[0]) as (client, calls, limiter):
        original = limiter.is_allowed_async

        async def fixed(**kwargs):
            kwargs["strategy"] = "fixed_window"
            return await original(**kwargs)

        monkeypatch.setattr(limiter, "is_allowed_async", fixed)
        for _ in range(8):
            assert (
                await client.options(
                    "/api/v1/auth/login",
                    headers={
                        "Origin": "http://example.test",
                        "Access-Control-Request-Method": "POST",
                    },
                )
            ).status_code == 200
        for remaining in range(4, -1, -1):
            response = await client.post("/api/v1/auth/login")
            assert (
                response.status_code == 200
                and int(response.headers["X-RateLimit-Remaining"]) == remaining
            )
        denied = await client.post("/api/v1/auth/login?variant=1")
        assert (
            denied.status_code == 429 and denied.headers["X-RateLimit-Reset"] == "660"
        )
        assert (
            denied.headers["Retry-After"] == "60"
            and denied.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
        )
        assert (await client.get("/health")).status_code == 200
        assert calls.count("/api/v1/auth/login") == 13 and not limiter._local.entries


@pytest.mark.asyncio
async def test_async_fixed_real_redis_cannot_alias_another_sliding_namespace(
    native_budget,
):
    clients, clock, budgets = fixed_fixture(native_budget)
    base = budgets[0]
    other = AsyncRedisSlidingBudget(
        ClockRedis(clients[1], clock), namespace=base.namespace + ":fixed"
    )
    assert base.fixed_key("one", 1, 60) != other.key("one", 1, 60)
    assert (await base.take_fixed("one", 1, 60))[0]
    assert (await other.take("one", 1, 60))[0]
    assert await clients[0].type(base.fixed_key("one", 1, 60)) == b"hash"
    assert await clients[1].type(other.key("one", 1, 60)) == b"zset"
