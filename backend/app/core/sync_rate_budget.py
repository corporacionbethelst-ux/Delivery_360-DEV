"""Owned synchronous atomic Redis budgets; never run this client on HTTP's loop."""

from threading import Lock
from typing import Callable
from uuid import uuid4

from app.core.async_rate_budget import (
    AsyncRedisSlidingBudget,
    FIXED_SCRIPT,
    SLIDING_SCRIPT,
    TOKEN_SCRIPT,
)
from app.core.local_rate_budget import LocalRateBudget


class SyncRedisRateBudget:
    """Caller threads own all IO; close retires immediately and drains reservations."""

    def __init__(
        self,
        client,
        *,
        namespace="delivery360:rate:v1",
        max_pending=64,
        max_identifier_length=512,
    ):
        self._keys = AsyncRedisSlidingBudget(
            None,
            namespace=namespace,
            max_pending=max_pending,
            max_identifier_length=max_identifier_length,
        )
        self.client = client
        self.max_pending = max_pending
        self.pending = 0
        self._lock = Lock()
        self._closed = False
        self._client_closed = False
        self._close_completed = False
        self._close_error: BaseException | None = None
        self._on_closed: Callable[[], None] | None = None
        self._owner_notified = False

    def lifecycle_snapshot(self) -> dict[str, int]:
        """One locked copy; never close, stringify errors or use Redis IO."""
        with self._lock:
            return dict(
                pending=self.pending,
                capacity=self.max_pending,
                retired=int(self._closed),
                close_started=int(self._client_closed),
                close_completed=int(self._close_completed),
                close_failed=int(self._close_error is not None),
            )

    def _notify_owner(self) -> None:
        callback = None
        with self._lock:
            if self._close_completed and not self._owner_notified:
                callback = self._on_closed
                if callback is not None:
                    self._owner_notified = True
        if callback is not None:
            callback()

    def _finish_close(self) -> None:
        try:
            self.client.close()
        except BaseException as error:
            with self._lock:
                self._close_error = error
            raise
        with self._lock:
            self._close_completed = True
        self._notify_owner()

    def close(self, *, on_closed: Callable[[], None] | None = None) -> None:
        """Retire now; notify one owner only after the actual close succeeds.

        Pending caller threads retain their work and the last one closes the
        client. No waiter thread or blocking drain is added to context teardown.
        """
        with self._lock:
            if on_closed is not None:
                if self._on_closed is not None and self._on_closed is not on_closed:
                    raise RuntimeError("Redis rate close owner already registered")
                self._on_closed = on_closed
            self._closed = True
            close = self.pending == 0 and not self._client_closed
            if close:
                self._client_closed = True
            error = self._close_error
        if error is not None:
            raise error
        if close:
            self._finish_close()
        else:
            self._notify_owner()

    def take(self, identifier, limit, window, strategy="sliding_window"):
        LocalRateBudget.validate(identifier, limit, window)
        with self._lock:
            if (
                self._closed
                or len(identifier) > self._keys.max_identifier_length
                or self.pending >= self.max_pending
            ):
                return self._keys.denied(limit)
            self.pending += 1
        try:
            if strategy == "fixed_window":
                script, key = FIXED_SCRIPT, self._keys.fixed_key(
                    identifier, limit, window
                )
            elif strategy == "token_bucket":
                script, key = TOKEN_SCRIPT, self._keys.token_key(
                    identifier, limit, window
                )
            else:
                script, key = SLIDING_SCRIPT, self._keys.key(identifier, limit, window)
            values = self.client.eval(script, 1, key, window * 1000, limit, uuid4().hex)
            with self._lock:
                if self._closed:
                    return self._keys.denied(limit)
            if (
                not isinstance(values, (list, tuple))
                or len(values) != 4
                or any(type(value) is not int for value in values)
                or values[0] not in (0, 1)
                or not 0 <= values[1] <= limit
                or values[2] < 1
                or (values[0] == 1 and values[3] != 0)
                or (values[0] == 0 and (values[1] != 0 or not 1 <= values[3] <= window))
            ):
                return self._keys.denied(limit)
            return bool(values[0]), dict(
                limit=limit,
                remaining=values[1],
                reset=values[2],
                retry_after=None if values[0] else values[3],
            )
        except Exception:
            # An uncertain EVAL may have committed. Never retry or spend local credit.
            return self._keys.denied(limit)
        finally:
            with self._lock:
                self.pending -= 1
                close = self._closed and self.pending == 0 and not self._client_closed
                if close:
                    self._client_closed = True
            if close:
                self._finish_close()
