"""Owned async Redis retirement, drain and cancellation without local credit."""

import asyncio
import os
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from redis.asyncio import Redis

from app.core.async_rate_budget import AsyncRedisSlidingBudget
from app.core.rate_limiter import RateLimiter
from tests.test_async_rate_budget import native_budget  # noqa: F401
from tests.test_sync_atomic_rate_budget import owned_rate_test_loop  # noqa: F401

STRATEGIES = ["sliding_window", "fixed_window", "token_bucket"]


async def progress():
    await asyncio.sleep(0)
    await asyncio.sleep(0)


@pytest.mark.asyncio
@pytest.mark.parametrize("strategy", STRATEGIES)
async def test_session_drains_before_close_without_local_fallback(
    monkeypatch, strategy
):
    entered, release, opened, stop, closed = (asyncio.Event() for _ in range(5))
    active = 0
    closed_while_active = []

    async def evaluate(*args):
        nonlocal active
        active += 1
        entered.set()
        try:
            await release.wait()
            return [1, 4, 1001, 0]
        finally:
            active -= 1

    async def close():
        closed_while_active.append(active)
        closed.set()

    client = SimpleNamespace(
        eval=AsyncMock(side_effect=evaluate), aclose=AsyncMock(side_effect=close)
    )
    monkeypatch.setattr(Redis, "from_url", lambda *args, **kwargs: client)
    limiter = RateLimiter()

    async def owner():
        async with limiter.redis_session(True, "redis://unused/15"):
            opened.set()
            await stop.wait()

    context = asyncio.create_task(owner())
    await asyncio.wait_for(opened.wait(), 1)
    budget = limiter._async_budget
    request = asyncio.create_task(limiter.is_allowed_async("one", 5, 60, strategy))
    await asyncio.wait_for(entered.wait(), 1)
    stop.set()
    await progress()
    try:
        assert not closed.is_set(), "Client closed while EVAL was still active"
        assert limiter._async_budget is budget and budget.retired
        assert not (await limiter.is_allowed_async("other", 5, 60, strategy))[0]
        assert not (await limiter.is_allowed_async("unknown", 5, 60, "unknown"))[0]
        assert not limiter._local.entries and client.eval.await_count == 1
    finally:
        release.set()
        results = await asyncio.gather(request, context, return_exceptions=True)
    assert results[0][0] is False and results[1] is None
    assert budget.pending == 0 and closed_while_active == [0]
    assert limiter._async_budget is None
    client.aclose.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("strategy", STRATEGIES)
async def test_retirement_blocks_before_io_and_does_not_spend_local_credit(strategy):
    client = SimpleNamespace(eval=AsyncMock(return_value=[1, 4, 1001, 0]))
    budget = AsyncRedisSlidingBudget(client)
    budget.retire()
    budget.retire()
    limiter = RateLimiter()
    limiter._async_budget = budget
    assert not (await limiter.is_allowed_async("one", 5, 60, strategy))[0]
    assert not (await limiter.is_allowed_async("one", 5, 60, "unknown"))[0]
    await asyncio.wait_for(budget.wait_drained(), 1)
    assert budget.pending == 0 and not limiter._local.entries
    client.eval.assert_not_awaited()
    with pytest.raises(ValueError):
        await limiter.is_allowed_async("one", 0, 60, strategy)


