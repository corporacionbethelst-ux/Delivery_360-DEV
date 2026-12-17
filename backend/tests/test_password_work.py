"""Real worker admission, cancellation boundaries, bounded state and ASGI recovery."""

import asyncio
from contextlib import asynccontextmanager, AsyncExitStack
from contextvars import ContextVar
from threading import Event, get_ident
import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from app.core import password_work as core
from app.core.password_work import PasswordWork


async def wait_for(event):
    async with asyncio.timeout(10):
        while not event.is_set():
            await asyncio.sleep(0.001)


@asynccontextmanager
async def occupied(pool):
    entered, release, stopped = Event(), Event(), Event()

    def worker():
        entered.set()
        try:
            assert release.wait(10), "Test worker was not released"
            return "completed"
        finally:
            stopped.set()

    task = asyncio.create_task(pool.run(worker))
    try:
        await wait_for(entered)
        yield task
    finally:
        # Sibling occupied contexts still own their reservations. Waiting for the
        # entire pool to reach zero deadlocks their ordered cleanup.
        remaining = max(0, pool.snapshot()["reserved"] - 1)
        release.set()
        await wait_for(stopped)
        results = await asyncio.gather(task, return_exceptions=True)
        if not task.cancelled():
            assert results == ["completed"], "Test worker failed before release"
        async with asyncio.timeout(10):
            while pool.snapshot()["reserved"] > remaining:
                await asyncio.sleep(0.001)


@pytest.mark.parametrize("capacity", [0, -1, 33, True, 1.0, "4", None])
def test_invalid_capacity_is_rejected(capacity):
    with pytest.raises(ValueError):
        PasswordWork(capacity)


@pytest.mark.parametrize("capacity", [1, 4, 32])
async def test_all_slots_bounded_and_new_work_rejected_immediately(capacity):
    pool = PasswordWork(capacity)
    async with AsyncExitStack() as stack:
        for _ in range(capacity):
            await stack.enter_async_context(occupied(pool))
        assert pool.snapshot() == dict(
            capacity=capacity, reserved=capacity, running=capacity, queued=0
        )
        for _ in range(100):
            with pytest.raises(HTTPException) as error:
                await pool.run(lambda: pytest.fail("Overloaded work executed"))
            assert error.value.status_code == 503 and error.value.headers == {
                "Retry-After": "2"
            }
        assert pool.snapshot()["reserved"] == capacity
    assert pool.snapshot()["reserved"] == pool.snapshot()["running"] == 0
    assert await pool.run(lambda: "next") == "next"


async def test_arguments_context_thread_boundary_and_loop_progress():
    pool = PasswordWork(1)
    context = ContextVar("password_work_test_context", default="missing")
    context.set("caller-context")
    caller_thread = get_ident()

    def worker(a, *, b):
        assert get_ident() != caller_thread
        return a + b, context.get()

    assert await pool.run(worker, 2, b=3) == (5, "caller-context")
    async with occupied(pool):
        assert await asyncio.wait_for(asyncio.sleep(0, result="alive"), 1) == "alive"


@pytest.mark.parametrize("failure", [RuntimeError, ValueError, KeyboardInterrupt])
async def test_worker_exceptions_preserved_and_release_capacity(failure):
    pool = PasswordWork(1)
    error = failure("worker failure")

    def fail():
        raise error

    with pytest.raises(failure) as observed:
        await pool.run(fail)
    assert observed.value is error
    assert pool.snapshot()["reserved"] == pool.snapshot()["running"] == 0
    assert await pool.run(lambda: 7) == 7


async def test_cancelled_running_request_retains_slot_until_actual_worker_exit():
    pool = PasswordWork(1)
    async with occupied(pool) as task:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert pool.snapshot() == dict(capacity=1, reserved=1, running=1, queued=0)
        for _ in range(20):
            with pytest.raises(HTTPException):
                await pool.run(
                    lambda: pytest.fail("Cancelled request released live CPU work")
                )
    assert await pool.run(lambda: "available") == "available"


@pytest.mark.parametrize("cancel", [False, True])
async def test_queued_slots_count_and_withdrawn_work_cannot_start(monkeypatch, cancel):
    pool = PasswordWork(1)
    scheduled = asyncio.Event()
    unblock = asyncio.Event()
    saved, executed = [], []

    async def delayed(invoke):
        saved.append(invoke)
        scheduled.set()
        await unblock.wait()
        return invoke()

    monkeypatch.setattr(core.to_thread, "run_sync", delayed)
    task = asyncio.create_task(pool.run(lambda: executed.append(True)))
    await asyncio.wait_for(scheduled.wait(), 10)
    assert pool.snapshot() == dict(capacity=1, reserved=1, running=0, queued=1)
    with pytest.raises(HTTPException):
        await pool.run(lambda: None)
    if cancel:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert pool.snapshot()["reserved"] == 0
        with pytest.raises(RuntimeError, match="withdrawn"):
            saved[0]()
        assert executed == []
    else:
        unblock.set()
        await task
        assert executed == [True]
    assert pool.snapshot()["reserved"] == pool.snapshot()["running"] == 0


