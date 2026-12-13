"""Bounded per-process windows; never evict a live budget to admit a new one."""

from collections import deque
from dataclasses import dataclass
from heapq import heappop, heappush
from math import ceil, floor, isfinite, nextafter
from threading import RLock

Key = tuple[str, str, int, int]
TICKS_PER_SECOND = 1_000_000_000


@dataclass
class _Window:
    deadline: float
    count: int = 0
    events: deque[float] | None = None
    debt: int | None = None
    checked_tick: int = 0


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
            if state.debt is not None:
                self._repay(state, self._ticks(now), key[2])
                if state.debt:
                    state.deadline = self._bucket_deadline(state, key[2], now)
                    heappush(self.expirations, (state.deadline, key))
                    continue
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
    def _ticks(now: float) -> int:
        numerator, denominator = now.as_integer_ratio()
        return numerator * TICKS_PER_SECOND // denominator

    @staticmethod
    def _ceil_div(numerator: int, denominator: int) -> int:
        return -(-numerator // denominator)

    @staticmethod
    def _repay(state: _Window, tick: int, limit: int) -> None:
        assert state.debt is not None
        state.debt = max(0, state.debt - (tick - state.checked_tick) * limit)
        state.checked_tick = tick

    def _bucket_deadline(self, state: _Window, limit: int, now: float) -> float:
        assert state.debt is not None and state.debt > 0
        target = state.checked_tick + self._ceil_div(state.debt, limit)
        deadline = target / TICKS_PER_SECOND
        numerator, denominator = deadline.as_integer_ratio()
        if numerator * TICKS_PER_SECOND < target * denominator:
            deadline = nextafter(deadline, float("inf"))
        return nextafter(now, float("inf")) if deadline <= now else deadline

    def _take_bucket(
        self, state: _Window, limit: int, window: int, now: float
    ) -> tuple[bool, dict]:
        # Debt is measured in nanoseconds * tokens: integer arithmetic keeps
        # fractional replenishment without repeated floating-point refills.
        tick = self._ticks(now)
        self._repay(state, tick, limit)
        assert state.debt is not None
        cost = window * TICKS_PER_SECOND
        capacity = limit * cost
        allowed = state.debt + cost <= capacity
        if allowed:
            state.debt += cost
        remaining = (capacity - state.debt) // cost
        reset = self._ceil_div(tick * limit + state.debt, limit * TICKS_PER_SECOND)
        retry = (
            None
            if allowed
            else max(
                1,
                self._ceil_div(state.debt + cost - capacity, limit * TICKS_PER_SECOND),
            )
        )
        return allowed, self._info(limit, remaining, reset, retry)

    def snapshot(self) -> dict[str, int]:
        """Read retained memory without charging traffic or advancing the clock."""
        with self._lock:
            return dict(
                retained_budgets=len(self.entries),
                retained_events=self.event_count,
                retained_timers=len(self.expirations),
                retained_token_budgets=sum(
                    s.debt is not None for s in self.entries.values()
                ),
                bucket_capacity=self.max_buckets,
                event_capacity=self.max_events,
                identifier_length_capacity=self.max_identifier_length,
            )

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
                if strategy == "token_bucket":
                    state = _Window(now + window, debt=0, checked_tick=self._ticks(now))
                    result = self._take_bucket(state, limit, window, now)
                    state.deadline = self._bucket_deadline(state, limit, now)
                    self.entries[key] = state
                    heappush(self.expirations, (state.deadline, key))
                    return result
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
            if state.debt is not None:
                return self._take_bucket(state, limit, window, now)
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
