"""Drift report after ingestion: data freshness, niche coverage and verdict distribution.

`python -m src.drift` asks the running service for a new report (Kubernetes CronJob).
"""

import json
import logging
import os
import sys
from collections import Counter
from datetime import UTC, date, datetime
from typing import Any

import httpx2
from pydantic import BaseModel

from src.models import VerdictRecord

log = logging.getLogger("drift")

MAX_STALE_SHARE = 0.3
MAX_SOURCE_AGE_DAYS = 30
MAX_SHARE_SHIFT = 0.15
MAX_COVERAGE_DROP = 0.1
# Shares of a handful of verdicts jump around; do not warn on noise
MIN_VERDICTS_TO_COMPARE = 5


class SourceHealth(BaseModel):
    source: str
    cards: int
    share: float
    newest_published: date | None = None
    days_since_newest: int | None = None
    last_fetched: datetime | None = None


class DataHealth(BaseModel):
    cards: int
    stale_cards: int
    stale_share: float
    chunks_without_embedding: int
    sources: list[SourceHealth]


class NicheCoverage(BaseModel):
    count: int
    cards_in_niches: int
    coverage: float
    by_status: dict[str, int]


class VerdictShares(BaseModel):
    total: int
    shares: dict[str, float]


class Shifts(BaseModel):
    """Change since the previous report, as differences of shares."""

    cards: int
    coverage: float | None
    source_shares: dict[str, float]
    verdict_shares: dict[str, float]


class DriftReport(BaseModel):
    created_at: datetime
    previous_at: datetime | None
    kb: DataHealth
    niches: NicheCoverage | None
    verdicts: VerdictShares
    shifts: Shifts | None
    warnings: list[str]


def build_report(
    stats: dict[str, Any],
    niches: list[dict[str, Any]] | None,
    verdicts: list[VerdictRecord],
    previous: DriftReport | None,
    now: datetime | None = None,
) -> DriftReport:
    moment = now or datetime.now(UTC)
    report = DriftReport(
        created_at=moment,
        previous_at=previous.created_at if previous else None,
        kb=_data_health(stats, moment.date()),
        niches=None if niches is None else _coverage(niches, int(stats["cards"])),
        verdicts=_verdict_shares(verdicts),
        shifts=None,
        warnings=[],
    )
    if previous:
        report.shifts = _shifts(previous, report)
    report.warnings = _warnings(report, previous)
    return report


def _data_health(stats: dict[str, Any], today: date) -> DataHealth:
    cards = int(stats["cards"])
    sources = []
    for row in stats["sources"]:
        source = SourceHealth(share=_share(row["cards"], cards), **row)
        if source.newest_published:
            source.days_since_newest = (today - source.newest_published).days
        sources.append(source)
    return DataHealth(
        cards=cards,
        stale_cards=int(stats["stale_cards"]),
        stale_share=_share(stats["stale_cards"], cards),
        chunks_without_embedding=int(stats["chunks_without_embedding"]),
        sources=sources,
    )


def _coverage(niches: list[dict[str, Any]], cards: int) -> NicheCoverage:
    covered = sum(int(niche["size"]) for niche in niches)
    return NicheCoverage(
        count=len(niches),
        cards_in_niches=covered,
        coverage=min(_share(covered, cards), 1.0),
        by_status=dict(Counter(str(niche["status"]) for niche in niches)),
    )


def _verdict_shares(verdicts: list[VerdictRecord]) -> VerdictShares:
    counts = Counter(verdict.verdict for verdict in verdicts)
    return VerdictShares(
        total=len(verdicts),
        shares={name: _share(count, len(verdicts)) for name, count in sorted(counts.items())},
    )


def _shifts(previous: DriftReport, current: DriftReport) -> Shifts:
    before = {source.source: source.share for source in previous.kb.sources}
    after = {source.source: source.share for source in current.kb.sources}
    coverage = None
    if previous.niches and current.niches:
        coverage = round(current.niches.coverage - previous.niches.coverage, 4)
    return Shifts(
        cards=current.kb.cards - previous.kb.cards,
        coverage=coverage,
        source_shares=_differences(before, after),
        verdict_shares=_differences(previous.verdicts.shares, current.verdicts.shares),
    )


def _differences(before: dict[str, float], after: dict[str, float]) -> dict[str, float]:
    return {
        key: round(after.get(key, 0.0) - before.get(key, 0.0), 4)
        for key in sorted(before.keys() | after.keys())
    }


def _warnings(report: DriftReport, previous: DriftReport | None) -> list[str]:
    warnings = []
    kb = report.kb
    if not kb.cards:
        warnings.append("the knowledge base is empty")
    if kb.stale_share > MAX_STALE_SHARE:
        warnings.append(f"{kb.stale_share:.0%} of the cards are stale")
    if kb.chunks_without_embedding:
        warnings.append(f"{kb.chunks_without_embedding} chunks have no embedding")
    for source in kb.sources:
        if source.days_since_newest is not None and source.days_since_newest > MAX_SOURCE_AGE_DAYS:
            warnings.append(f"{source.source}: nothing newer than {source.days_since_newest} days")
    if report.niches is None:
        warnings.append("the analyst did not answer: niche coverage unknown")
    elif not report.niches.count:
        warnings.append("no niches have been computed")
    if previous is None or report.shifts is None:
        return warnings
    gone = {s.source for s in previous.kb.sources} - {s.source for s in kb.sources}
    warnings.extend(f"{source} disappeared from the knowledge base" for source in sorted(gone))
    if report.shifts.coverage is not None and report.shifts.coverage < -MAX_COVERAGE_DROP:
        warnings.append(f"niche coverage fell by {-report.shifts.coverage:.0%}")
    if min(previous.verdicts.total, report.verdicts.total) >= MIN_VERDICTS_TO_COMPARE:
        for name, change in report.shifts.verdict_shares.items():
            if abs(change) > MAX_SHARE_SHIFT:
                warnings.append(f"share of {name} verdicts moved by {change:+.0%}")
    return warnings


def _share(part: float, whole: float) -> float:
    return round(part / whole, 4) if whole else 0.0


def main(client: httpx2.Client | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    # The service owns the trace volume, so the job asks it instead of mounting the volume too
    base = os.environ.get("AGENTOPS_URL", "http://agentops:8000")
    http = client or httpx2.Client(base_url=base, timeout=60)
    try:
        response = http.post("/drift")
        response.raise_for_status()
    except httpx2.HTTPError as error:
        log.error("drift report failed: %s", error)
        return 1
    print(json.dumps(response.json(), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
