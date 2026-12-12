"""Bounded per-process windows; never evict a live budget to admit a new one."""

from collections import deque
from dataclasses import dataclass
from heapq import heappop, heappush
from math import ceil, floor, isfinite
from threading import RLock

Key = tuple[str, str, int, int]


@dataclass
class _Window:
    deadline: float
    count: int = 0
    events: deque[float] | None = None


class LocalRateBudget:
    def __init__(self, buckets: int, events: int, identifier_length: int):
        for value in (buckets, events, identifier_length):
            if type(value) is not int or value < 1:
                raise ValueError("Local rate storage bounds must be positive integers")
        self.max_buckets = buckets
        self.max_events = events
        self.max_identifier_length = identifier_length
        self.entries: dict[Key, _Window] = {}
        # Exactly one timer per live window, including while requests are denied.
        self.expirations: list[tuple[float, Key]] = []
        self.event_count = 0
        self._now: float | None = None
        self._lock = RLock()

    @staticmethod
    def validate(identifier: str, limit: int, window: int) -> None:
        if not isinstance(identifier, str):
            raise ValueError("Rate identity must be text")
        if any(
            type(v) is not int or not 1 <= v <= 2_147_483_647 for v in (limit, window)
        ):
            raise ValueError("Rate policy values must be positive 32-bit integers")

    def _expire(self, now: float) -> None:
        while self.expirations and self.expirations[0][0] <= now:
            _, key = heappop(self.expirations)
            state = self.entries[key]
            if state.events is not None:
                # Match the addition used to schedule the timer: subtraction at
                # a fractional boundary can round differently and loop forever.
                while state.events and state.events[0] + key[3] <= now:
                    state.events.popleft()
                    self.event_count -= 1
                if state.events:
                    state.deadline = state.events[0] + key[3]
                    heappush(self.expirations, (state.deadline, key))
                    continue
            del self.entries[key]

    @staticmethod
    def _info(limit: int, remaining: int, reset: int, retry: int | None) -> dict:
        return dict(limit=limit, remaining=remaining, reset=reset, retry_after=retry)

    def _pressure(self, limit: int, now: float) -> tuple[bool, dict]:
        deadline = self.expirations[0][0] if self.expirations else now + 1
        return False, self._info(limit, 0, ceil(deadline), max(1, ceil(deadline - now)))

    def take(
        self, strategy: str, identifier: str, limit: int, window: int, now: float
    ) -> tuple[bool, dict]:
        self.validate(identifier, limit, window)
        if not isfinite(now):
            raise ValueError("Rate clock must be finite")
        with self._lock:
            # A backwards wall-clock adjustment must not refill an active budget.
            now = max(now, self._now) if self._now is not None else now
            self._now = now
            self._expire(now)
            if len(identifier) > self.max_identifier_length:
                return False, self._info(limit, 0, ceil(now + 1), 1)
            key = (strategy, identifier, limit, window)
            state = self.entries.get(key)
            if state is None:
                if len(self.entries) >= self.max_buckets or (
                    strategy == "sliding_window" and self.event_count >= self.max_events
                ):
                    return self._pressure(limit, now)
                deadline = (
                    (floor(now / window) + 1) * window
                    if strategy == "fixed_window"
                    else now + window
                )
                state = _Window(
                    deadline, events=deque() if strategy == "sliding_window" else None
                )
                self.entries[key] = state
                heappush(self.expirations, (deadline, key))
            if state.events is None:
                if state.count >= limit:
                    return False, self._info(
                        limit,
                        0,
                        int(state.deadline),
                        max(1, ceil(state.deadline - now)),
                    )
                state.count += 1
                return True, self._info(
                    limit, limit - state.count, int(state.deadline), None
                )
            if len(state.events) >= limit:
                return False, self._info(
                    limit, 0, int(now + window), max(1, int(state.deadline - now))
                )
            if self.event_count >= self.max_events:
                return self._pressure(limit, now)
            state.events.append(now)
            self.event_count += 1
            return True, self._info(
                limit, limit - len(state.events), int(now + window), None
            )
