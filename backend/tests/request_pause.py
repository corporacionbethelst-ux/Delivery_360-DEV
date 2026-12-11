"""Pause an operation while a separate database session changes policy.

Use AsyncClient/ASGITransport so the request and its checkpoint share one loop.
The request is always released or cancelled and drained before fixtures close.
"""

import asyncio
from asyncio import timeout as timeout_scope
from collections.abc import AsyncIterator, Coroutine
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Any, Generic, TypeVar

from httpx import Response

T = TypeVar("T")


class OperationPause(Generic[T]):
    def __init__(self, *, timeout: float = 30):
        self.timeout = timeout
        self._entered = asyncio.Event()
        self._release = asyncio.Event()

    async def pause(self) -> None:
        self._entered.set()
        await self._release.wait()

    def _premature_message(self, result: T) -> str:
        return "Operation completed before its policy checkpoint"

    @asynccontextmanager
    async def run(
        self, operation: Coroutine[Any, Any, T]
    ) -> AsyncIterator[asyncio.Task[T]]:
        pending = asyncio.create_task(operation)
        entered = asyncio.create_task(self._entered.wait())
        try:
            # One deadline covers entry, the competing transaction and response.
            async with timeout_scope(self.timeout):
                await asyncio.wait(
                    (pending, entered), return_when=asyncio.FIRST_COMPLETED
                )
                if pending.done():
                    result = pending.result()  # Preserve the original exception.
                    raise AssertionError(self._premature_message(result))
                yield pending
                self._release.set()
                await pending
        finally:
            self._release.set()
            for task in (pending, entered):
                if not task.done():
                    task.cancel()
            await asyncio.gather(pending, entered, return_exceptions=True)


class RequestPause(OperationPause[Response]):
    def _premature_message(self, response: Response) -> str:
        return (
            "Request completed before its policy checkpoint: "
            f"HTTP {response.status_code}"
        )

    def request(
        self, request: Coroutine[Any, Any, Response]
    ) -> AbstractAsyncContextManager[asyncio.Task[Response]]:
        return self.run(request)
