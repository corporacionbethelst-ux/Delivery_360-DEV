"""Pause real administrative bcrypt in its worker, independent of fixture loops."""

import asyncio
from threading import Event, get_ident
from types import SimpleNamespace

import anyio
import pytest

from app.api.v1 import users
from app.core import security
from tests.request_pause import OperationPause

PASSWORD = "AdminHash170-valid!"


@pytest.fixture
async def admin_hash_probe(monkeypatch):
    loop_thread = get_ident()
    original = security.hash_password
    state = SimpleNamespace(
        checkpoint=OperationPause(),
        calls=[],
        stopped=Event(),
        failure=False,
        entered=asyncio.Queue(),
    )

    def observed(password):
        assert get_ident() != loop_thread, "Administrative bcrypt blocked the loop"
        assert isinstance(password, str) and password == PASSWORD
        state.calls.append(get_ident())
        try:
            anyio.from_thread.run(state.entered.put, True)
            anyio.from_thread.run(state.checkpoint.pause)
            if state.failure:
                raise RuntimeError("injected administrative hash failure")
            return original(password)
        finally:
            state.stopped.set()

    monkeypatch.setattr(users, "hash_password", observed)
    monkeypatch.setattr(security, "hash_password", observed)
    yield state
    if state.calls:
        async with asyncio.timeout(30):
            assert await asyncio.to_thread(state.stopped.wait, 30)
