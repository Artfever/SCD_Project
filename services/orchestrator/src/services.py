"""HTTP calls to the other modules: timeouts, retries with backoff, and recording."""

import asyncio
import json
import logging
import time
from collections import Counter
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import httpx2

from src.tracing import Tracer

log = logging.getLogger("orchestrator")

Sleep = Callable[[float], Awaitable[None]]


class ServiceError(Exception):
    """A module did not give a usable answer. `status` is None when it was not reached."""

    def __init__(self, service: str, status: int | None, detail: str) -> None:
        super().__init__(f"{service}: {status or 'unreachable'} {detail}")
        self.service = service
        self.status = status
        self.detail = detail


@dataclass(frozen=True)
class Reply:
    body: Any
    # Trace step of the exchange, the parent of whatever the agent did inside it
    step_id: int | None


def path_for(template: str, *parts: object) -> str:
    """Fill `{}` placeholders with URL encoded values."""
    return template.format(*(quote(str(part), safe="") for part in parts))


def encode(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


class ServiceClient:
    def __init__(
        self,
        urls: Mapping[str, str],
        client: httpx2.AsyncClient,
        backoff: float = 0.5,
        sleep: Sleep = asyncio.sleep,
        metrics: Counter[str] | None = None,
    ) -> None:
        self.urls = urls
        self.client = client
        self.backoff = backoff
        self.sleep = sleep
        self.metrics: Counter[str] = metrics if metrics is not None else Counter()

    async def request(
        self,
        service: str,
        method: str,
        path: str,
        *,
        body: Any = None,
        params: Mapping[str, str | int] | None = None,
        timeout: float = 30.0,
        attempts: int = 1,
        tracer: Tracer | None = None,
        agent: str = "orchestrator",
    ) -> Reply:
        """Retry only unreachable services and 5xx answers, and only when `attempts` allows."""
        query = dict(params) if params else None
        sent = encode({"params": query, "json": body})
        tool = f"http:{method} {service}{path}"
        status: int | None = None
        answer: Any = None
        problem = ""
        for attempt in range(1, attempts + 1):
            started = time.monotonic()
            status, answer, problem = None, None, ""
            try:
                # The outer limit also covers transports that ignore their own timeout
                async with asyncio.timeout(timeout):
                    response = await self.client.request(
                        method,
                        self.urls[service] + path,
                        json=body,
                        params=query,
                        timeout=timeout,
                    )
                status = response.status_code
                answer = response.json() if response.content else None
            except TimeoutError:
                problem = "ReadTimeout"
            except httpx2.HTTPError as error:
                problem = type(error).__name__
            except ValueError:
                problem = "invalid JSON"
            if not problem and status is not None and status >= 400:
                problem = f"status {status}"
            step = None
            if tracer is not None:
                answered = status is not None and problem != "invalid JSON"
                recorded = {"status": status, "body": answer} if answered else {"error": problem}
                step = tracer.add(
                    agent,
                    "tool_call",
                    tool,
                    input=sent,
                    output=encode(recorded),
                    latency_ms=int((time.monotonic() - started) * 1000),
                    retries=attempt - 1,
                    error=problem or None,
                )
            if not problem:
                return Reply(answer, step)
            log.warning("%s attempt %d failed: %s", tool, attempt, problem)
            retryable = status is None or status >= 500 or problem == "invalid JSON"
            if attempt == attempts or not retryable:
                break
            self.metrics["retries"] += 1
            await self.sleep(self.backoff * 2 ** (attempt - 1))
        detail = answer.get("detail") if isinstance(answer, dict) else None
        raise ServiceError(service, status, detail if isinstance(detail, str) else problem)
