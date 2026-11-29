"""M13 AgenticOps: traces, verdict versions, registry, dashboard and drift reports."""

import logging
import os
from collections import Counter
from typing import Any

import httpx2
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import ValidationError

from src.config import Settings, load_settings
from src.dashboard import dashboard, summarise
from src.drift import DriftReport, build_report
from src.models import Dashboard, Registry, RunSummary, Trace, TraceBatch, VerdictRecord
from src.registry import registry
from src.store import RunTooLargeError, TraceStore

SERVICE = "agentops"
METRICS = ("trace_records", "verdicts", "drift_reports", "rejected_batches")
log = logging.getLogger(SERVICE)


def create_app(settings: Settings | None = None, client: httpx2.Client | None = None) -> FastAPI:
    settings = settings or load_settings(os.environ)
    store = TraceStore(settings.trace_dir, settings.max_run_bytes)
    http = client or httpx2.Client(timeout=30)
    counters: Counter[str] = Counter()
    app = FastAPI(title=f"scd-{SERVICE}")

    @app.get("/health")
    def health() -> dict[str, str]:
        """Liveness: the process is running."""
        return {"status": "ok", "service": SERVICE}

    @app.get("/ready")
    def ready() -> dict[str, str]:
        """Readiness: the trace volume takes writes."""
        try:
            store.check_writable()
        except OSError as error:
            raise HTTPException(503, "trace directory is not writable") from error
        return {"status": "ready", "service": SERVICE}

    @app.post("/trace", status_code=204)
    def trace(batch: TraceBatch) -> None:
        try:
            store.append(batch.records)
        except RunTooLargeError as error:
            counters["rejected_batches"] += 1
            raise HTTPException(413, str(error)) from error
        counters["trace_records"] += len(batch.records)

    @app.get("/runs")
    def runs(limit: int = Query(default=100, ge=1, le=1000)) -> list[RunSummary]:
        summaries = [summarise(run_id, records) for run_id, records in store.runs()]
        return sorted(summaries, key=lambda run: run.started_at, reverse=True)[:limit]

    @app.get("/runs/{run_id}/trace")
    def run_trace(run_id: str) -> Trace:
        records = store.records(run_id)
        if not records:
            raise HTTPException(404, "unknown run")
        return Trace(run_id=run_id, records=records)

    @app.post("/verdicts", status_code=204)
    def verdicts(verdict: VerdictRecord) -> None:
        store.add_verdict(verdict)
        counters["verdicts"] += 1

    @app.get("/registry")
    def versions() -> Registry:
        return registry(settings.prompts_dir, settings.rubrics_dir, settings.config_dir)

    @app.get("/dashboard")
    def overview() -> Dashboard:
        return dashboard(store.runs(), store.verdicts())

    def read(url: str) -> Any:
        response = http.get(url)
        response.raise_for_status()
        return response.json()

    @app.post("/drift")
    def new_drift() -> DriftReport:
        try:
            stats = read(f"{settings.kb_url}/stats")
        except (httpx2.HTTPError, ValueError) as error:
            raise HTTPException(502, "knowledge base unavailable") from error
        try:
            niches = read(f"{settings.analyst_url}/niches")
        except (httpx2.HTTPError, ValueError) as error:
            log.warning("analyst unavailable: %s", error)
            niches = None
        try:
            report = build_report(stats, niches, store.verdicts(), _previous(store))
        except (KeyError, TypeError, ValueError) as error:
            raise HTTPException(502, "unexpected answer from the data services") from error
        store.add_drift(report.model_dump(mode="json"))
        counters["drift_reports"] += 1
        return report

    @app.get("/drift")
    def latest_drift() -> DriftReport:
        report = _previous(store)
        if report is None:
            raise HTTPException(404, "no drift report yet")
        return report

    @app.get("/metrics", response_class=PlainTextResponse)
    def metrics() -> str:
        return "".join(f"agentops_{name}_total {counters[name]}\n" for name in METRICS)

    return app


def _previous(store: TraceStore) -> DriftReport | None:
    stored = store.latest_drift()
    if stored is None:
        return None
    try:
        return DriftReport.model_validate(stored)
    except ValidationError:
        log.warning("the last drift report has an old shape and is ignored")
        return None


app = create_app()
