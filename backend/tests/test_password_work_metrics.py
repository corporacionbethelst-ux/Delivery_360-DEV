"""Observe real CPU reservations without admitting work or disclosing identities."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
import json

import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from prometheus_client import REGISTRY
from prometheus_client.parser import text_string_to_metric_families

from app.core import password_work as core
from app.core.password_work import PasswordWork
from app.middleware.rate_limit_middleware import RateLimitMiddleware
from app.monitoring import metrics as api
from app.monitoring import password_metrics as telemetry
from app.monitoring.health_check import router as health_router
from tests.test_password_work import occupied, wait_for


def coherent(snapshot):
    assert set(snapshot) == {
        "capacity",
        "reserved",
        "running",
        "queued",
        "admitted",
        "rejected",
        "completed",
        "failed",
        "withdrawn",
    }
    assert all(type(value) is int and value >= 0 for value in snapshot.values())
    assert snapshot["reserved"] == snapshot["running"] + snapshot["queued"]
    assert snapshot["reserved"] <= snapshot["capacity"]
    assert snapshot["admitted"] == (
        snapshot["completed"] + snapshot["withdrawn"] + snapshot["reserved"]
    )
    assert snapshot["failed"] <= snapshot["completed"]


def samples(body):
    return {
        sample.name: (sample.value, sample.labels)
        for family in text_string_to_metric_families(body.decode())
        for sample in family.samples
        if sample.name.startswith("delivery360_password_work_")
    }


def test_initial_metrics_preserve_the_existing_four_field_snapshot():
    pool = PasswordWork(4)
    assert pool.snapshot() == dict(capacity=4, reserved=0, running=0, queued=0)
    snapshot = pool.metrics_snapshot()
    coherent(snapshot)
    assert sum(value for key, value in snapshot.items() if key != "capacity") == 0


async def test_nested_worker_fixture_releases_its_slot_without_waiting_for_siblings():
    """The old fixture waited for zero while sibling workers were still held."""
    pool = PasswordWork(2)
    async with occupied(pool):
        inner = occupied(pool)
        await inner.__aenter__()
        try:
            assert pool.snapshot()["reserved"] == 2
            await asyncio.wait_for(inner.__aexit__(None, None, None), 2)
            assert pool.snapshot() == dict(capacity=2, reserved=1, running=1, queued=0)
        finally:
            await inner.__aexit__(None, None, None)
    assert pool.snapshot()["reserved"] == 0


async def test_detached_metrics_cannot_release_real_running_work():
    pool = PasswordWork(1)
    async with occupied(pool):
        for _ in range(100):
            snapshot = pool.metrics_snapshot()
            coherent(snapshot)
            snapshot.update(reserved=0, running=0, admitted=999)
        assert pool.metrics_snapshot()["reserved"] == 1
        assert pool.metrics_snapshot()["admitted"] == 1
    assert pool.metrics_snapshot()["completed"] == 1


@pytest.mark.parametrize("capacity", [1, 4, 32])
async def test_overload_counts_attempts_without_invoking_or_allocating_work(capacity):
    from contextlib import AsyncExitStack

    pool = PasswordWork(capacity)
    async with AsyncExitStack() as stack:
        for _ in range(capacity):
            await stack.enter_async_context(occupied(pool))
        for _ in range(25):
            with pytest.raises(HTTPException) as error:
                await pool.run(lambda: pytest.fail("Rejected function executed"))
            assert error.value.status_code == 503
            assert error.value.headers == {"Retry-After": "2"}
        snapshot = pool.metrics_snapshot()
        coherent(snapshot)
        assert snapshot["admitted"] == snapshot["running"] == capacity
        assert snapshot["rejected"] == 25 and snapshot["completed"] == 0
    coherent(pool.metrics_snapshot())
    assert pool.metrics_snapshot()["completed"] == capacity


@pytest.mark.parametrize("result", [False, None, "private-hash-value"])
async def test_normal_return_values_count_cpu_completion_not_authentication(result):
    pool = PasswordWork(1)
    assert await pool.run(lambda: result) is result
    snapshot = pool.metrics_snapshot()
    coherent(snapshot)
    assert snapshot["completed"] == 1 and snapshot["failed"] == 0
    assert "private-hash-value" not in json.dumps(snapshot)


@pytest.mark.parametrize("failure", [ValueError, RuntimeError, KeyboardInterrupt])
async def test_exception_counts_once_and_preserves_the_original_exception(failure):
    pool = PasswordWork(1)
    error = failure("private-error-details")

    def fail():
        raise error

    with pytest.raises(failure) as observed:
        await pool.run(fail)
    assert observed.value is error
    snapshot = pool.metrics_snapshot()
    coherent(snapshot)
    assert snapshot["completed"] == snapshot["failed"] == 1
    assert "private-error-details" not in json.dumps(snapshot)
    assert await pool.run(lambda: "next") == "next"
    assert pool.metrics_snapshot()["completed"] == 2


async def test_cancelled_running_request_is_not_a_withdrawn_or_completed_worker():
    pool = PasswordWork(1)
    async with occupied(pool) as task:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        snapshot = pool.metrics_snapshot()
        coherent(snapshot)
        assert snapshot["running"] == 1
        assert snapshot["withdrawn"] == snapshot["completed"] == 0
        with pytest.raises(HTTPException):
            await pool.run(lambda: pytest.fail("Running slot was released early"))
    snapshot = pool.metrics_snapshot()
    coherent(snapshot)
    assert snapshot["completed"] == 1 and snapshot["withdrawn"] == 0


@pytest.mark.parametrize("failure", ["cancel", "dispatch"])
async def test_before_start_release_is_withdrawn_without_function_failure(
    monkeypatch, failure
):
    pool = PasswordWork(1)
    scheduled, unblock = asyncio.Event(), asyncio.Event()
    saved, invoked = [], []

    async def delayed(invoke):
        saved.append(invoke)
        scheduled.set()
        await unblock.wait()
        raise RuntimeError("private-dispatch-error")

    monkeypatch.setattr(core.to_thread, "run_sync", delayed)
    task = asyncio.create_task(pool.run(lambda: invoked.append(True)))
    try:
        await asyncio.wait_for(scheduled.wait(), 10)
        snapshot = pool.metrics_snapshot()
        coherent(snapshot)
        assert snapshot["queued"] == 1 and snapshot["running"] == 0
        if failure == "cancel":
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        else:
            unblock.set()
            with pytest.raises(RuntimeError, match="private-dispatch-error"):
                await task
        snapshot = pool.metrics_snapshot()
        coherent(snapshot)
        assert snapshot["withdrawn"] == 1
        assert snapshot["completed"] == snapshot["failed"] == 0
        with pytest.raises(RuntimeError, match="withdrawn"):
            saved[0]()
        assert pool.metrics_snapshot() == snapshot and invoked == []
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


@pytest.mark.parametrize("cancel", [False, True])
async def test_real_thread_pool_queue_has_observable_reservation_until_release(cancel):
    import anyio
    from threading import Event

    limiter = anyio.to_thread.current_default_thread_limiter()
    original = limiter.total_tokens
    entered, release = Event(), Event()
    pool = PasswordWork(1)

    def unrelated():
        entered.set()
        assert release.wait(10)

    limiter.total_tokens = 1
    blocker = asyncio.create_task(anyio.to_thread.run_sync(unrelated))
    pending = None
    try:
        await wait_for(entered)
        pending = asyncio.create_task(pool.run(lambda: "done"))
        async with asyncio.timeout(10):
            while pool.metrics_snapshot()["queued"] != 1:
                await asyncio.sleep(0.001)
        coherent(pool.metrics_snapshot())
        if cancel:
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
        release.set()
        await blocker
        if not cancel:
            assert await pending == "done"
    finally:
        release.set()
        if pending and not pending.done():
            pending.cancel()
        await asyncio.gather(
            blocker, *([pending] if pending else []), return_exceptions=True
        )
        limiter.total_tokens = original
    snapshot = pool.metrics_snapshot()
    coherent(snapshot)
    assert snapshot["withdrawn"] == int(cancel)
    assert snapshot["completed"] == int(not cancel)


async def test_real_hash_and_false_verification_are_completed_cpu_work():
    from app.core.security import hash_password, verify_password

    pool = PasswordWork(1)
    encoded = await pool.run(hash_password, "synthetic-password-183")
    assert await pool.run(verify_password, "incorrect-password", encoded) is False
    snapshot = pool.metrics_snapshot()
    coherent(snapshot)
    assert snapshot["admitted"] == snapshot["completed"] == 2
    assert snapshot["failed"] == 0 and encoded not in json.dumps(snapshot)


async def test_independent_event_loops_share_atomic_rejection_and_snapshot_counts():
    pool = PasswordWork(1)
    async with occupied(pool):

        def observe(_):
            async def rejected():
                with pytest.raises(HTTPException):
                    await pool.run(lambda: pytest.fail("Process capacity bypassed"))
                snapshot = pool.metrics_snapshot()
                coherent(snapshot)
                return snapshot

            return asyncio.run(rejected())

        with ThreadPoolExecutor(max_workers=8) as executor:
            results = list(executor.map(observe, range(50)))
        assert len(results) == 50 and pool.metrics_snapshot()["rejected"] == 50
    coherent(pool.metrics_snapshot())
    assert pool.metrics_snapshot()["completed"] == 1


def test_fixed_families_no_labels_or_global_registration(monkeypatch):
    pool = PasswordWork(4)
    monkeypatch.setattr(core, "password_work", pool)
    names = set(REGISTRY._names_to_collectors)
    before = pool.metrics_snapshot()
    for _ in range(50):
        body = telemetry.password_work_metrics()
        values = samples(body)
        assert len(values) == 9 and all(labels == {} for _, labels in values.values())
        assert all(
            value == 0
            for name, (value, _) in values.items()
            if not name.endswith("_capacity")
        )
        families = list(text_string_to_metric_families(body.decode()))
        assert len(families) == 9
        assert sum(family.type == "counter" for family in families) == 5
        assert sum(family.type == "gauge" for family in families) == 4
        assert b"_created" not in body and b"password=" not in body
    assert (
        pool.metrics_snapshot() == before
        and set(REGISTRY._names_to_collectors) == names
    )


async def test_real_metrics_and_liveness_remain_read_only_when_cpu_pool_is_full(
    monkeypatch,
):
    pool = PasswordWork(1)
    monkeypatch.setattr(core, "password_work", pool)
    app = FastAPI()
    app.include_router(api.metrics_router, prefix="/metrics")
    app.include_router(health_router, prefix="/health")
    app.add_middleware(RateLimitMiddleware)
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        async with occupied(pool):
            with pytest.raises(HTTPException):
                await pool.run(lambda: "unused")
            before = pool.metrics_snapshot()
            for _ in range(5):
                response = await client.get("/metrics")
                assert response.status_code == 200
                assert response.headers["cache-control"] == "no-store"
                assert "text/plain" in response.headers["content-type"]
                values = samples(response.content)
                assert len(values) == 9
                assert values["delivery360_password_work_running"] == (1, {})
                assert values["delivery360_password_work_rejected_total"] == (1, {})
                assert b"python_info" in response.content
                assert (
                    b"delivery360_rate_limiter_local_retained_budgets"
                    in response.content
                )
                assert (await client.get("/health/live")).json() == {"status": "alive"}
            assert pool.metrics_snapshot() == before
        response = await client.get("/metrics")
        assert samples(response.content)[
            "delivery360_password_work_completed_total"
        ] == (1, {})
        assert samples(response.content)["delivery360_password_work_reserved"] == (
            0,
            {},
        )
