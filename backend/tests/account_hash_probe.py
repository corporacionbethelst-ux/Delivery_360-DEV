"""Observe the real AnyIO worker boundary without blocking the test event loop."""

import asyncio
from threading import get_ident
from types import SimpleNamespace

import anyio
import pytest

from app.api.v1 import auth
from app.core.security import hash_password
from app.services import user_service
from tests.request_pause import OperationPause

PASSWORD = "AccountHash168-valid!"


class HashFailure(RuntimeError):
    pass


@pytest.fixture
async def hash_probe(monkeypatch):
    loop = asyncio.get_running_loop()
    loop_thread = get_ident()
    state = SimpleNamespace(
        checkpoint=OperationPause(),
        hashed=await asyncio.to_thread(hash_password, PASSWORD),
        calls=[],
        failure=False,
        stopped=asyncio.Event(),
    )

    def observe(password):
        # Fail immediately on the old implementation, rather than freezing it.
        assert get_ident() != loop_thread, "Password hashing blocked the event loop"
        assert password == PASSWORD
        state.calls.append(get_ident())
        try:
            anyio.from_thread.run(state.checkpoint.pause)
            if state.failure:
                raise HashFailure("injected hash failure")
            return state.hashed
        finally:
            loop.call_soon_threadsafe(state.stopped.set)

    monkeypatch.setattr(auth, "hash_password", observe)
    monkeypatch.setattr(user_service, "get_password_hash", observe)
    yield state
    if state.calls:
        async with asyncio.timeout(30):
            await state.stopped.wait()
