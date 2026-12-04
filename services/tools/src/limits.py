"""Per-domain rate limit and a small response cache."""

import asyncio
import time
from collections import OrderedDict, defaultdict
from collections.abc import Awaitable, Callable, Mapping

Clock = Callable[[], float]
Sleep = Callable[[float], Awaitable[None]]


class RateLimiter:
    """Keeps a minimum interval between two requests to the same host."""

    def __init__(
        self,
        intervals: Mapping[str, float],
        clock: Clock = time.monotonic,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self._intervals = intervals
        self._clock = clock
        self._sleep = sleep
        self._next: dict[str, float] = {}
        self._locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def wait(self, host: str) -> None:
        async with self._locks[host]:
            delay = self._next.get(host, 0.0) - self._clock()
            if delay > 0:
                await self._sleep(delay)
            self._next[host] = self._clock() + self._intervals.get(host, 1.0)


class TTLCache[Value]:
    """Least recently used cache whose entries expire.

    With `weigh` and `max_weight` the total size is bounded too: a count of entries alone let a few
    large pages fill the memory of the container.
    """

    def __init__(
        self,
        ttl: float,
        max_entries: int,
        clock: Clock = time.monotonic,
        weigh: Callable[[Value], int] | None = None,
        max_weight: int = 0,
    ) -> None:
        self._ttl = ttl
        self._max = max_entries
        self._clock = clock
        self._weigh = weigh
        self._max_weight = max_weight
        self._weight = 0
        self._items: OrderedDict[str, tuple[float, Value, int]] = OrderedDict()

    def _drop(self, key: str) -> None:
        self._weight -= self._items.pop(key)[2]

    def get(self, key: str) -> Value | None:
        item = self._items.get(key)
        if item is None:
            return None
        if item[0] <= self._clock():
            self._drop(key)
            return None
        self._items.move_to_end(key)
        return item[1]

    def put(self, key: str, value: Value) -> None:
        weight = self._weigh(value) if self._weigh else 0
        if key in self._items:
            self._drop(key)
        if self._weigh and weight > self._max_weight:
            return
        self._items[key] = (self._clock() + self._ttl, value, weight)
        self._weight += weight
        self._items.move_to_end(key)
        while len(self._items) > self._max or (self._weigh and self._weight > self._max_weight):
            self._drop(next(iter(self._items)))


class RunBudget:
    """Hard caps per run id, under the orchestrator's budget, which asks the user first.

    The caps sit above that budget so an approved extension still fits. shortcut: kept in memory
    for the newest runs only; move to Redis if M5 ever has more than one replica.
    """

    def __init__(self, caps: Mapping[str, int], max_runs: int = 1000) -> None:
        self._caps = caps
        self._max = max_runs
        self._used: OrderedDict[str, dict[str, int]] = OrderedDict()

    def spent_up(self, run_id: str, kind: str) -> bool:
        return self._used.get(run_id, {}).get(kind, 0) >= self._caps[kind]

    def add(self, run_id: str, kind: str, amount: int) -> None:
        used = self._used.setdefault(run_id, {})
        used[kind] = used.get(kind, 0) + amount
        self._used.move_to_end(run_id)
        while len(self._used) > self._max:
            self._used.popitem(last=False)
