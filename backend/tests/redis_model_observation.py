"""Bounded, synthetic-only failure evidence for the native integer model test."""

import asyncio
from time import perf_counter

from tests.test_async_fixed_rate_budget import ClockRedis


class ObservedClockRedis(ClockRedis):
    """Forward the original EVAL once; never retain keys, scripts or error text."""

    def __init__(self, client, clock):
        super().__init__(client, clock)
        self.last_observation = None

    async def eval(self, script, *args):
        started = perf_counter()
        pool = getattr(self.client, "connection_pool", None)
        available = getattr(pool, "_available_connections", ())
        row = dict(
            clock_ms=self.clock.ms,
            reader_loops_match=[
                getattr(getattr(c, "_reader", None), "_loop", None)
                is asyncio.get_running_loop()
                for c in available[:2]
            ],
        )
        try:
            reply = await super().eval(script, *args)
            row["outcome"] = "returned"
            row["reply_type"] = type(reply).__name__
            if isinstance(reply, (list, tuple)):
                row["reply_length"] = len(reply)
                row["integer_fields"] = [
                    v if type(v) is int else None for v in reply[:4]
                ]
                row["field_types"] = [type(v).__name__ for v in reply[:4]]
            return reply
        except BaseException as error:
            row.update(outcome="raised", error_type=type(error).__name__)
            raise
        finally:
            row["elapsed_ms"] = round((perf_counter() - started) * 1000, 3)
            self.last_observation = row
