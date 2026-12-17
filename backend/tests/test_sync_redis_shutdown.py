"""Worker retirement retains ownership until the actual client has closed."""

from concurrent.futures import ThreadPoolExecutor
import asyncio
import os
from threading import Event, Lock
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from urllib.parse import urlparse
from uuid import uuid4

import pytest
from redis import Redis

from app.core.rate_limiter import RateLimiter
from app.core.sync_rate_budget import SyncRedisRateBudget
from tests.test_sync_atomic_rate_budget import owned_rate_test_loop  # noqa: F401

STRATEGIES = ["sliding_window", "fixed_window", "token_bucket"]


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_session_retains_owner_while_pending_without_blocking(monkeypatch, strategy):
    entered, release, opened, stop, retiring = (Event() for _ in range(5))

    def evaluate(*args):
        entered.set()
        assert release.wait(5)
        return [1, 4, 660, 0]

    client = SimpleNamespace(eval=Mock(side_effect=evaluate), close=Mock())
    factory = Mock(return_value=client)
    monkeypatch.setattr(Redis, "from_url", factory)
    original_close = SyncRedisRateBudget.close

    def retire(budget, *args, **kwargs):
        result = original_close(budget, *args, **kwargs)
        retiring.set()
        return result

    monkeypatch.setattr(SyncRedisRateBudget, "close", retire)
    limiter = RateLimiter()

    def owner():
        with limiter.sync_redis_session(True, "redis://unused/15"):
            opened.set()
            assert stop.wait(5)

    with ThreadPoolExecutor(max_workers=2) as pool:
        context = pool.submit(owner)
        assert opened.wait(1)
        budget = limiter._sync_budget
        request = pool.submit(limiter.is_allowed, "one", 5, 60, strategy)
        assert entered.wait(1)
        stop.set()
        try:
            assert retiring.wait(1)
            # Returning must retain the owner; waiting here cannot block HTTP.
            assert context.result(timeout=1) is None
            assert (
                limiter._sync_budget is budget
            ), "Worker owner cleared before EVAL drained"
            assert not limiter.is_allowed("other", 5, 60, strategy)[0]
            assert not limiter.is_allowed("unknown", 5, 60, "unknown")[0]
            assert not limiter._local.entries
            with pytest.raises(RuntimeError):
                with limiter.sync_redis_session(True, "redis://unused/15"):
                    pytest.fail("Replacement owner entered during drain")
            client.close.assert_not_called()
            factory.assert_called_once()
        finally:
            release.set()
            stop.set()
        assert not request.result(timeout=1)[0]
    assert budget.pending == 0 and limiter._sync_budget is None
    assert not limiter._sync_owner_lock.locked()
    client.eval.assert_called_once()
    client.close.assert_called_once()


@pytest.mark.parametrize("pending", [False, True])
def test_session_retains_owner_until_actual_transport_close(monkeypatch, pending):
    entered, release, closing, finish = (Event() for _ in range(4))

    def evaluate(*args):
        entered.set()
        assert release.wait(5)
        return [1, 4, 660, 0]

    def close():
        closing.set()
        assert finish.wait(5)

    client = SimpleNamespace(
        eval=Mock(side_effect=evaluate), close=Mock(side_effect=close)
    )
    factory = Mock(return_value=client)
    monkeypatch.setattr(Redis, "from_url", factory)
    limiter = RateLimiter()
    with ThreadPoolExecutor(max_workers=2) as pool:
        if pending:
            with limiter.sync_redis_session(True, "redis://unused/15"):
                budget = limiter._sync_budget
                request = pool.submit(limiter.is_allowed, "one", 5, 60)
                assert entered.wait(1)
            release.set()
            context = None
        else:

            def owner():
                with limiter.sync_redis_session(True, "redis://unused/15"):
                    return limiter._sync_budget

            context = pool.submit(owner)
            request = None
        try:
            assert closing.wait(1)
            budget = limiter._sync_budget
            assert budget is not None and budget.pending == 0
            for strategy in STRATEGIES + ["unknown"]:
                assert not limiter.is_allowed("two", 5, 60, strategy)[0]
            with pytest.raises(RuntimeError):
                with limiter.sync_redis_session(True, "redis://unused/15"):
                    pytest.fail("Owner replaced before actual close completed")
            assert not limiter._local.entries and limiter._sync_owner_lock.locked()
            factory.assert_called_once()
        finally:
            release.set()
            finish.set()
        if request is not None:
            assert not request.result(timeout=1)[0]
        if context is not None:
            assert context.result(timeout=1) is budget
    assert limiter._sync_budget is None and not limiter._sync_owner_lock.locked()
    client.close.assert_called_once()


