"""Failure and cancellation contracts for native request checkpoints."""

import asyncio

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from starlette.responses import Response as ASGIResponse

from tests.request_pause import OperationPause, RequestPause


@pytest.fixture
async def deadline(monkeypatch):
    # Keep a safety bound, but trigger expiration only at the phase under test.
    scope = asyncio.timeout(30)
    monkeypatch.setattr("tests.request_pause.timeout_scope", lambda _: scope)
    return scope


@pytest.mark.asyncio
async def test_real_asgi_request_waits_for_competing_policy_change():
    pause = RequestPause()
    app = FastAPI()
    state = {"role": "SUPERADMIN"}

    @app.patch("/operation")
    async def operation():
        await pause.pause()
        return ASGIResponse(status_code=403 if state["role"] == "CLIENTE" else 200)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        async with pause.request(client.patch("/operation")) as pending:
            assert not pending.done()
            state["role"] = "CLIENTE"
        assert pending.done() and pending.result().status_code == 403


@pytest.mark.asyncio
async def test_real_asgi_response_before_checkpoint_fails_with_http_status():
    pause = RequestPause()
    app = FastAPI()

    @app.patch("/operation")
    async def operation():
        return ASGIResponse(status_code=401)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        with pytest.raises(AssertionError, match="before.*checkpoint: HTTP 401"):
            async with pause.request(client.patch("/operation")):
                pytest.fail("A response without a checkpoint must not enter the body")


@pytest.mark.asyncio
async def test_request_error_before_checkpoint_is_preserved():
    pause = RequestPause()
    error = RuntimeError("request failed before pause")

    async def operation():
        raise error

    with pytest.raises(RuntimeError) as caught:
        async with pause.request(operation()):
            pytest.fail("The failing request must not enter the body")
    assert caught.value is error


@pytest.mark.asyncio
async def test_request_error_after_release_is_preserved():
    pause = RequestPause()
    error = RuntimeError("request failed after release")

    async def operation():
        await pause.pause()
        raise error

    with pytest.raises(RuntimeError) as caught:
        async with pause.request(operation()) as pending:
            assert not pending.done()
    assert caught.value is error and pending.done()


@pytest.mark.asyncio
async def test_body_failure_cancels_and_drains_request_before_teardown():
    pause = RequestPause()
    stopped = asyncio.Event()
    error = ValueError("competing transaction failed")

    async def operation():
        try:
            await pause.pause()
            pytest.fail("A failed test body must not resume the business operation")
        finally:
            stopped.set()

    with pytest.raises(ValueError) as caught:
        async with pause.request(operation()) as pending:
            raise error
    assert caught.value is error and stopped.is_set() and pending.cancelled()


@pytest.mark.asyncio
async def test_missing_checkpoint_times_out_and_drains_request(deadline):
    pause = RequestPause()
    stopped = asyncio.Event()
    requests = []

    async def operation():
        requests.append(asyncio.current_task())
        try:
            deadline.reschedule(asyncio.get_running_loop().time())
            await asyncio.Event().wait()
        finally:
            stopped.set()

    with pytest.raises(TimeoutError):
        async with pause.request(operation()):
            pytest.fail("An absent checkpoint must not enter the body")
    assert stopped.is_set() and requests[0].cancelled()


@pytest.mark.asyncio
async def test_response_timeout_cancels_and_drains_request(deadline):
    pause = RequestPause()
    stopped = asyncio.Event()

    async def operation():
        try:
            await pause.pause()
            deadline.reschedule(asyncio.get_running_loop().time())
            await asyncio.Event().wait()
        finally:
            stopped.set()

    with pytest.raises(TimeoutError):
        async with pause.request(operation()) as pending:
            assert not pending.done()
    assert stopped.is_set() and pending.cancelled()


@pytest.mark.asyncio
async def test_competing_transaction_deadline_also_drains_request(deadline):
    pause = RequestPause()
    stopped = asyncio.Event()

    async def operation():
        try:
            await pause.pause()
        finally:
            stopped.set()

    with pytest.raises(TimeoutError):
        async with pause.request(operation()) as pending:
            deadline.reschedule(asyncio.get_running_loop().time())
            await asyncio.Event().wait()
    assert stopped.is_set() and pending.cancelled()


@pytest.mark.asyncio
async def test_caller_cancellation_drains_request_before_context_finishes():
    pause = RequestPause()
    body_entered, stopped = asyncio.Event(), asyncio.Event()
    requests = []

    async def operation():
        requests.append(asyncio.current_task())
        try:
            await pause.pause()
        finally:
            stopped.set()

    async def scenario():
        async with pause.request(operation()):
            body_entered.set()
            await asyncio.Event().wait()

    caller = asyncio.create_task(scenario())
    await asyncio.wait_for(body_entered.wait(), 1)
    caller.cancel()
    with pytest.raises(asyncio.CancelledError):
        await caller
    assert stopped.is_set() and requests[0].cancelled()


@pytest.mark.asyncio
async def test_checkpoint_can_be_reentered_by_the_same_request():
    pause = RequestPause()

    async def operation():
        await pause.pause()
        await pause.pause()
        return Response(status_code=200)

    async with pause.request(operation()) as pending:
        assert not pending.done()
    assert pending.result().status_code == 200


@pytest.mark.asyncio
@pytest.mark.parametrize("value", [None, {"accepted": True}])
async def test_operation_pause_preserves_arbitrary_result_identity(value):
    checkpoint = OperationPause()

    async def operation():
        await checkpoint.pause()
        return value

    async with checkpoint.run(operation()) as pending:
        assert not pending.done()
    assert pending.result() is value


@pytest.mark.asyncio
@pytest.mark.parametrize("value", [None, {"accepted": True}])
async def test_operation_pause_rejects_premature_non_http_results(value):
    checkpoint = OperationPause()

    async def operation():
        return value

    with pytest.raises(AssertionError, match="Operation completed before"):
        async with checkpoint.run(operation()):
            pytest.fail("A premature result must not enter the competing transaction")


@pytest.mark.asyncio
async def test_expected_service_rejection_is_observed_after_checkpoint():
    checkpoint = OperationPause()
    error = ValueError("account changed")

    async def operation():
        await checkpoint.pause()
        raise error

    async def rejected():
        with pytest.raises(ValueError) as caught:
            await operation()
        return caught

    async with checkpoint.run(rejected()) as pending:
        assert not pending.done()
    assert pending.result().value is error


@pytest.mark.asyncio
async def test_expected_service_rejection_before_checkpoint_cannot_false_pass():
    checkpoint = OperationPause()

    async def rejected():
        with pytest.raises(ValueError) as caught:
            raise ValueError("rejected before account was changed")
        return caught

    with pytest.raises(AssertionError, match="Operation completed before"):
        async with checkpoint.run(rejected()):
            pytest.fail("A rejection before the checkpoint must not count as success")
