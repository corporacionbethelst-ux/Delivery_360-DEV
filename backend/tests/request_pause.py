"""Pause a native ASGI request while a separate database session changes policy.

Use AsyncClient/ASGITransport so the request and its checkpoint share one loop.
The request is always released or cancelled and drained before fixtures close.
"""

import asyncio
from asyncio import timeout as timeout_scope
from collections.abc import AsyncIterator, Coroutine
from contextlib import asynccontextmanager
from typing import Any

from httpx import Response


class RequestPause:
    def __init__(self, *, timeout: float = 30):
        self.timeout = timeout
        self._entered = asyncio.Event()
        self._release = asyncio.Event()

    async def pause(self) -> None:
        self._entered.set()
        await self._release.wait()

    @asynccontextmanager
    async def request(
        self, request: Coroutine[Any, Any, Response]
    ) -> AsyncIterator[asyncio.Task[Response]]:
        pending = asyncio.create_task(request)
        entered = asyncio.create_task(self._entered.wait())
        try:
            # One deadline covers entry, the competing transaction and response.
            async with timeout_scope(self.timeout):
                await asyncio.wait(
                    (pending, entered), return_when=asyncio.FIRST_COMPLETED
                )
                if pending.done():
                    response = pending.result()  # Preserve the original exception.
                    raise AssertionError(
                        "Request completed before its policy checkpoint: "
                        f"HTTP {response.status_code}"
                    )
                yield pending
                self._release.set()
                await pending
        finally:
            self._release.set()
            for task in (pending, entered):
                if not task.done():
                    task.cancel()
            await asyncio.gather(pending, entered, return_exceptions=True)
