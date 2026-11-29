"""Fixed window rate limits, shared through Redis when it is configured."""

import logging
import math
import time
from collections.abc import Callable
from typing import Protocol

from redis import RedisError
from redis import asyncio as redis_asyncio

log = logging.getLogger("gateway")

WINDOW_SECONDS = 60
Clock = Callable[[], float]


class RateLimiter(Protocol):
    async def hit(self, key: str, limit: int) -> int:
        """Count one request. 0 when allowed, otherwise the seconds to wait."""
        ...

    async def close(self) -> None: ...


def _window(now: float) -> tuple[int, int]:
    """The current window number and the seconds until it ends."""
    number = int(now // WINDOW_SECONDS)
    return number, max(1, math.ceil((number + 1) * WINDOW_SECONDS - now))


class MemoryLimiter:
    """Per process: with several replicas each one allows the full limit."""

    def __init__(self, clock: Clock = time.time, max_keys: int = 10_000) -> None:
        self._clock = clock
        self._max_keys = max_keys
        self._counts: dict[str, tuple[int, int]] = {}

    async def hit(self, key: str, limit: int) -> int:
        number, remaining = _window(self._clock())
        window, count = self._counts.get(key, (number, 0))
        count = count + 1 if window == number else 1
        if len(self._counts) >= self._max_keys:
            self._counts = {k: v for k, v in self._counts.items() if v[0] == number}
        self._counts[key] = (number, count)
        return remaining if count > limit else 0

    async def close(self) -> None:
        return None


class RedisLimiter:
    """Falls back to a local count when Redis fails: still limited, never unavailable."""

    def __init__(self, url: str, clock: Clock = time.time) -> None:
        self._client = redis_asyncio.Redis.from_url(url, socket_timeout=1, socket_connect_timeout=1)
        self._clock = clock
        self._fallback = MemoryLimiter(clock)

    async def hit(self, key: str, limit: int) -> int:
        number, remaining = _window(self._clock())
        name = f"rl:{key}:{number}"
        try:
            async with self._client.pipeline(transaction=True) as pipeline:
                pipeline.incr(name)
                pipeline.expire(name, WINDOW_SECONDS)
                count = (await pipeline.execute())[0]
        except RedisError as error:
            log.warning("rate limit store failed: %s", type(error).__name__)
            return await self._fallback.hit(key, limit)
        return remaining if int(count) > limit else 0

    async def close(self) -> None:
        await self._client.aclose()


def limiter_from_url(url: str | None) -> RateLimiter:
    return RedisLimiter(url) if url else MemoryLimiter()