@pytest.mark.parametrize("where", ["owner", "worker"])
@pytest.mark.parametrize("error_type", [RuntimeError, KeyboardInterrupt])
def test_failed_close_retains_barrier_and_original_error(
    monkeypatch, where, error_type
):
    entered, release = Event(), Event()
    error = error_type("private-close-failure")

    def evaluate(*args):
        entered.set()
        assert release.wait(5)
        return [1, 4, 660, 0]

    client = SimpleNamespace(
        eval=Mock(side_effect=evaluate), close=Mock(side_effect=error)
    )
    factory = Mock(return_value=client)
    monkeypatch.setattr(Redis, "from_url", factory)
    limiter = RateLimiter()
    if where == "owner":
        with pytest.raises(error_type) as caught:
            with limiter.sync_redis_session(True, "redis://unused/15"):
                budget = limiter._sync_budget
        assert caught.value is error
    else:
        with ThreadPoolExecutor(max_workers=1) as pool:
            with limiter.sync_redis_session(True, "redis://unused/15"):
                budget = limiter._sync_budget
                request = pool.submit(limiter.is_allowed, "one", 5, 60)
                assert entered.wait(1)
            release.set()
            with pytest.raises(error_type) as caught:
                request.result(timeout=1)
            assert caught.value is error
    assert limiter._sync_budget is budget and limiter._sync_owner_lock.locked()
    assert budget.pending == 0
    for strategy in STRATEGIES + ["unknown"]:
        assert not limiter.is_allowed("two", 5, 60, strategy)[0]
    with pytest.raises(RuntimeError):
        with limiter.sync_redis_session(True, "redis://unused/15"):
            pytest.fail("Failed close permitted a replacement owner")
    with pytest.raises(error_type) as caught:
        budget.close()
    assert caught.value is error
    assert not limiter._local.entries
    client.close.assert_called_once()
    factory.assert_called_once()


def test_direct_close_notifies_late_registered_owner_only_at_scope_exit(monkeypatch):
    client = SimpleNamespace(eval=Mock(), close=Mock())
    monkeypatch.setattr(Redis, "from_url", Mock(return_value=client))
    limiter = RateLimiter()
    with limiter.sync_redis_session(True, "redis://unused/15"):
        budget = limiter._sync_budget
        budget.close()
        budget.close()
        assert limiter._sync_budget is budget and limiter._sync_owner_lock.locked()
        assert not limiter.is_allowed("one", 5, 60)[0]
    assert limiter._sync_budget is None and not limiter._sync_owner_lock.locked()
    budget.close()
    client.close.assert_called_once()
    client.eval.assert_not_called()


def test_direct_close_error_is_not_hidden_when_owner_registers_later(monkeypatch):
    error = RuntimeError("private-early-close-error")
    client = SimpleNamespace(eval=Mock(), close=Mock(side_effect=error))
    monkeypatch.setattr(Redis, "from_url", Mock(return_value=client))
    limiter = RateLimiter()
    with pytest.raises(RuntimeError) as outer:
        with limiter.sync_redis_session(True, "redis://unused/15"):
            budget = limiter._sync_budget
            with pytest.raises(RuntimeError) as inner:
                budget.close()
            assert inner.value is error
    assert outer.value is error and limiter._sync_budget is budget
    assert limiter._sync_owner_lock.locked()
    client.close.assert_called_once()


