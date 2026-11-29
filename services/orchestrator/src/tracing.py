"""Trace records for every step of a run (contracts/trace_record.schema.json).

Records go to stdout as JSON lines and to M13 in batches. A failing M13 never breaks a run.
"""

import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel

log = logging.getLogger("orchestrator")
trace_log = logging.getLogger("orchestrator.trace")

BATCH = 100
# Records kept for a later attempt while M13 is unreachable
MAX_PENDING = 2000

Kind = Literal["tool_call", "llm_call", "decision"]
Send = Callable[[list[dict[str, object]]], Awaitable[None]]


def now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


class TraceRecord(BaseModel):
    run_id: str
    step_id: int
    parent_step: int | None
    agent: str
    kind: Kind
    tool: str | None
    input: str
    output: str
    tokens_in: int
    tokens_out: int
    cost_usd: float
    latency_ms: int
    retries: int
    model: str | None
    cache_hit: bool
    error: str | None
    ts: str


class Tracer:
    def __init__(self, run_id: str, send: Send) -> None:
        self.run_id = run_id
        # The state the run is in; new records hang under it
        self.parent: int | None = None
        self._send = send
        self._next = 0
        self._pending: list[TraceRecord] = []

    def add(
        self,
        agent: str,
        kind: Kind,
        tool: str | None,
        *,
        input: str = "",
        output: str = "",
        parent: int | None = None,
        tokens_in: int = 0,
        tokens_out: int = 0,
        cost_usd: float = 0.0,
        latency_ms: int = 0,
        retries: int = 0,
        model: str | None = None,
        cache_hit: bool = False,
        error: str | None = None,
    ) -> int:
        self._next += 1
        record = TraceRecord(
            run_id=self.run_id,
            step_id=self._next,
            parent_step=self.parent if parent is None else parent,
            agent=agent,
            kind=kind,
            tool=tool,
            input=input,
            output=output,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost_usd=cost_usd,
            latency_ms=latency_ms,
            retries=retries,
            model=model,
            cache_hit=cache_hit,
            error=error,
            ts=now(),
        )
        trace_log.info("%s", record.model_dump_json())
        self._pending.append(record)
        del self._pending[:-MAX_PENDING]
        return self._next

    def enter(self, agent: str, state: str) -> None:
        """Record a state transition and make it the parent of what follows."""
        self.parent = None
        self.parent = self.add(agent, "decision", state)

    async def flush(self) -> None:
        while self._pending:
            batch = self._pending[:BATCH]
            try:
                await self._send([record.model_dump() for record in batch])
            except Exception as error:
                log.warning("trace delivery failed: %s", error)
                return
            del self._pending[: len(batch)]
