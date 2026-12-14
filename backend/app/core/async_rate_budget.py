"""Atomic async Redis windows with shared admission; fail closed on uncertainty."""

import asyncio
from hashlib import sha256
import json
import math
import re
import time
from uuid import uuid4

from app.core.local_rate_budget import LocalRateBudget

# One key, one server clock and one atomic operation. A nonce keeps simultaneous
# arrivals distinct even when Redis reports the same timestamp.
SLIDING_SCRIPT = """
local clock = redis.call('TIME')
local now = tonumber(clock[1]) * 1000 + math.floor(tonumber(clock[2]) / 1000)
local window = tonumber(ARGV[1])
local limit = tonumber(ARGV[2])
local latest = redis.call('ZREVRANGE', KEYS[1], 0, 0, 'WITHSCORES')
local wall = now
if #latest > 0 then now = math.max(now, tonumber(latest[2])) end
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - window)
local count = redis.call('ZCARD', KEYS[1])
local allowed = 0
local retry = 0
if count < limit then
    redis.call('ZADD', KEYS[1], now, ARGV[3])
    redis.call('PEXPIRE', KEYS[1], window + now - wall)
    count = count + 1
    allowed = 1
else
    local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
    retry = math.max(1, math.ceil((tonumber(oldest[2]) + window - now) / 1000))
end
return {allowed, math.max(0, limit - count), math.floor((now + window) / 1000), retry}
"""


# Fixed windows share the same admission reservation and Redis connection pool.
# Only admitted requests are counted; the TTL ends at the server-clock boundary.
FIXED_SCRIPT = """
local clock = redis.call('TIME')
local now = tonumber(clock[1]) * 1000 + math.floor(tonumber(clock[2]) / 1000)
local window = tonumber(ARGV[1])
local limit = tonumber(ARGV[2])
local period = math.floor(now / window)
local state = redis.call('HMGET', KEYS[1], 'period', 'count')
local count = 0
if state[1] or state[2] then
    local previous = tonumber(state[1])
    local retained = tonumber(state[2])
    if not previous or not retained or previous < 0 or previous ~= math.floor(previous)
        or retained < 1 or retained > limit or retained ~= math.floor(retained) then
        return {-1, 0, math.floor(now / 1000) + 1, 1}
    end
    if previous > period then
        return {0, 0, math.floor(now / 1000) + 1, 1}
    end
    if previous == period then count = retained end
end
local deadline = (period + 1) * window
local reset = math.floor(deadline / 1000)
if count >= limit then
    return {0, 0, reset, math.max(1, math.ceil((deadline - now) / 1000))}
end
count = count + 1
redis.call('HSET', KEYS[1], 'period', period, 'count', count)
redis.call('PEXPIRE', KEYS[1], deadline - now)
return {1, limit - count, reset, 0}
"""


class AsyncRedisSlidingBudget:
    def __init__(
        self,
        client,
        *,
        namespace="delivery360:rate:v1",
        max_pending=64,
        timeout_seconds=0.25,
        max_identifier_length=512,
    ):
        if not isinstance(namespace, str) or not re.fullmatch(
            r"[\w:.-]{1,128}", namespace
        ):
            raise ValueError("Invalid rate namespace")
        if type(max_pending) is not int or not 1 <= max_pending <= 512:
            raise ValueError("Invalid Redis admission bound")
        if (
            type(timeout_seconds) not in (int, float)
            or not math.isfinite(timeout_seconds)
            or not 0.001 <= timeout_seconds <= 2
        ):
            raise ValueError("Invalid Redis admission timeout")
        if type(max_identifier_length) is not int or max_identifier_length < 1:
            raise ValueError("Invalid identity bound")
        self.client = client
        self.namespace = namespace
        self.max_pending = max_pending
        self.timeout_seconds = timeout_seconds
        self.max_identifier_length = max_identifier_length
        self.pending = 0

    def key(self, identifier, limit, window):
        digest = sha256(
            json.dumps([identifier, limit, window], separators=(",", ":")).encode()
        ).hexdigest()
        return self.namespace + ":" + digest

    @staticmethod
    def denied(limit):
        return False, dict(
            limit=limit, remaining=0, reset=int(time.time()) + 1, retry_after=1
        )

    def fixed_key(self, identifier, limit, window):
        # Sliding keys always end with a hex digest. A non-hex suffix also
        # isolates fixed keys from callers using a different valid namespace.
        return self.key(identifier, limit, window) + ":fixed"

    async def take(self, identifier, limit, window):
        return await self._take(identifier, limit, window, fixed=False)

    async def take_fixed(self, identifier, limit, window):
        return await self._take(identifier, limit, window, fixed=True)

    async def _take(self, identifier, limit, window, *, fixed):
        LocalRateBudget.validate(identifier, limit, window)
        # No await between checking/reserving: one event loop owns this instance.
        # No queue of waiting callers or detached work survives cancellation.
        if (
            len(identifier) > self.max_identifier_length
            or self.pending >= self.max_pending
        ):
            return self.denied(limit)
        self.pending += 1
        try:
            async with asyncio.timeout(self.timeout_seconds):
                values = await self.client.eval(
                    FIXED_SCRIPT if fixed else SLIDING_SCRIPT,
                    1,
                    (
                        self.fixed_key(identifier, limit, window)
                        if fixed
                        else self.key(identifier, limit, window)
                    ),
                    window * 1000,
                    limit,
                    uuid4().hex,
                )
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
                return self.denied(limit)
            return bool(values[0]), dict(
                limit=limit,
                remaining=values[1],
                reset=values[2],
                retry_after=None if values[0] else values[3],
            )
        except Exception:
            # A timeout may follow a committed EVAL. Never retry or spend a
            # separate local budget, which would permit unaccounted work.
            return self.denied(limit)
        finally:
            self.pending -= 1