@pytest.mark.parametrize("error_type", [ValueError, KeyboardInterrupt])
def test_body_error_is_preserved_while_workers_finish(monkeypatch, error_type):
    entered, release = Event(), Event()
    error = error_type("private-body-error")

    def evaluate(*args):
        entered.set()
        assert release.wait(5)
        return [1, 4, 660, 0]

    client = SimpleNamespace(eval=Mock(side_effect=evaluate), close=Mock())
    monkeypatch.setattr(Redis, "from_url", Mock(return_value=client))
    limiter = RateLimiter()
    with ThreadPoolExecutor(max_workers=1) as pool:
        try:
            with pytest.raises(error_type) as caught:
                with limiter.sync_redis_session(True, "redis://unused/15"):
                    budget = limiter._sync_budget
                    request = pool.submit(limiter.is_allowed, "one", 5, 60)
                    assert entered.wait(1)
                    raise error
            assert caught.value is error and limiter._sync_budget is budget
            client.close.assert_not_called()
        finally:
            release.set()
        assert not request.result(timeout=1)[0]
    assert limiter._sync_budget is None and not limiter._sync_owner_lock.locked()
    client.close.assert_called_once()


def test_eight_final_workers_close_and_release_owner_once(monkeypatch):
    entered, release, guard = Event(), Event(), Lock()
    active = 0

    def evaluate(*args):
        nonlocal active
        with guard:
            active += 1
            if active == 8:
                entered.set()
        assert release.wait(5)
        return [1, 4, 660, 0]

    client = SimpleNamespace(eval=Mock(side_effect=evaluate), close=Mock())
    monkeypatch.setattr(Redis, "from_url", Mock(return_value=client))
    limiter = RateLimiter()
    with ThreadPoolExecutor(max_workers=8) as pool:
        try:
            with limiter.sync_redis_session(True, "redis://unused/15"):
                budget = limiter._sync_budget
                requests = [
                    pool.submit(limiter.is_allowed, str(i), 5, 60) for i in range(8)
                ]
                assert entered.wait(1)
            assert limiter._sync_budget is budget and budget.pending == 8
            client.close.assert_not_called()
        finally:
            release.set()
        assert not any(f.result(timeout=1)[0] for f in requests)
    assert budget.pending == 0 and limiter._sync_budget is None
    assert not limiter._sync_owner_lock.locked()
    client.close.assert_called_once()


def test_racing_close_calls_notify_once_after_actual_close():
    closing, release = Event(), Event()

    def close():
        closing.set()
        assert release.wait(5)

    client = SimpleNamespace(eval=Mock(), close=Mock(side_effect=close))
    budget = SyncRedisRateBudget(client)
    notified = Mock()
    with ThreadPoolExecutor(max_workers=8) as pool:
        first = pool.submit(budget.close, on_closed=notified)
        assert closing.wait(1)
        try:
            others = [pool.submit(budget.close) for _ in range(7)]
            for result in others:
                assert result.result(timeout=1) is None
            notified.assert_not_called()
            with pytest.raises(RuntimeError):
                budget.close(on_closed=Mock())
        finally:
            release.set()
        first.result(timeout=1)
    budget.close(on_closed=notified)
    client.close.assert_called_once()
    notified.assert_called_once_with()


def test_disabled_scope_cannot_release_retiring_owner(monkeypatch):
    entered, release = Event(), Event()

    def evaluate(*args):
        entered.set()
        assert release.wait(5)
        return [1, 4, 660, 0]

    client = SimpleNamespace(eval=Mock(side_effect=evaluate), close=Mock())
    factory = Mock(return_value=client)
    monkeypatch.setattr(Redis, "from_url", factory)
    limiter = RateLimiter()
    with ThreadPoolExecutor(max_workers=1) as pool:
        try:
            with limiter.sync_redis_session(True, "redis://unused/15"):
                budget = limiter._sync_budget
                request = pool.submit(limiter.is_allowed, "one", 5, 60)
                assert entered.wait(1)
            with limiter.sync_redis_session(False, "invalid://never-connect"):
                assert limiter._sync_budget is budget
                assert not limiter.is_allowed("two", 5, 60)[0]
            assert limiter._sync_owner_lock.locked()
            factory.assert_called_once()
        finally:
            release.set()
        assert not request.result(timeout=1)[0]
    assert limiter._sync_budget is None and not limiter._sync_owner_lock.locked()


