"""Owned worker Redis quotas, mixed async admission and lifecycle races."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
import os
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock, AsyncMock
import pytest
from redis import Redis
from app.core.async_rate_budget import AsyncRedisSlidingBudget
from app.core.rate_limiter import RateLimiter
from app.core.sync_rate_budget import SyncRedisRateBudget
from tests.test_async_rate_budget import native_budget  # noqa: F401
from tests.test_async_fixed_rate_budget import ClockRedis

STRATEGIES = ["sliding_window", "fixed_window", "token_bucket"]


@pytest.fixture(autouse=True)
def owned_rate_test_loop(event_loop):
    """Keep async Redis fixtures and test calls on the same declared loop.

    Earlier synchronous integration helpers may install another policy loop.
    Restore that caller-owned association after all per-test fixture cleanup.
    """
    policy = asyncio.get_event_loop_policy()
    try:
        previous = policy.get_event_loop()
    except RuntimeError:
        previous = None
    policy.set_event_loop(event_loop)
    try:
        yield
    finally:
        policy.set_event_loop(previous)


def client(**kwargs):
    return SimpleNamespace(
        eval=Mock(return_value=[1, 4, 660, 0]), close=Mock(), **kwargs
    )


def test_sync_atomic_disabled_session_keeps_local_default(monkeypatch):
    factory = Mock(side_effect=AssertionError("network forbidden"))
    monkeypatch.setattr(Redis, "from_url", factory)
    limiter = RateLimiter()
    with limiter.sync_redis_session(False, "invalid://never-used"):
        assert limiter.is_allowed("one", 1, 60)[0]
        assert not limiter.is_allowed("one", 1, 60)[0]
    assert limiter._sync_budget is None
    factory.assert_not_called()


def test_sync_atomic_factory_owns_bounded_transport_without_retry(monkeypatch):
    c = client()
    factory = Mock(return_value=c)
    monkeypatch.setattr(Redis, "from_url", factory)
    limiter = RateLimiter(max_identifier_length=3)
    with limiter.sync_redis_session(True, "redis://unused/15"):
        budget = limiter._sync_budget
        assert budget.max_pending == 64
        assert not limiter.is_allowed("long", 5, 60)[0]
        c.eval.assert_not_called()
        assert limiter.is_allowed("one", 5, 60)[0]
        c.close.assert_not_called()
    c.close.assert_called_once()
    assert limiter._sync_budget is None
    args, options = factory.call_args
    assert args == ("redis://unused/15",)
    assert options["socket_connect_timeout"] == options["socket_timeout"] == 0.2
    assert options["max_connections"] == 64
    assert options["retry"]._retries == 0
    assert options["retry_on_timeout"] is False and options["retry_on_error"] == []
    assert options["health_check_interval"] == 0 and not options["decode_responses"]


def test_sync_atomic_nested_owner_rejected_and_disabled_scope_preserves_owner(
    monkeypatch,
):
    c = client()
    factory = Mock(return_value=c)
    monkeypatch.setattr(Redis, "from_url", factory)
    limiter = RateLimiter()
    with limiter.sync_redis_session(True, "redis://unused/15"):
        owner = limiter._sync_budget
        with pytest.raises(RuntimeError):
            with limiter.sync_redis_session(True, "redis://unused/15"):
                pytest.fail("second owner")
        with limiter.sync_redis_session(False, "invalid://never-used"):
            assert limiter._sync_budget is owner
        assert limiter._sync_budget is owner
    factory.assert_called_once()
    c.close.assert_called_once()


def test_sync_atomic_failed_start_releases_owner_and_partial_client(monkeypatch):
    first, second = client(), client()
    factory = Mock(side_effect=[first, second])
    monkeypatch.setattr(Redis, "from_url", factory)
    limiter = RateLimiter()
    with pytest.raises(ValueError):
        with limiter.sync_redis_session(
            True, "redis://unused/15", namespace="../invalid"
        ):
            pytest.fail("invalid namespace")
    first.close.assert_called_once()
    assert limiter._sync_budget is None
    with limiter.sync_redis_session(True, "redis://unused/15"):
        assert limiter._sync_budget is not None
    second.close.assert_called_once()


def test_sync_atomic_factory_exception_does_not_lock_out_next_session(monkeypatch):
    c = client()
    factory = Mock(side_effect=[ValueError("invalid URL"), c])
    monkeypatch.setattr(Redis, "from_url", factory)
    limiter = RateLimiter()
    with pytest.raises(ValueError):
        with limiter.sync_redis_session(True, "invalid://scheme"):
            pytest.fail("invalid URL")
    with limiter.sync_redis_session(True, "redis://unused/15"):
        assert limiter._sync_budget is not None
    c.close.assert_called_once()


@pytest.mark.parametrize("strategy", STRATEGIES + ["unknown"])
@pytest.mark.asyncio
async def test_sync_atomic_session_never_runs_on_http_event_loop(monkeypatch, strategy):
    c = client()
    c.eval.side_effect = AssertionError("blocking IO on HTTP loop")
    monkeypatch.setattr(Redis, "from_url", Mock(return_value=c))
    limiter = RateLimiter()
    with limiter.sync_redis_session(True, "redis://unused/15"):
        assert (await limiter.is_allowed_async("one", 1, 60, strategy))[0]
        assert not (await limiter.is_allowed_async("one", 1, 60, strategy))[0]
    c.eval.assert_not_called()


@pytest.mark.parametrize(
    "strategy,method",
    [
        ("sliding_window", "take"),
        ("fixed_window", "take_fixed"),
        ("token_bucket", "take_token"),
    ],
)
@pytest.mark.asyncio
async def test_sync_atomic_http_prefers_owned_async_backend(
    monkeypatch, strategy, method
):
    c = client()
    monkeypatch.setattr(Redis, "from_url", Mock(return_value=c))
    limiter = RateLimiter()
    budget = SimpleNamespace(
        **{
            name: AsyncMock(return_value=(False, {"async": True}))
            for name in ["take", "take_fixed", "take_token"]
        }
    )
    limiter._async_budget = budget
    with limiter.sync_redis_session(True, "redis://unused/15"):
        assert await limiter.is_allowed_async("one", 5, 60, strategy) == (
            False,
            {"async": True},
        )
    getattr(budget, method).assert_awaited_once_with("one", 5, 60)
    c.eval.assert_not_called()


@pytest.mark.parametrize("limit,window", [(True, 60), (0, 60), (1, 0), (2**31, 60)])
def test_sync_atomic_policy_validation_before_io(limit, window):
    c = client()
    budget = SyncRedisRateBudget(c)
    with pytest.raises(ValueError):
        budget.take("one", limit, window)
    c.eval.assert_not_called()
    assert budget.pending == 0


@pytest.mark.parametrize(
    "reply",
    [
        None,
        [],
        [1, 4, 660],
        [True, 4, 660, 0],
        [2, 4, 660, 0],
        [1, 6, 660, 0],
        [0, 1, 660, 1],
        [0, 0, 660, 0],
    ],
)
def test_sync_atomic_invalid_reply_fails_closed(reply):
    c = client()
    c.eval.return_value = reply
    budget = SyncRedisRateBudget(c)
    allowed, info = budget.take("one", 5, 60)
    assert not allowed and info["remaining"] == 0 and info["retry_after"] == 1
    assert budget.pending == 0 and c.eval.call_count == 1


@pytest.mark.parametrize(
    "failure", [ConnectionError, TimeoutError, ValueError, OSError]
)
def test_sync_atomic_uncertainty_never_spends_local_credit(monkeypatch, failure):
    c = client()
    c.eval.side_effect = failure("private diagnostic")
    monkeypatch.setattr(Redis, "from_url", Mock(return_value=c))
    limiter = RateLimiter()
    with limiter.sync_redis_session(True, "redis://unused/15"):
        allowed, info = limiter.is_allowed("private:owner", 5, 60)
        assert not allowed and not limiter._local.entries and "private" not in str(info)
        assert limiter._sync_budget.pending == 0
    assert c.eval.call_count == 1


def test_sync_atomic_pending_admission_is_shared_across_strategies():
    entered, release = Event(), Event()
    c = client()

    def wait(*args):
        entered.set()
        assert release.wait(2)
        return [1, 4, 660, 0]

    c.eval.side_effect = wait
    b = SyncRedisRateBudget(c, max_pending=1)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(b.take, "one", 5, 60)
        assert entered.wait(1)
        try:
            for strategy in STRATEGIES:
                assert not b.take("two", 5, 60, strategy)[0]
            assert b.pending == c.eval.call_count == 1
        finally:
            release.set()
        assert future.result(timeout=1)[0]
    assert b.pending == 0
    b.close()
    c.close.assert_called_once()


def test_sync_atomic_close_drains_reserved_call_without_reopening_or_admitting():
    entered, release = Event(), Event()
    c = client()

    def wait(*args):
        entered.set()
        assert release.wait(2)
        return [1, 4, 660, 0]

    c.eval.side_effect = wait
    b = SyncRedisRateBudget(c)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(b.take, "one", 5, 60)
        assert entered.wait(1)
        try:
            b.close()
            b.close()
            c.close.assert_not_called()
            assert not b.take("two", 5, 60)[0]
            assert c.eval.call_count == 1
        finally:
            release.set()
        assert not future.result(timeout=1)[0]
    assert b.pending == 0
    b.close()
    c.close.assert_called_once()


def test_sync_atomic_base_exception_releases_reserved_slot():
    c = client()
    c.eval.side_effect = KeyboardInterrupt()
    b = SyncRedisRateBudget(c, max_pending=1)
    with pytest.raises(KeyboardInterrupt):
        b.take("one", 5, 60)
    assert b.pending == 0
    c.eval.side_effect = None
    assert b.take("one", 5, 60)[0]
    b.close()


class SyncClockRedis:
    def __init__(self, c, clock):
        self.client, self.clock = c, clock

    def eval(self, script, *args):
        sec, micros = divmod(self.clock.ms, 1000)
        frozen = "{'" + str(sec) + "','" + str(micros * 1000) + "'}"
        return self.client.eval(script.replace("redis.call('TIME')", frozen), *args)

    def close(self):
        self.client.close()


@pytest.fixture
async def mixed_budgets(native_budget):
    clients, namespace = native_budget
    c = Redis.from_url(
        os.environ["TEST_RATE_REDIS_URL"],
        socket_connect_timeout=0.2,
        socket_timeout=0.2,
        max_connections=64,
    )
    clock = SimpleNamespace(ms=600000)
    sync = SyncRedisRateBudget(SyncClockRedis(c, clock), namespace=namespace)
    asynchronous = AsyncRedisSlidingBudget(
        ClockRedis(clients[0], clock), namespace=namespace
    )
    try:
        yield clients, clock, sync, asynchronous
    finally:
        sync.close()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "strategy,method",
    [
        ("sliding_window", "take"),
        ("fixed_window", "take_fixed"),
        ("token_bucket", "take_token"),
    ],
)
async def test_sync_atomic_real_redis_mixed_clients_share_exact_quota(
    mixed_budgets, strategy, method
):
    clients, clock, sync, asynchronous = mixed_budgets
    results = await asyncio.gather(
        *(
            (
                asyncio.to_thread(sync.take, "one", 7, 60, strategy)
                if i % 2
                else getattr(asynchronous, method)("one", 7, 60)
            )
            for i in range(50)
        )
    )
    assert sum(allowed for allowed, _ in results) == 7
    assert sorted(info["remaining"] for allowed, info in results if allowed) == list(
        range(7)
    )
    assert sync.pending == asynchronous.pending == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "strategy,method",
    [
        ("sliding_window", "take"),
        ("fixed_window", "take_fixed"),
        ("token_bucket", "take_token"),
    ],
)
async def test_sync_atomic_real_redis_lost_ack_keeps_shared_charge(
    mixed_budgets, strategy, method
):
    clients, clock, sync, asynchronous = mixed_budgets
    original = sync.client
    calls = 0

    def lose(*args):
        nonlocal calls
        calls += 1
        original.eval(*args)
        raise ConnectionError("lost acknowledgement")

    sync.client = SimpleNamespace(eval=lose, close=original.close)
    assert not (await asyncio.to_thread(sync.take, "one", 1, 60, strategy))[0]
    assert not (await getattr(asynchronous, method)("one", 1, 60))[0]
    assert calls == 1 and sync.pending == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "strategy,key_method",
    [
        ("sliding_window", "key"),
        ("fixed_window", "fixed_key"),
        ("token_bucket", "token_key"),
    ],
)
async def test_sync_atomic_real_redis_wrong_type_keeps_owned_state(
    mixed_budgets, strategy, key_method
):
    clients, clock, sync, asynchronous = mixed_budgets
    key = getattr(asynchronous, key_method)("one", 5, 60)
    await clients[0].set(key, "original", px=60000)
    before = await clients[0].pttl(key)
    assert not (await asyncio.to_thread(sync.take, "one", 5, 60, strategy))[0]
    assert await clients[0].get(key) == b"original"
    assert 0 < await clients[0].pttl(key) <= before


@pytest.mark.asyncio
async def test_sync_atomic_real_redis_fractional_token_refill_is_shared(mixed_budgets):
    clients, clock, sync, asynchronous = mixed_budgets
    for _ in range(3):
        assert (await asyncio.to_thread(sync.take, "one", 3, 10, "token_bucket"))[0]
    clock.ms += 3333
    assert not (await asynchronous.take_token("one", 3, 10))[0]
    clock.ms += 1
    assert (await asynchronous.take_token("one", 3, 10))[0]
    assert not (await asyncio.to_thread(sync.take, "one", 3, 10, "token_bucket"))[0]


@pytest.mark.asyncio
async def test_sync_atomic_real_redis_owned_session_and_http_keep_separate_backends(
    native_budget,
):
    clients, namespace = native_budget
    limiter = RateLimiter()
    with limiter.sync_redis_session(
        True, os.environ["TEST_RATE_REDIS_URL"], namespace=namespace
    ):
        assert (
            await asyncio.to_thread(limiter.is_allowed, "one", 1, 60, "fixed_window")
        )[0]
        assert not (
            await asyncio.to_thread(limiter.is_allowed, "one", 1, 60, "fixed_window")
        )[0]
        assert not limiter._local.entries
        assert (await limiter.is_allowed_async("one", 1, 60, "fixed_window"))[0]
        assert not (await limiter.is_allowed_async("one", 1, 60, "fixed_window"))[0]
    assert limiter._sync_budget is None


@pytest.mark.asyncio
async def test_sync_atomic_async_callback_exception_does_not_leak_local_context(
    monkeypatch,
):
    c = client()
    monkeypatch.setattr(Redis, "from_url", Mock(return_value=c))
    limiter = RateLimiter()
    original = limiter.is_allowed
    with limiter.sync_redis_session(True, "redis://unused/15"):
        monkeypatch.setattr(
            limiter, "is_allowed", Mock(side_effect=ValueError("callback failed"))
        )
        with pytest.raises(ValueError):
            await limiter.is_allowed_async("one", 5, 60)
        monkeypatch.setattr(limiter, "is_allowed", original)
        assert limiter.is_allowed("one", 5, 60)[0]
        c.eval.assert_called_once()
        assert not limiter._local.entries


@pytest.mark.asyncio
async def test_sync_atomic_owner_starting_inside_http_callback_cannot_block(
    monkeypatch,
):
    clients = [client(), client()]
    monkeypatch.setattr(Redis, "from_url", Mock(side_effect=clients))
    limiter = RateLimiter()
    original = limiter.is_allowed

    def callback(identifier, maximum, window, strategy):
        with limiter.sync_redis_session(True, "redis://unused/15"):
            return original(identifier, maximum, window, "token_bucket")

    monkeypatch.setattr(limiter, "is_allowed", callback)
    assert (await limiter.is_allowed_async("one", 1, 60))[0]
    assert not (await limiter.is_allowed_async("one", 1, 60))[0]
    for c in clients:
        c.eval.assert_not_called()
        c.close.assert_called_once()


@pytest.mark.asyncio
async def test_sync_atomic_copied_http_context_does_not_bypass_worker_redis(
    monkeypatch,
):
    from contextvars import copy_context

    c = client()
    monkeypatch.setattr(Redis, "from_url", Mock(return_value=c))
    limiter = RateLimiter()
    original = limiter.is_allowed

    def callback(identifier, maximum, window, strategy):
        copied = copy_context()
        with limiter.sync_redis_session(True, "redis://unused/15"):
            with ThreadPoolExecutor(max_workers=1) as pool:
                worker = pool.submit(
                    copied.run, original, "worker", 5, 60, "token_bucket"
                )
                assert worker.result(timeout=1)[0]
        return original(identifier, maximum, window, strategy)

    monkeypatch.setattr(limiter, "is_allowed", callback)
    assert (await limiter.is_allowed_async("http", 1, 60))[0]
    c.eval.assert_called_once()
    assert limiter._local.snapshot()["retained_budgets"] == 1


@pytest.mark.asyncio
async def test_sync_atomic_real_redis_fixture_and_test_share_declared_loop(
    native_budget, event_loop
):
    assert asyncio.get_running_loop() is event_loop
    clients, namespace = native_budget
    assert await clients[0].ping()