@pytest.mark.asyncio
@pytest.mark.parametrize("cancel_request", [False, True])
@pytest.mark.parametrize("cancel_from_body", [False, True])
async def test_cancelled_owner_waits_for_cleanup_and_retains_cancellation(
    monkeypatch, cancel_request, cancel_from_body
):
    entered, release, opened, stop = (asyncio.Event() for _ in range(4))

    async def evaluate(*args):
        entered.set()
        await release.wait()
        return [1, 4, 1001, 0]

    client = SimpleNamespace(eval=AsyncMock(side_effect=evaluate), aclose=AsyncMock())
    monkeypatch.setattr(Redis, "from_url", lambda *args, **kwargs: client)
    limiter = RateLimiter()

    async def owner():
        async with limiter.redis_session(True, "redis://unused/15"):
            opened.set()
            await stop.wait()

    context = asyncio.create_task(owner())
    await asyncio.wait_for(opened.wait(), 1)
    request = asyncio.create_task(limiter.is_allowed_async("one", 5, 60))
    await asyncio.wait_for(entered.wait(), 1)
    if cancel_from_body:
        context.cancel()
    else:
        stop.set()
    await progress()
    context.cancel()
    await progress()
    context.cancel()
    await progress()
    try:
        assert not context.done() and client.aclose.await_count == 0
        assert limiter._async_budget.retired
    finally:
        if cancel_request:
            request.cancel()
        release.set()
        result = await asyncio.gather(request, context, return_exceptions=True)
    assert isinstance(result[1], asyncio.CancelledError)
    if cancel_request:
        assert isinstance(result[0], asyncio.CancelledError)
    else:
        assert result[0][0] is False
    assert limiter._async_budget is None
    client.aclose.assert_awaited_once()
    assert not [
        t for t in asyncio.all_tasks() if t.get_name() == "delivery360-rate-redis-close"
    ]


@pytest.mark.asyncio
async def test_cancellation_during_client_close_keeps_owner_until_close_finishes(
    monkeypatch,
):
    opened, stop, close_entered, close_release = (asyncio.Event() for _ in range(4))

    async def close():
        close_entered.set()
        await close_release.wait()

    client = SimpleNamespace(eval=AsyncMock(), aclose=AsyncMock(side_effect=close))
    monkeypatch.setattr(Redis, "from_url", lambda *args, **kwargs: client)
    limiter = RateLimiter()

    async def owner():
        async with limiter.redis_session(True, "redis://unused/15"):
            opened.set()
            await stop.wait()

    context = asyncio.create_task(owner())
    await asyncio.wait_for(opened.wait(), 1)
    budget = limiter._async_budget
    stop.set()
    await asyncio.wait_for(close_entered.wait(), 1)
    context.cancel()
    await progress()
    context.cancel()
    await progress()
    try:
        assert not context.done() and limiter._async_budget is budget and budget.retired
        assert not (await limiter.is_allowed_async("one", 5, 60))[0]
    finally:
        close_release.set()
        result = await asyncio.gather(context, return_exceptions=True)
    assert isinstance(result[0], asyncio.CancelledError)
    assert limiter._async_budget is None and not limiter._local.entries
    client.aclose.assert_awaited_once()
    client.eval.assert_not_awaited()


@pytest.mark.asyncio
async def test_timeout_finishes_the_reservation_before_client_close(monkeypatch):
    entered, finished, stop = (asyncio.Event() for _ in range(3))

    async def evaluate(*args):
        entered.set()
        try:
            await asyncio.Event().wait()
        finally:
            finished.set()

    async def close():
        assert finished.is_set()

    client = SimpleNamespace(
        eval=AsyncMock(side_effect=evaluate), aclose=AsyncMock(side_effect=close)
    )
    monkeypatch.setattr(Redis, "from_url", lambda *args, **kwargs: client)
    limiter = RateLimiter()
    async with limiter.redis_session(True, "redis://unused/15"):
        budget = limiter._async_budget
        assert budget.timeout_seconds == 0.25
        budget.timeout_seconds = (
            0.01  # Existing supported option, only this synthetic test.
        )
        task = asyncio.create_task(limiter.is_allowed_async("one", 5, 60))
        await asyncio.wait_for(entered.wait(), 1)
    assert not (await task)[0] and budget.pending == 0
    assert not limiter._local.entries and client.eval.await_count == 1
    client.aclose.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("error_type", [RuntimeError, asyncio.CancelledError])
async def test_failed_cleanup_retains_a_retired_owner_instead_of_local_fallback(
    monkeypatch, error_type
):
    error = error_type("private-close-failure")
    client = SimpleNamespace(eval=AsyncMock(), aclose=AsyncMock(side_effect=error))
    monkeypatch.setattr(Redis, "from_url", lambda *args, **kwargs: client)
    limiter = RateLimiter()
    with pytest.raises(error_type) as caught:
        async with limiter.redis_session(True, "redis://unused/15"):
            budget = limiter._async_budget
    assert caught.value is error and limiter._async_budget is budget and budget.retired
    for strategy in STRATEGIES + ["unknown"]:
        assert not (await limiter.is_allowed_async("one", 5, 60, strategy))[0]
    assert not limiter._local.entries
    client.eval.assert_not_awaited()
    client.aclose.assert_awaited_once()


