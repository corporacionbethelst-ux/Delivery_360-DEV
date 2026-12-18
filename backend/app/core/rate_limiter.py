"""
Rate limiter with bounded per-process fixed/sliding/token fallback budgets.
Legacy synchronous adapters stay separate from the opt-in atomic asyncio HTTP path.
"""

import asyncio
import time
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar
from threading import Lock, current_thread
from typing import Tuple

from app.core.local_rate_budget import LocalRateBudget


async def _close_async_redis_budget(budget, client) -> None:
    await budget.wait_drained()
    await client.aclose()


class RateLimiter:
    """
    Limitador de tasa de peticiones con soporte para múltiples estrategias
    """

    def __init__(
        self,
        redis_client=None,
        *,
        max_local_buckets=4096,
        max_local_events=65536,
        max_identifier_length=512,
    ):
        self.redis = redis_client
        self._async_budget = None
        self._sync_budget = None
        self._async_local_only = ContextVar(
            "delivery360_rate_local_async", default=None
        )
        self._sync_owner_lock = Lock()
        self._local = LocalRateBudget(
            max_local_buckets, max_local_events, max_identifier_length
        )
        self._local_storage = self._local.entries

    def is_allowed(
        self,
        identifier: str,
        max_requests: int = 100,
        window_seconds: int = 60,
        strategy: str = "sliding_window",
    ) -> Tuple[bool, dict]:
        """
        Verifica si la petición está permitida

        Args:
            identifier: Identificador único (IP, user_id, etc.)
            max_requests: Máximo de peticiones permitidas
            window_seconds: Ventana de tiempo en segundos
            strategy: Estrategia ('fixed_window', 'sliding_window', 'token_bucket')

        Returns:
            Tuple[permitido, info_adicional]
        """
        self._local.validate(identifier, max_requests, window_seconds)
        if self._async_local_only.get() is current_thread():
            now = time.time()
            return self._local.take(
                (
                    strategy
                    if strategy in {"fixed_window", "token_bucket"}
                    else "sliding_window"
                ),
                identifier,
                max_requests,
                window_seconds,
                int(now) if strategy == "fixed_window" else now,
            )
        sync_budget = self._sync_budget
        if sync_budget is not None:
            return sync_budget.take(identifier, max_requests, window_seconds, strategy)
        if strategy == "fixed_window":
            return self._fixed_window(identifier, max_requests, window_seconds)
        elif strategy == "sliding_window":
            return self._sliding_window(identifier, max_requests, window_seconds)
        elif strategy == "token_bucket":
            return self._token_bucket(identifier, max_requests, window_seconds)
        else:
            return self._sliding_window(identifier, max_requests, window_seconds)

    @contextmanager
    def sync_redis_session(self, enabled, url, *, namespace="delivery360:rate:v1"):
        """Opt-in worker-only client; never changes the async HTTP backend."""
        if not enabled:
            yield
            return
        if not self._sync_owner_lock.acquire(blocking=False):
            raise RuntimeError("Synchronous Redis rate budget already started")
        budget = None
        client = None
        try:
            from redis import Redis
            from redis.backoff import NoBackoff
            from redis.retry import Retry
            from app.core.sync_rate_budget import SyncRedisRateBudget

            client = Redis.from_url(
                url,
                socket_connect_timeout=0.2,
                socket_timeout=0.2,
                max_connections=64,
                retry=Retry(NoBackoff(), 0),
                retry_on_timeout=False,
                retry_on_error=[],
                health_check_interval=0,
                decode_responses=False,
            )
            budget = SyncRedisRateBudget(
                client,
                namespace=namespace,
                max_identifier_length=self._local.max_identifier_length,
            )
            self._sync_budget = budget
            yield
        finally:
            if budget is not None:

                def release_owner():
                    self._sync_budget = None
                    self._sync_owner_lock.release()

                # close() can return while reserved worker threads still run.
                # Keep their retired budget and owner lock until the client has
                # actually closed; HTTP continues using its separate backend.
                budget.close(on_closed=release_owner)
            else:
                try:
                    if client is not None:
                        client.close()
                finally:
                    self._sync_owner_lock.release()

    @asynccontextmanager
    async def redis_session(self, enabled, url):
        """Own the optional asyncio client inside the application's event loop."""
        if not enabled:
            yield
            return
        from redis.asyncio import Redis
        from app.core.async_rate_budget import AsyncRedisSlidingBudget

        client = Redis.from_url(
            url,
            socket_connect_timeout=0.2,
            socket_timeout=0.2,
            max_connections=64,
            retry_on_timeout=False,
        )
        budget = AsyncRedisSlidingBudget(client)
        if self._async_budget is not None:
            await client.aclose()
            raise RuntimeError("Redis rate budget already started")
        self._async_budget = budget
        try:
            yield
        finally:
            budget.retire()
            cleanup = asyncio.create_task(
                _close_async_redis_budget(budget, client),
                name="delivery360-rate-redis-close",
            )
            cancelled = False
            while not cleanup.done():
                try:
                    await asyncio.shield(cleanup)
                except asyncio.CancelledError:
                    # Keep the retiring owner installed and finish its cleanup
                    # before propagating even repeated caller cancellation.
                    cancelled = True
            cleanup.result()
            # Failed/cancelled client cleanup leaves the retired owner in place:
            # new calls must not silently consume a fresh local budget.
            self._async_budget = None
            if cancelled:
                raise asyncio.CancelledError

    async def is_allowed_async(
        self,
        identifier,
        max_requests=100,
        window_seconds=60,
        strategy="sliding_window",
    ):
        """HTTP uses atomic async Redis only when explicitly enabled at startup."""
        budget = self._async_budget
        if budget is not None and getattr(budget, "retired", False) is True:
            self._local.validate(identifier, max_requests, window_seconds)
            return budget.denied(max_requests)
        if self._async_budget is not None and strategy == "token_bucket":
            return await self._async_budget.take_token(
                identifier, max_requests, window_seconds
            )
        if self._async_budget is not None and strategy == "fixed_window":
            return await self._async_budget.take_fixed(
                identifier, max_requests, window_seconds
            )
        if self._async_budget is not None and strategy == "sliding_window":
            return await self._async_budget.take(
                identifier, max_requests, window_seconds
            )
        if self.redis is None:
            # Preserve the public local strategy callback, even if a synchronous
            # owner starts during that callback. Context is isolated per task.
            token = self._async_local_only.set(current_thread())
            try:
                return self.is_allowed(
                    identifier, max_requests, window_seconds, strategy
                )
            finally:
                self._async_local_only.reset(token)
        # Legacy synchronous Redis adapters remain available to sync callers.
        # HTTP must never invoke a blocking client on its event loop.
        self._local.validate(identifier, max_requests, window_seconds)
        return self._local.take(
            (
                strategy
                if strategy in {"fixed_window", "token_bucket"}
                else "sliding_window"
            ),
            identifier,
            max_requests,
            window_seconds,
            time.time(),
        )

    def _fixed_window(
        self, identifier: str, max_requests: int, window_seconds: int
    ) -> Tuple[bool, dict]:
        """
        Ventana fija simple
        """
        current_time = int(time.time())
        window_key = f"rate_limit:{identifier}:{current_time // window_seconds}"

        if self.redis:
            try:
                count = self.redis.incr(window_key)
                if count == 1:
                    self.redis.expire(window_key, window_seconds)

                remaining = max(0, max_requests - count)
                reset_time = ((current_time // window_seconds) + 1) * window_seconds

                return count <= max_requests, {
                    "limit": max_requests,
                    "remaining": remaining,
                    "reset": reset_time,
                    "retry_after": (
                        None if count <= max_requests else reset_time - current_time
                    ),
                }
            except Exception:
                pass

        # Fallback local
        return self._local_fixed_window(
            identifier, max_requests, window_seconds, current_time
        )

    def _sliding_window(
        self, identifier: str, max_requests: int, window_seconds: int
    ) -> Tuple[bool, dict]:
        """
        Ventana deslizante más precisa
        """
        current_time = time.time()
        window_start = current_time - window_seconds

        if self.redis:
            try:
                key = f"rate_limit:sliding:{identifier}"

                # Remover timestamps antiguos
                self.redis.zremrangebyscore(key, 0, window_start)

                # Contar peticiones actuales
                request_count = self.redis.zcard(key)

                if request_count < max_requests:
                    self.redis.zadd(key, {str(current_time): current_time})
                    self.redis.expire(key, window_seconds)

                    remaining = max_requests - request_count - 1
                    return True, {
                        "limit": max_requests,
                        "remaining": remaining,
                        "reset": int(current_time + window_seconds),
                        "retry_after": None,
                    }
                else:
                    # Obtener timestamp más antiguo para calcular retry_after
                    oldest = self.redis.zrange(key, 0, 0, withscores=True)
                    retry_after = (
                        int(oldest[0][1] + window_seconds - current_time)
                        if oldest
                        else window_seconds
                    )

                    return False, {
                        "limit": max_requests,
                        "remaining": 0,
                        "reset": int(current_time + window_seconds),
                        "retry_after": max(1, retry_after),
                    }
            except Exception:
                pass

        # Fallback local
        return self._local_sliding_window(
            identifier, max_requests, window_seconds, current_time
        )

    def _token_bucket(
        self, identifier: str, max_requests: int, window_seconds: int
    ) -> Tuple[bool, dict]:
        """
        Token bucket para rate limiting más suave
        """
        current_time = time.time()
        refill_rate = max_requests / window_seconds  # tokens por segundo

        if self.redis:
            try:
                key = f"rate_limit:bucket:{identifier}"

                # Obtener estado actual
                bucket_data = self.redis.hgetall(key)

                if bucket_data:
                    tokens = float(bucket_data.get(b"tokens", max_requests))
                    last_update = float(bucket_data.get(b"last_update", current_time))

                    # Refill tokens basados en tiempo transcurrido
                    elapsed = current_time - last_update
                    tokens = min(max_requests, tokens + (elapsed * refill_rate))
                else:
                    tokens = max_requests
                    last_update = current_time

                if tokens >= 1:
                    tokens -= 1
                    self.redis.hset(
                        key, mapping={"tokens": tokens, "last_update": current_time}
                    )
                    self.redis.expire(key, window_seconds * 2)

                    return True, {
                        "limit": max_requests,
                        "remaining": int(tokens),
                        "reset": int(
                            current_time + (max_requests - tokens) / refill_rate
                        ),
                        "retry_after": None,
                    }
                else:
                    # Calcular tiempo hasta próximo token
                    retry_after = (1 - tokens) / refill_rate

                    return False, {
                        "limit": max_requests,
                        "remaining": 0,
                        "reset": int(current_time + retry_after),
                        "retry_after": max(1, int(retry_after)),
                    }
            except Exception:
                pass

        return self._local.take(
            "token_bucket", identifier, max_requests, window_seconds, current_time
        )

    def redis_storage_status(self) -> dict[str, int]:
        """Snapshots of captured owners, not cross-process health or quota totals."""
        owners = (("async", self._async_budget), ("sync", self._sync_budget))
        result = {}
        for name, owner in owners:
            fields = ["pending", "capacity", "retired"]
            if name == "sync":
                fields += ["close_started", "close_completed", "close_failed"]
            snapshot = owner.lifecycle_snapshot() if owner is not None else {}
            result[name + "_present"] = int(owner is not None)
            for field in fields:
                result[name + "_" + field] = snapshot.get(field, 0)
        return result

    def local_storage_status(self) -> dict[str, int]:
        return self._local.snapshot()

    def _local_fixed_window(
        self, identifier: str, max_requests: int, window_seconds: int, current_time: int
    ) -> Tuple[bool, dict]:
        return self._local.take(
            "fixed_window", identifier, max_requests, window_seconds, current_time
        )

    def _local_sliding_window(
        self,
        identifier: str,
        max_requests: int,
        window_seconds: int,
        current_time: float,
    ) -> Tuple[bool, dict]:
        return self._local.take(
            "sliding_window", identifier, max_requests, window_seconds, current_time
        )

    def get_usage_stats(self, identifier: str, window_seconds: int = 3600) -> dict:
        """
        Obtiene estadísticas de uso para un identificador
        """
        current_time = time.time()
        window_start = current_time - window_seconds

        stats = {
            "identifier": identifier,
            "window_seconds": window_seconds,
            "total_requests": 0,
            "requests_per_minute": 0,
            "peak_minute": None,
            "current_rate": "unknown",
        }

        if self.redis:
            try:
                # Contar requests en la ventana
                key = f"rate_limit:sliding:{identifier}"
                total = self.redis.zcount(key, window_start, current_time)
                stats["total_requests"] = total
                stats["requests_per_minute"] = round(total / (window_seconds / 60), 2)
            except Exception:
                pass

        return stats


# Instancia global para usar en toda la aplicación
rate_limiter = RateLimiter()


def check_rate_limit(
    identifier: str, max_requests: int = 100, window_seconds: int = 60
) -> Tuple[bool, dict]:
    """
    Función helper para verificar rate limit rápidamente
    """
    return rate_limiter.is_allowed(identifier, max_requests, window_seconds)
