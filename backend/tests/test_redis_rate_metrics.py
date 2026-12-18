"""Read-only lifecycle gauges must not change admission, cleanup or credentials."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from prometheus_client import REGISTRY
from prometheus_client.parser import text_string_to_metric_families
from redis import Redis

from app.core.async_rate_budget import AsyncRedisSlidingBudget
from app.core.rate_limiter import RateLimiter
from app.core.sync_rate_budget import SyncRedisRateBudget
from app.middleware.rate_limit_middleware import RateLimitMiddleware
from app.monitoring import metrics as api
from app.monitoring.redis_rate_metrics import redis_rate_metrics
from tests.test_async_rate_budget import native_budget  # noqa: F401
from tests.test_sync_atomic_rate_budget import owned_rate_test_loop  # noqa: F401

PREFIX = "delivery360_rate_limiter_redis_"
STRATEGIES = ["sliding_window", "fixed_window", "token_bucket"]


def samples(body):
    return {
        s.name.removeprefix(PREFIX): (s.value, s.labels)
        for f in text_string_to_metric_families(body.decode())
        for s in f.samples
        if s.name.startswith(PREFIX)
    }


def observe(limiter):
    before = limiter.redis_storage_status()
    body = redis_rate_metrics(limiter)
    values = samples(body)
    assert len(values) == 11
    assert values == {k: (float(v), {}) for k, v in before.items()}
    assert all(type(v) is int and v >= 0 for v in before.values())
    assert b"private" not in body and b"redis://" not in body
    return before


def sync_client(**kwargs):
    return SimpleNamespace(
        eval=Mock(return_value=[1, 4, 660, 0]), close=Mock(), **kwargs
    )


def test_default_has_eleven_zero_gauges_without_global_registration():
    limiter = RateLimiter()
    names = set(REGISTRY._names_to_collectors)
    for _ in range(20):
        assert set(observe(limiter).values()) == {0}
    assert set(REGISTRY._names_to_collectors) == names
    assert not limiter._local.entries


def test_local_history_and_clock_are_unchanged_by_redis_observation():
    limiter = RateLimiter()
    assert limiter.is_allowed("private-person", 2, 60)[0]
    before = limiter.local_storage_status()
    for _ in range(20):
        observe(limiter)
    assert limiter.local_storage_status() == before


def test_legacy_client_is_not_mistaken_for_an_owned_transport():
    client = Mock(side_effect=AssertionError("Unexpected Redis IO"))
    limiter = RateLimiter(client)
    assert set(observe(limiter).values()) == {0}
    assert not client.mock_calls


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_active_sync_metrics_do_not_consume_or_disclose_policy(strategy):
    client = sync_client()
    limiter = RateLimiter()
    budget = SyncRedisRateBudget(client, namespace="private.namespace")
    limiter._sync_budget = budget
    assert limiter.is_allowed("private-person", 5, 60, strategy)[0]
    s = observe(limiter)
    assert s["sync_present"] == 1 and s["sync_capacity"] == 64
    assert s["sync_pending"] == s["sync_retired"] == s["sync_close_started"] == 0
    client.eval.assert_called_once()
    client.close.assert_not_called()
    assert not limiter._local.entries
    budget.close()


def test_sync_pending_snapshot_is_consistent_across_eight_workers():
    entered, release = Event(), Event()
    client = sync_client()
    calls = []

    def evaluate(*args):
        calls.append(1)
        if len(calls) == 8:
            entered.set()
        assert release.wait(5)
        return [1, 4, 660, 0]

    client.eval.side_effect = evaluate
    limiter = RateLimiter()
    budget = SyncRedisRateBudget(client, max_pending=8)
    limiter._sync_budget = budget
    with ThreadPoolExecutor(max_workers=8) as pool:
        tasks = [pool.submit(limiter.is_allowed, str(i), 5, 60) for i in range(8)]
        try:
            assert entered.wait(1)
            for _ in range(40):
                s = observe(limiter)
                assert s["sync_pending"] == s["sync_capacity"] == 8
            assert len(calls) == 8
        finally:
            release.set()
        assert all(f.result(timeout=1)[0] for f in tasks)
    budget.close()


def test_retired_sync_owner_is_visible_through_actual_close(monkeypatch):
    entered, release, closing, finish = (Event() for _ in range(4))
    client = sync_client()

    def evaluate(*args):
        entered.set()
        assert release.wait(5)
        return [1, 4, 660, 0]

    def close():
        closing.set()
        assert finish.wait(5)

    client.eval.side_effect = evaluate
    client.close.side_effect = close
    monkeypatch.setattr(Redis, "from_url", Mock(return_value=client))
    limiter = RateLimiter()
    with ThreadPoolExecutor(max_workers=1) as pool:
        try:
            with limiter.sync_redis_session(True, "redis://unused/15"):
                task = pool.submit(limiter.is_allowed, "private-person", 5, 60)
                assert entered.wait(1)
            s = observe(limiter)
            assert s["sync_retired"] == s["sync_pending"] == 1
            assert s["sync_close_started"] == 0
            release.set()
            assert closing.wait(1)
            s = observe(limiter)
            assert s["sync_retired"] == s["sync_close_started"] == 1
            assert (
                s["sync_pending"]
                == s["sync_close_completed"]
                == s["sync_close_failed"]
                == 0
            )
            assert not limiter.is_allowed("other", 5, 60)[0]
        finally:
            release.set()
            finish.set()
        assert not task.result(timeout=1)[0]
    assert set(observe(limiter).values()) == {0}
    client.eval.assert_called_once()
    client.close.assert_called_once()


@pytest.mark.parametrize("error_type", [RuntimeError, KeyboardInterrupt])
def test_failed_sync_close_exposes_only_a_flag_and_retains_barrier(
    monkeypatch, error_type
):
    client = sync_client()
    client.close.side_effect = error_type("private-close-value")
    monkeypatch.setattr(Redis, "from_url", Mock(return_value=client))
    limiter = RateLimiter()
    with pytest.raises(error_type):
        with limiter.sync_redis_session(True, "redis://unused/15"):
            pass
    s = observe(limiter)
    assert (
        s["sync_present"]
        == s["sync_retired"]
        == s["sync_close_started"]
        == s["sync_close_failed"]
        == 1
    )
    assert s["sync_pending"] == s["sync_close_completed"] == 0
    client.close.assert_called_once()
    assert limiter._sync_owner_lock.locked()


def test_direct_completed_client_snapshot_does_not_notify_or_reclose():
    client = sync_client()
    budget = SyncRedisRateBudget(client)
    budget.close()
    limiter = RateLimiter()
    limiter._sync_budget = budget
    s = observe(limiter)
    assert (
        s["sync_close_completed"] == s["sync_close_started"] == s["sync_retired"] == 1
    )
    assert s["sync_close_failed"] == s["sync_pending"] == 0
    client.close.assert_called_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("strategy", STRATEGIES)
async def test_active_async_snapshot_is_read_only(strategy):
    client = SimpleNamespace(eval=AsyncMock(return_value=[1, 4, 660, 0]))
    budget = AsyncRedisSlidingBudget(client, namespace="private.namespace")
    limiter = RateLimiter()
    limiter._async_budget = budget
    assert (await limiter.is_allowed_async("private-person", 5, 60, strategy))[0]
    s = observe(limiter)
    assert s["async_present"] == 1 and s["async_capacity"] == 64
    assert s["async_pending"] == s["async_retired"] == 0
    client.eval.assert_awaited_once()
    assert not limiter._local.entries


@pytest.mark.asyncio
@pytest.mark.parametrize("strategy", STRATEGIES)
async def test_async_pending_and_retirement_do_not_change_after_scraping(strategy):
    entered, release = asyncio.Event(), asyncio.Event()

    async def evaluate(*args):
        entered.set()
        await release.wait()
        return [1, 4, 660, 0]

    client = SimpleNamespace(eval=AsyncMock(side_effect=evaluate))
    budget = AsyncRedisSlidingBudget(client)
    limiter = RateLimiter()
    limiter._async_budget = budget
    request = asyncio.create_task(limiter.is_allowed_async("one", 5, 60, strategy))
    await asyncio.wait_for(entered.wait(), 1)
    try:
        assert observe(limiter)["async_pending"] == 1
        budget.retire()
        for _ in range(10):
            s = observe(limiter)
            assert s["async_pending"] == s["async_retired"] == 1
        assert not (await limiter.is_allowed_async("two", 5, 60, strategy))[0]
        client.eval.assert_awaited_once()
    finally:
        release.set()
    assert not (await request)[0]
    await budget.wait_drained()
    s = observe(limiter)
    assert s["async_pending"] == 0 and s["async_retired"] == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["local", "sync", "async"])
async def test_http_metrics_preserve_old_families_and_no_store(monkeypatch, mode):
    limiter = RateLimiter()
    if mode == "sync":
        limiter._sync_budget = SyncRedisRateBudget(sync_client())
    elif mode == "async":
        limiter._async_budget = AsyncRedisSlidingBudget(
            SimpleNamespace(eval=AsyncMock())
        )
    monkeypatch.setattr(api, "rate_limiter", limiter)
    app = FastAPI()
    app.include_router(api.metrics_router, prefix="/metrics")
    app.add_middleware(RateLimitMiddleware)
    before = limiter.redis_storage_status(), limiter.local_storage_status()
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        for _ in range(3):
            response = await client.get("/metrics")
            assert (
                response.status_code == 200
                and response.headers["cache-control"] == "no-store"
            )
            assert "text/plain" in response.headers["content-type"]
            assert len(samples(response.content)) == 11
            assert (
                b"delivery360_password_work_" in response.content
                and b"delivery360_rate_limiter_local_" in response.content
            )
            assert b"python_info" in response.content
    assert (limiter.redis_storage_status(), limiter.local_storage_status()) == before
    if mode == "sync":
        limiter._sync_budget.close()


def test_concurrent_snapshots_do_not_grow_global_registry_or_local_state():
    limiter = RateLimiter()
    limiter._sync_budget = SyncRedisRateBudget(sync_client())
    before = set(REGISTRY._names_to_collectors)
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda _: observe(limiter), range(80)))
    assert set(REGISTRY._names_to_collectors) == before and not limiter._local.entries
    limiter._sync_budget.close()


def test_close_error_is_never_formatted_or_serialized():
    class PrivateError(Exception):
        def __str__(self):
            raise AssertionError("Error text was read")

    client = sync_client()
    client.close.side_effect = PrivateError()
    budget = SyncRedisRateBudget(client)
    with pytest.raises(PrivateError):
        budget.close()
    limiter = RateLimiter()
    limiter._sync_budget = budget
    assert observe(limiter)["sync_close_failed"] == 1


def test_snapshots_are_copies_and_have_no_transport_objects():
    client = sync_client()
    limiter = RateLimiter()
    limiter._sync_budget = SyncRedisRateBudget(client)
    original = observe(limiter)
    copy = limiter.redis_storage_status()
    copy["sync_capacity"] = -1
    assert observe(limiter) == original
    copy = limiter._sync_budget.lifecycle_snapshot()
    copy["pending"] = 999
    assert observe(limiter) == original
    client.eval.assert_not_called()
    client.close.assert_not_called()
    limiter._sync_budget.close()


@pytest.mark.asyncio
async def test_timed_out_reservation_is_observed_without_retries():
    async def wait(*args):
        await asyncio.Event().wait()

    client = SimpleNamespace(eval=AsyncMock(side_effect=wait))
    limiter = RateLimiter()
    limiter._async_budget = AsyncRedisSlidingBudget(client, timeout_seconds=0.01)
    assert not (await limiter.is_allowed_async("private-person", 5, 60))[0]
    s = observe(limiter)
    assert s["async_pending"] == 0 and s["async_retired"] == 0
    client.eval.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("strategy", STRATEGIES)
async def test_native_redis_debit_and_snapshot_never_replay(native_budget, strategy):
    clients, namespace = native_budget
    committed, release = asyncio.Event(), asyncio.Event()
    owned, independent = [], []

    async def hold(*args):
        value = await clients[0].eval(*args)
        owned.append(value[0])
        assert value[0] == 1
        committed.set()
        await release.wait()
        return value

    budget = AsyncRedisSlidingBudget(
        SimpleNamespace(eval=hold), namespace=namespace, timeout_seconds=2
    )
    limiter = RateLimiter()
    limiter._async_budget = budget
    request = asyncio.create_task(limiter.is_allowed_async("one", 1, 60, strategy))
    await asyncio.wait_for(committed.wait(), 1)
    try:
        for _ in range(5):
            assert observe(limiter)["async_pending"] == 1

        async def observe_real(*args):
            value = await clients[1].eval(*args)
            independent.append(value[0])
            return value

        reader = AsyncRedisSlidingBudget(
            SimpleNamespace(eval=observe_real), namespace=namespace
        )
        take = {
            "sliding_window": reader.take,
            "fixed_window": reader.take_fixed,
            "token_bucket": reader.take_token,
        }[strategy]
        assert not (await take("one", 1, 60))[0]
        assert independent == [0] and owned == [1]
        budget.retire()
        assert observe(limiter)["async_retired"] == 1
    finally:
        release.set()
    assert not (await request)[0]
    assert observe(limiter)["async_pending"] == 0
