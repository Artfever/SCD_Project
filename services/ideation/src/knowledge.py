"""The knowledge base (M6): the only source of evidence ids."""

import json
import logging
import time

import httpx2
from pydantic import BaseModel, ValidationError

from src.models import Call, Evidence

log = logging.getLogger("ideation")
MAX_QUERY = 500


class SearchResults(BaseModel):
    results: list[Evidence]


class KnowledgeBase:
    def __init__(self, url: str, client: httpx2.Client) -> None:
        self.url = url.rstrip("/")
        self.client = client

    def ready(self) -> bool:
        try:
            self.client.get(f"{self.url}/ready", timeout=3).raise_for_status()
        except httpx2.HTTPError:
            return False
        return True

    def search(self, agent: str, query: str, k: int) -> tuple[list[Evidence], Call]:
        """A failing search gives no evidence and an error on the call, never an exception."""
        query = query[:MAX_QUERY]
        started = time.monotonic()
        found: list[Evidence] = []
        error = None
        try:
            response = self.client.post(f"{self.url}/search", json={"query": query, "k": k})
            response.raise_for_status()
            found = SearchResults.model_validate(response.json()).results
        except (httpx2.HTTPError, ValidationError, ValueError) as problem:
            error = type(problem).__name__
            log.warning("search failed: %s", error)
        call = Call(
            agent=agent,
            kind="tool_call",
            tool="search_kb",
            input=query,
            output=json.dumps([item.evidence_id for item in found]),
            latency_ms=int((time.monotonic() - started) * 1000),
            error=error,
        )
        return found, call