@pytest.mark.asyncio
async def test_second_owner_cannot_replace_a_draining_client(monkeypatch):
    entered, release, stop, opened = (asyncio.Event() for _ in range(4))

    async def evaluate(*args):
        entered.set()
        await release.wait()
        return [1, 4, 1001, 0]

    first = SimpleNamespace(eval=AsyncMock(side_effect=evaluate), aclose=AsyncMock())
    second = SimpleNamespace(aclose=AsyncMock())
    clients = iter([first, second])
    monkeypatch.setattr(Redis, "from_url", lambda *args, **kwargs: next(clients))
    limiter = RateLimiter()

    async def owner():
        async with limiter.redis_session(True, "redis://unused/15"):
            opened.set()
            await stop.wait()

    context = asyncio.create_task(owner())
    await asyncio.wait_for(opened.wait(), 1)
    request = asyncio.create_task(limiter.is_allowed_async("one", 5, 60))
    await asyncio.wait_for(entered.wait(), 1)
    budget = limiter._async_budget
    stop.set()
    await progress()
    try:
        with pytest.raises(RuntimeError, match="already started"):
            async with limiter.redis_session(True, "redis://unused/15"):
                pytest.fail("Replacement owner accepted while EVAL was pending")
        assert limiter._async_budget is budget
        second.aclose.assert_awaited_once()
        first.aclose.assert_not_awaited()
    finally:
        release.set()
        await asyncio.gather(request, context)


@pytest.mark.asyncio
@pytest.mark.parametrize("strategy", STRATEGIES)
async def test_native_redis_committed_quota_survives_retirement_without_replay(
    native_budget, monkeypatch, strategy
):
    clients, namespace = native_budget
    limiter = RateLimiter()
    opened, stop, committed, release = (asyncio.Event() for _ in range(4))
    owned = None
    calls = 0

    async def owner():
        nonlocal owned
        async with limiter.redis_session(True, os.environ["TEST_RATE_REDIS_URL"]):
            budget = limiter._async_budget
            budget.namespace = namespace
            budget.timeout_seconds = (
                2  # Controlled ACK pause; production default unchanged.
            )
            owned = budget.client
            original = owned.eval

            async def acknowledge_later(*args):
                nonlocal calls
                calls += 1
                result = await original(*args)
                committed.set()
                await release.wait()
                return result

            monkeypatch.setattr(owned, "eval", acknowledge_later)
            opened.set()
            await stop.wait()

    context = asyncio.create_task(owner())
    await asyncio.wait_for(opened.wait(), 1)
    request = asyncio.create_task(limiter.is_allowed_async("one", 1, 60, strategy))
    await asyncio.wait_for(committed.wait(), 1)
    budget = limiter._async_budget
    stop.set()
    await progress()
    try:
        assert limiter._async_budget is budget and budget.retired and not context.done()
        assert not (await limiter.is_allowed_async("other", 1, 60, strategy))[0]
        replies = []

        async def observe_real_eval(*args):
            value = await clients[1].eval(*args)
            replies.append(value)
            return value

        independent = AsyncRedisSlidingBudget(
            SimpleNamespace(eval=observe_real_eval), namespace=namespace
        )
        take = {
            "sliding_window": independent.take,
            "fixed_window": independent.take_fixed,
            "token_bucket": independent.take_token,
        }[strategy]
        assert not (await take("one", 1, 60))[0]
        assert len(replies) == 1 and replies[0][0] == 0
    finally:
        release.set()
        results = await asyncio.gather(request, context, return_exceptions=True)
    assert results[0][0] is False and results[1] is None
    assert calls == 1 and budget.pending == 0 and limiter._async_budget is None
    assert not limiter._local.entries
