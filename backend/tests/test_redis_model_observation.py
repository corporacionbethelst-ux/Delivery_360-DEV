"""Diagnostic forwarding, cancellation and privacy without real network IO."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from tests.redis_model_observation import ObservedClockRedis


@pytest.mark.asyncio
async def test_observer_preserves_script_time_arguments_reply_and_single_eval():
    result = [0, 0, 660, 20]
    operation = AsyncMock(return_value=result)
    observer = ObservedClockRedis(
        SimpleNamespace(eval=operation), SimpleNamespace(ms=600003)
    )
    script = "local now = redis.call('TIME'); return now"
    args = (1, "private-key", 60000, 3, "private-member")
    assert await observer.eval(script, *args) is result
    operation.assert_awaited_once_with("local now = {'600','3000'}; return now", *args)
    row = observer.last_observation
    assert row["clock_ms"] == 600003 and row["integer_fields"] == result
    assert row["field_types"] == ["int"] * 4 and row["reply_length"] == 4
    assert row["elapsed_ms"] >= 0 and row["reader_loops_match"] == []
    assert "private" not in str(row) and "script" not in row


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failure", [ConnectionError, TimeoutError, RuntimeError, asyncio.CancelledError]
)
async def test_observer_preserves_exception_identity_and_never_records_message(failure):
    error = failure("private-error-with-credentials")
    operation = AsyncMock(side_effect=error)
    observer = ObservedClockRedis(
        SimpleNamespace(eval=operation), SimpleNamespace(ms=600003)
    )
    with pytest.raises(failure) as caught:
        await observer.eval("return redis.call('TIME')", 1, "private-key", 60000, 3)
    assert caught.value is error and operation.await_count == 1
    row = observer.last_observation
    assert row["outcome"] == "raised" and row["error_type"] == failure.__name__
    assert "private" not in str(row) and "reply_type" not in row


@pytest.mark.asyncio
async def test_observer_bounds_malformed_reply_and_retains_only_numeric_fields():
    result = [1, "private-response", True, 0] + ["private-overflow"] * 1000
    operation = AsyncMock(return_value=result)
    observer = ObservedClockRedis(
        SimpleNamespace(eval=operation), SimpleNamespace(ms=600003)
    )
    assert await observer.eval("return {}") is result
    assert observer.last_observation["integer_fields"] == [1, None, None, 0]
    assert observer.last_observation["reply_length"] == 1004
    assert len(str(observer.last_observation)) < 400
    assert "private" not in str(observer.last_observation)
    operation.return_value = None
    assert await observer.eval("return nil") is None
    assert "integer_fields" not in observer.last_observation
    assert observer.last_observation["reply_type"] == "NoneType"


@pytest.mark.asyncio
async def test_observer_records_available_reader_loop_without_exposing_connections():
    loop = asyncio.get_running_loop()
    pool = SimpleNamespace(
        _available_connections=[
            SimpleNamespace(_reader=SimpleNamespace(_loop=loop)),
            SimpleNamespace(_reader=SimpleNamespace(_loop=object())),
            SimpleNamespace(_reader=SimpleNamespace(_loop=object())),
        ]
    )
    operation = AsyncMock(return_value=[0, 0, 660, 20])
    observer = ObservedClockRedis(
        SimpleNamespace(eval=operation, connection_pool=pool),
        SimpleNamespace(ms=600003),
    )
    await observer.eval("return {}")
    assert observer.last_observation["reader_loops_match"] == [True, False]
    assert "object at" not in str(observer.last_observation)