@pytest.mark.asyncio
@pytest.mark.parametrize("owned_async", [False, True])
async def test_http_stays_separate_during_worker_retirement(monkeypatch, owned_async):
    entered, release = Event(), Event()

    def evaluate(*args):
        entered.set()
        assert release.wait(5)
        return [1, 4, 660, 0]

    client = SimpleNamespace(eval=Mock(side_effect=evaluate), close=Mock())
    monkeypatch.setattr(Redis, "from_url", Mock(return_value=client))
    limiter = RateLimiter()
    asynchronous = SimpleNamespace(
        take=AsyncMock(return_value=(False, {"async": True})),
        take_fixed=AsyncMock(return_value=(False, {"async": True})),
        take_token=AsyncMock(return_value=(False, {"async": True})),
    )
    if owned_async:
        limiter._async_budget = asynchronous
    with ThreadPoolExecutor(max_workers=1) as pool:
        try:
            with limiter.sync_redis_session(True, "redis://unused/15"):
                budget = limiter._sync_budget
                request = pool.submit(limiter.is_allowed, "one", 5, 60)
                assert entered.wait(1)
            assert limiter._sync_budget is budget
            for strategy in STRATEGIES:
                result = await asyncio.wait_for(
                    limiter.is_allowed_async("http", 1, 60, strategy), 1
                )
                if owned_async:
                    assert result == (False, {"async": True})
                else:
                    assert result[0]
                    assert not (
                        await limiter.is_allowed_async("http", 1, 60, strategy)
                    )[0]
            client.eval.assert_called_once()
        finally:
            release.set()
        assert not request.result(timeout=1)[0]
    assert limiter._sync_budget is None and not limiter._sync_owner_lock.locked()


@pytest.fixture
def native_worker():
    url = os.environ.get("TEST_RATE_REDIS_URL")
    if not url:
        pytest.skip("Explicit TEST_RATE_REDIS_URL required")
    parsed = urlparse(url)
    assert parsed.scheme == "redis" and parsed.hostname in {
        "127.0.0.1",
        "localhost",
        "::1",
    }
    assert parsed.path == "/15" and not parsed.username and not parsed.password
    client = Redis.from_url(url, socket_connect_timeout=0.2, socket_timeout=0.2)
    namespace = "test.rate186." + uuid4().hex
    client.ping()
    try:
        yield url, client, namespace
    finally:
        keys = list(client.scan_iter(match=namespace + ":*"))
        if keys:
            client.delete(*keys)
        client.close()


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_native_committed_quota_survives_worker_retirement(native_worker, strategy):
    url, independent, namespace = native_worker
    committed, release = Event(), Event()
    limiter = RateLimiter()
    with ThreadPoolExecutor(max_workers=1) as pool:
        try:
            with limiter.sync_redis_session(True, url, namespace=namespace):
                budget = limiter._sync_budget
                native = budget.client
                evaluate = native.eval
                close = native.close

                def acknowledge_later(*args):
                    result = evaluate(*args)
                    assert result[0] == 1
                    committed.set()
                    assert release.wait(5)
                    return result

                client = SimpleNamespace(
                    eval=Mock(side_effect=acknowledge_later),
                    close=Mock(side_effect=close),
                )
                budget.client = client
                request = pool.submit(limiter.is_allowed, "one", 1, 60, strategy)
                assert committed.wait(1)
            assert limiter._sync_budget is budget and limiter._sync_owner_lock.locked()
            assert not limiter.is_allowed("two", 1, 60, strategy)[0]
            replies = []

            def observe(*args):
                value = independent.eval(*args)
                replies.append(value)
                return value

            reader = SyncRedisRateBudget(
                SimpleNamespace(eval=observe, close=lambda: None), namespace=namespace
            )
            assert not reader.take("one", 1, 60, strategy)[0]
            assert len(replies) == 1 and replies[0][0] == 0
            reader.close()
            assert not limiter._local.entries
            with pytest.raises(RuntimeError):
                with limiter.sync_redis_session(True, url, namespace=namespace):
                    pytest.fail("Second native owner admitted during retirement")
        finally:
            release.set()
        assert not request.result(timeout=1)[0]
    assert budget.pending == 0 and limiter._sync_budget is None
    assert not limiter._sync_owner_lock.locked()
    client.eval.assert_called_once()
    client.close.assert_called_once()
