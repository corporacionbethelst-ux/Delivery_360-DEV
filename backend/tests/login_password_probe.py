"""Pause real bcrypt verification in its AnyIO worker without sharing SQL state."""

import asyncio
from threading import get_ident
from types import SimpleNamespace

import anyio
import pytest

from app.api.v1 import auth
from app.core.security import hash_password
from app.services.auth_service import AuthService
from tests.request_pause import OperationPause

PASSWORD = "PasswordLogin169-valid!"


@pytest.fixture
async def login_probe(monkeypatch):
    loop = asyncio.get_running_loop()
    loop_thread = get_ident()
    state = SimpleNamespace(
        checkpoint=OperationPause(),
        hashed=await asyncio.to_thread(hash_password, PASSWORD),
        calls=[],
        failure=False,
        stopped=asyncio.Event(),
    )
    api_verify = auth.verify_password
    facade_verify = AuthService.verify_password

    def observed(plain, stored, verify):
        assert (
            get_ident() != loop_thread
        ), "Password verification blocked the event loop"
        assert isinstance(plain, str) and isinstance(stored, str)
        assert stored == state.hashed
        state.calls.append(get_ident())
        try:
            anyio.from_thread.run(state.checkpoint.pause)
            if state.failure:
                raise RuntimeError("injected verification failure")
            return verify(plain, stored)
        finally:
            loop.call_soon_threadsafe(state.stopped.set)

    def public(plain, stored):
        return observed(plain, stored, api_verify)

    def compatible(self, plain, stored):
        return observed(plain, stored, lambda p, h: facade_verify(self, p, h))

    monkeypatch.setattr(auth, "verify_password", public)
    monkeypatch.setattr(AuthService, "verify_password", compatible)
    yield state
    if state.calls:
        async with asyncio.timeout(30):
            await state.stopped.wait()
