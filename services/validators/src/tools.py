"""The tools of the agents: knowledge base, analyst and scorer, each call recorded."""

import json
import logging
import threading
import time
from collections import Counter
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

import httpx2
from pydantic import BaseModel, ValidationError

from src.models import Call, EvidenceItem
from src.text import tokens_estimate

log = logging.getLogger("validators")

SEARCH_K = 15
TRACE_CHARS = 4000
# Ingestion adds cards every few hours, so a cached search may be at most this old
RETRIEVAL_TTL_SECONDS = 900
CACHE_TIMEOUT_SECONDS = 2.0


class Metrics:
    """Counters shared by the request threads."""

    NAMES = (
        "assessments",
        "scores",
        "abstentions",
        "fallbacks",
        "invalid_outputs",
        "tool_errors",
        "blocked_injections",
        "retrieval_cache_hits",
    )

    def __init__(self) -> None:
        self._counts: Counter[str] = Counter()
        self._lock = threading.Lock()

    def add(self, name: str, amount: int = 1) -> None:
        with self._lock:
            self._counts[name] += amount

    def render(self) -> str:
        return "".join(f"validators_{name}_total {self._counts[name]}\n" for name in self.NAMES)


class Niche(BaseModel):
    id: str
    name: str
    terms: list[str] = []
    size: int = 0
    trend_slope: float = 0.0


class Gap(BaseModel):
    id: str
    description: str
    complaints: int = 0


class Card(BaseModel):
    id: str
    name: str
    summary: str = ""
    customer: str = ""
    stage: str = "unknown"


class SearchResults(BaseModel):
    results: list[EvidenceItem]


@dataclass(frozen=True)
class Endpoints:
    kb: str = "http://kb:8000"
    analyst: str = "http://analyst:8000"
    scorer: str = "http://scorer:8000"
    profile: str = "http://profile:8000"
    orchestrator: str = "http://orchestrator:8000"
    search_timeout: float = 20.0
    scorer_timeout: float = 150.0


def clip(value: Any) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= TRACE_CHARS else text[:TRACE_CHARS] + "..."


def elapsed_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


