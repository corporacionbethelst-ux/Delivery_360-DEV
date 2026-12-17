"""Bound password CPU work, including reservations waiting for a worker thread."""

from collections.abc import Callable
from dataclasses import dataclass
from threading import Lock
from typing import ParamSpec, TypeVar

from anyio import to_thread
from fastapi import HTTPException

from app.core.config import settings

P = ParamSpec("P")
T = TypeVar("T")


@dataclass
class _Reservation:
    state: str = "queued"


class PasswordWork:
    """Process-local, immediate admission; SQL/ORM objects stay with the caller."""

    def __init__(self, capacity: int):
        if type(capacity) is not int or not 1 <= capacity <= 32:
            raise ValueError("Password work capacity must be an integer from 1 to 32")
        self.capacity = capacity
        self._lock = Lock()
        self._reserved = 0
        self._running = 0
        self._counts = dict(admitted=0, rejected=0, completed=0, failed=0, withdrawn=0)

    def snapshot(self) -> dict[str, int]:
        with self._lock:
            return dict(
                capacity=self.capacity,
                reserved=self._reserved,
                running=self._running,
                queued=self._reserved - self._running,
            )

    def metrics_snapshot(self) -> dict[str, int]:
        """One coherent copy of CPU work, never credentials or HTTP/SQL outcomes."""
        with self._lock:
            return dict(
                capacity=self.capacity,
                reserved=self._reserved,
                running=self._running,
                queued=self._reserved - self._running,
                **self._counts,
            )

    async def run(
        self, function: Callable[P, T], *args: P.args, **kwargs: P.kwargs
    ) -> T:
        ticket = _Reservation()
        with self._lock:
            if self._reserved >= self.capacity:
                self._counts["rejected"] += 1
                raise HTTPException(
                    status_code=503,
                    detail="El servicio de contraseñas está ocupado. Intenta nuevamente en unos segundos.",
                    headers={"Retry-After": "2"},
                )
            self._reserved += 1
            self._counts["admitted"] += 1

        def invoke() -> T:
            with self._lock:
                # A cancelled waiter may have relinquished its reservation before
                # the thread starts. It must never execute work without a slot.
                if ticket.state != "queued":
                    raise RuntimeError("Password work reservation was withdrawn")
                ticket.state = "running"
                self._running += 1
            failed = True
            try:
                result = function(*args, **kwargs)
                failed = False
                return result
            finally:
                # The worker owns release after it starts, even if the request's
                # asyncio Task was cancelled and stopped waiting for the result.
                with self._lock:
                    self._counts["completed"] += 1
                    self._counts["failed"] += int(failed)
                    self._running -= 1
                    self._reserved -= 1
                    ticket.state = "released"

        try:
            return await to_thread.run_sync(invoke)
        finally:
            with self._lock:
                if ticket.state == "queued":
                    ticket.state = "released"
                    self._reserved -= 1
                    self._counts["withdrawn"] += 1


password_work = PasswordWork(settings.PASSWORD_WORK_CAPACITY)


async def run_password_work(
    function: Callable[P, T], *args: P.args, **kwargs: P.kwargs
) -> T:
    return await password_work.run(function, *args, **kwargs)
