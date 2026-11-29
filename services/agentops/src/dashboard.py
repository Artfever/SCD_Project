"""Numbers computed from the stored traces and verdicts (Guide section 7)."""

import math
from collections import Counter
from collections.abc import Iterable
from datetime import datetime, timedelta

from src.models import (
    AgentLatency,
    Approvals,
    Dashboard,
    RunSummary,
    TraceRecord,
    VerdictRecord,
)

VERDICTS = ("GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE")


def summarise(run_id: str, records: list[TraceRecord]) -> RunSummary:
    return RunSummary(
        run_id=run_id,
        steps=len(records),
        cost_usd=round(sum(r.cost_usd for r in records), 6),
        latency_ms=_duration_ms(records),
        errors=sum(r.error is not None for r in records),
        started_at=min(r.ts for r in records),
    )


def dashboard(
    runs: Iterable[tuple[str, list[TraceRecord]]], verdicts: list[VerdictRecord]
) -> Dashboard:
    run_ids = {verdict.run_id for verdict in verdicts}
    records: list[TraceRecord] = []
    for run_id, rows in runs:
        run_ids.add(run_id)
        records.extend(rows)
    decisions: dict[str, list[TraceRecord]] = {}
    for record in records:
        if record.kind == "decision" and record.tool:
            decisions.setdefault(record.tool, []).append(record)
    lookups = decisions.get("cache", [])
    approvals = Counter(r.output.strip().lower() for r in decisions.get("approval", []))
    counts: Counter[str] = Counter(verdict.verdict for verdict in verdicts)
    cost = sum(r.cost_usd for r in records)
    return Dashboard(
        runs=len(run_ids),
        verdicts={name: counts[name] for name in VERDICTS},
        cost_per_verdict_usd=round(cost / len(verdicts), 6) if verdicts else 0.0,
        latency_ms_by_agent=_latency_by_agent(records),
        cache_hit_rate=(
            round(sum(r.cache_hit for r in lookups) / len(lookups), 4) if lookups else 0.0
        ),
        fallbacks=len(decisions.get("fallback", [])),
        approvals=Approvals(approved=approvals["approved"], declined=approvals["declined"]),
        blocked_injections=sum(_count(r.output) for r in decisions.get("blocked_injection", [])),
        errors=sum(r.error is not None for r in records),
    )


def _latency_by_agent(records: list[TraceRecord]) -> dict[str, AgentLatency]:
    latencies: dict[str, list[int]] = {}
    for record in records:
        # Decisions are instant bookkeeping and would drag every average down
        if record.kind != "decision":
            latencies.setdefault(record.agent, []).append(record.latency_ms)
    return {
        agent: AgentLatency(
            calls=len(values),
            mean=round(sum(values) / len(values)),
            p95=sorted(values)[math.ceil(0.95 * len(values)) - 1],
        )
        for agent, values in sorted(latencies.items())
    }


def _count(output: str) -> int:
    return int(output) if output.strip().isdigit() else 1


def _duration_ms(records: list[TraceRecord]) -> int:
    """Wall clock time of a run. Steps overlap, so adding latencies would overstate it."""
    try:
        ends = [datetime.fromisoformat(r.ts) for r in records]
        starts = [
            end - timedelta(milliseconds=r.latency_ms) for end, r in zip(ends, records, strict=True)
        ]
        return round((max(ends) - min(starts)).total_seconds() * 1000)
    except (ValueError, TypeError):
        return sum(r.latency_ms for r in records)