class Toolbox:
    """The tools of one agent during one request. `calls` becomes the response trace."""

    def __init__(
        self,
        agent: str,
        client: httpx2.Client,
        endpoints: Endpoints,
        metrics: Metrics,
        cache_scope: dict[str, Any] | None = None,
        run_id: str | None = None,
        report: Callable[[Call], None] | None = None,
    ) -> None:
        self.run_id = run_id
        self.report = report
        # The cache key of M2 apart from the query: user, profile and rubric versions. None: no
        # cache, as when the fine-tuning dataset is built
        self.cache_scope = cache_scope
        self.agent = f"{agent}_scorer"
        self.client = client
        self.endpoints = endpoints
        self.metrics = metrics
        self.calls: list[Call] = []

    def done(self, call: Call) -> None:
        """Report a finished call, so the run shows it before the assessment is answered."""
        if self.report:
            self.report(call)

    def add(self, call: Call) -> None:
        self.calls.append(call)
        self.done(call)

    def search(self, queries: Sequence[str]) -> list[list[EvidenceItem]]:
        """Independent searches run side by side; a failed one yields nothing."""

        def one(query: str) -> tuple[list[EvidenceItem] | None, Call]:
            body = {"query": query[:500], "k": SEARCH_K}
            key = None
            if self.cache_scope is not None:
                key = self.cache_scope | {"kind": "retrieval", "subject": json.dumps(body)}
            if key is not None and (cached := self._cached(key)) is not None:
                self.metrics.add("retrieval_cache_hits")
                call = Call(
                    agent=self.agent,
                    kind="tool_call",
                    tool="search_kb",
                    input=clip(body),
                    output=clip([item.model_dump() for item in cached]),
                    cache_hit=True,
                )
                self.done(call)
                return cached, call
            results, call = self._fetch(
                "search_kb",
                f"{self.endpoints.kb}/search",
                body,
                lambda data: SearchResults.model_validate(data).results,
            )
            # Nothing found is not stored: the cards may arrive with the next ingestion
            if key is not None and results:
                self._remember(key, results)
            return results, call

        return [result or [] for result in self._parallel(one, queries)]

    def _cached(self, key: dict[str, Any]) -> list[EvidenceItem] | None:
        """The stored results, or None. The cache only saves work, so it never fails a search."""
        try:
            response = self.client.post(
                f"{self.endpoints.profile}/cache/lookup", json=key, timeout=CACHE_TIMEOUT_SECONDS
            )
            response.raise_for_status()
            reply = response.json()
            return SearchResults.model_validate(reply["value"]).results if reply["hit"] else None
        except (httpx2.HTTPError, ValueError, TypeError, KeyError) as error:
            log.warning("%s: cache lookup failed: %s", self.agent, type(error).__name__)
            return None

    def _remember(self, key: dict[str, Any], results: list[EvidenceItem]) -> None:
        entry = key | {
            "value": {"results": [item.model_dump() for item in results]},
            "ttl_seconds": RETRIEVAL_TTL_SECONDS,
        }
        try:
            self.client.post(
                f"{self.endpoints.profile}/cache/store", json=entry, timeout=CACHE_TIMEOUT_SECONDS
            ).raise_for_status()
        except httpx2.HTTPError as error:
            log.warning("%s: cache store failed: %s", self.agent, type(error).__name__)

    def cards(self, card_ids: Sequence[str]) -> dict[str, Card]:
        def one(card_id: str) -> tuple[Card | None, Call]:
            url = f"{self.endpoints.kb}/cards/{card_id}"
            return self._fetch("get_card", url, None, Card.model_validate)

        found = self._parallel(one, card_ids)
        return {card.id: card for card in found if card is not None}

    def niches(self) -> list[Niche]:
        result, call = self._fetch(
            "list_niches",
            f"{self.endpoints.analyst}/niches",
            None,
            lambda data: [Niche.model_validate(item) for item in data],
        )
        self.calls.append(call)
        return result or []

    def gaps(self) -> list[Gap]:
        result, call = self._fetch(
            "list_gaps",
            f"{self.endpoints.analyst}/gaps",
            None,
            lambda data: [Gap.model_validate(item) for item in data],
        )
        self.calls.append(call)
        return result or []

    def note(self, tool: str, subject: str, output: str) -> None:
        self.add(Call(agent=self.agent, kind="tool_call", tool=tool, input=subject, output=output))

    def _parallel[T](
        self, task: Callable[[str], tuple[T | None, Call]], items: Sequence[str]
    ) -> list[T | None]:
        if not items:
            return []
        with ThreadPoolExecutor(max_workers=4) as pool:
            outcomes = list(pool.map(task, items))
        # Appended here so that the trace order does not depend on which call finished first
        self.calls.extend(call for _, call in outcomes)
        return [result for result, _ in outcomes]

    def _fetch[T](
        self,
        tool: str,
        url: str,
        body: dict[str, Any] | None,
        parse: Callable[[Any], T],
    ) -> tuple[T | None, Call]:
        sent = clip(body if body is not None else url)
        call = Call(agent=self.agent, kind="tool_call", tool=tool, input=sent)
        started = time.perf_counter()
        result: T | None = None
        try:
            timeout = self.endpoints.search_timeout
            if body is None:
                response = self.client.get(url, timeout=timeout)
            else:
                response = self.client.post(url, json=body, timeout=timeout)
            response.raise_for_status()
            data = response.json()
            result = parse(data)
            call.output = clip(data)
        except (httpx2.HTTPError, ValueError, TypeError, ValidationError) as error:
            self.metrics.add("tool_errors")
            call.error = f"{type(error).__name__}: {error}"[:300]
            log.warning("%s: %s failed: %s", self.agent, tool, type(error).__name__)
        call.latency_ms = elapsed_ms(started)
        call.tokens_in = tokens_estimate(sent)
        call.tokens_out = tokens_estimate(call.output)
        self.done(call)
        return result, call