async def test_dispatch_failure_releases_reservation(monkeypatch):
    pool = PasswordWork(1)

    async def fail(invoke):
        raise RuntimeError("dispatcher failure")

    monkeypatch.setattr(core.to_thread, "run_sync", fail)
    with pytest.raises(RuntimeError, match="dispatcher failure"):
        await pool.run(lambda: pytest.fail("Dispatcher did not accept work"))
    assert pool.snapshot() == dict(capacity=1, reserved=0, running=0, queued=0)


async def test_snapshot_is_copy_and_cannot_release_work():
    pool = PasswordWork(1)
    async with occupied(pool):
        for _ in range(100):
            copy = pool.snapshot()
            copy["reserved"] = 0
        assert pool.snapshot()["reserved"] == pool.snapshot()["running"] == 1


async def test_shared_wrapper_real_asgi_overload_health_and_recovery(monkeypatch):
    pool = PasswordWork(1)
    monkeypatch.setattr(core, "password_work", pool)
    app = FastAPI()

    @app.post("/password")
    async def password():
        return {"result": await core.run_password_work(lambda: "ok")}

    @app.get("/health")
    async def health():
        return {"alive": True}

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        async with occupied(pool):
            response = await client.post("/password")
            assert (
                response.status_code == 503 and response.headers["retry-after"] == "2"
            )
            assert "contraseñas" in response.json()["detail"]
            assert (await client.get("/health")).json() == {"alive": True}
        assert (await client.post("/password")).json() == {"result": "ok"}


@pytest.mark.parametrize("capacity", [1, 8, 32])
def test_settings_accept_valid_capacity(capacity):
    from app.core.config import Settings

    assert Settings(PASSWORD_WORK_CAPACITY=capacity).PASSWORD_WORK_CAPACITY == capacity


@pytest.mark.parametrize("capacity", [0, -1, 33])
def test_settings_reject_unbounded_capacity(capacity):
    from app.core.config import Settings
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Settings(PASSWORD_WORK_CAPACITY=capacity)


@pytest.mark.parametrize("cancel", [False, True])
async def test_real_shared_thread_pool_wait_counts_against_password_capacity(cancel):
    import anyio

    limiter = anyio.to_thread.current_default_thread_limiter()
    original = limiter.total_tokens
    entered, release = Event(), Event()
    pool = PasswordWork(1)
    executed = []

    def unrelated():
        entered.set()
        assert release.wait(10)

    limiter.total_tokens = 1
    blocker = asyncio.create_task(anyio.to_thread.run_sync(unrelated))
    pending = None
    try:
        await wait_for(entered)
        pending = asyncio.create_task(pool.run(lambda: executed.append(True)))
        async with asyncio.timeout(10):
            while pool.snapshot()["queued"] != 1:
                await asyncio.sleep(0.001)
        assert pool.snapshot() == dict(capacity=1, reserved=1, running=0, queued=1)
        with pytest.raises(HTTPException):
            await pool.run(lambda: None)
        if cancel:
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
            assert pool.snapshot()["reserved"] == 0
        release.set()
        await blocker
        if not cancel:
            await pending
        assert executed == ([] if cancel else [True])
    finally:
        release.set()
        if pending is not None and not pending.done():
            pending.cancel()
        await asyncio.gather(
            blocker, *([pending] if pending else []), return_exceptions=True
        )
        limiter.total_tokens = original
    assert pool.snapshot()["reserved"] == 0


@pytest.mark.parametrize("capacity", [1, 3])
async def test_one_process_pool_is_shared_across_independent_event_loops(capacity):
    from concurrent.futures import ThreadPoolExecutor

    pool = PasswordWork(capacity)
    async with AsyncExitStack() as stack:
        for _ in range(capacity):
            await stack.enter_async_context(occupied(pool))

        def attempt():
            async def check():
                with pytest.raises(HTTPException):
                    await pool.run(
                        lambda: pytest.fail("Another loop bypassed the process quota")
                    )
                return pool.snapshot()["reserved"]

            return asyncio.run(check())

        with ThreadPoolExecutor(max_workers=8) as executor:
            results = list(executor.map(lambda _: attempt(), range(32)))
        assert results == [capacity] * 32
    assert pool.snapshot()["reserved"] == 0
