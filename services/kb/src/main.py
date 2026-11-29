"""M6 Knowledge Base: searchable memory of idea cards and the source of every evidence id."""

import logging

import psycopg
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from src.database import Database
from src.intelligence import load_models
from src.models import (
    Card,
    CardBatch,
    IngestionRun,
    Reindexed,
    SearchRequest,
    SearchResponse,
    Stats,
    UpsertResult,
)
from src.niches import Analysis, ExportedCard, Gap, NicheRepository, NicheSummary
from src.repository import Repository

SERVICE = "kb"
log = logging.getLogger(SERVICE)


def create_app(repository: Repository | None = None) -> FastAPI:
    app = FastAPI(title=f"scd-{SERVICE}")
    # Models load once at start; /ready only succeeds after that
    store = repository or Repository(Database(), load_models())

    @app.exception_handler(psycopg.OperationalError)
    def database_down(_: Request, error: psycopg.OperationalError) -> JSONResponse:
        log.error("database unavailable: %s", error)
        return JSONResponse({"detail": "database unavailable"}, status_code=503)

    @app.get("/health")
    def health() -> dict[str, str]:
        """Liveness: the process is running."""
        return {"status": "ok", "service": SERVICE}

    @app.get("/ready")
    def ready() -> dict[str, str]:
        """Readiness: the database answers and is migrated (503 otherwise)."""
        store.ping()
        return {"status": "ready", "service": SERVICE}

    @app.post("/cards")
    def upsert(batch: CardBatch) -> UpsertResult:
        return store.upsert(batch.cards)

    @app.get("/cards/{card_id}")
    def card(card_id: str) -> Card:
        found = store.get(card_id)
        if found is None:
            raise HTTPException(404, "unknown card")
        return found

    @app.post("/search")
    def search(request: SearchRequest) -> SearchResponse:
        return SearchResponse(results=store.search(request))

    @app.post("/reindex")
    def reindex() -> Reindexed:
        """Embed chunks that were stored without a vector."""
        return Reindexed(embedded=store.embed_missing())

    @app.post("/ingestion-runs", status_code=204)
    def ingestion_run(run: IngestionRun) -> None:
        store.record_run(run)

    niche_store = NicheRepository(store.database)

    @app.get("/export")
    def export(
        after: str = "", limit: int = Query(default=500, ge=1, le=1000)
    ) -> list[ExportedCard]:
        """Cards with one vector each, in id order, for the analyst."""
        return niche_store.export(after, limit)

    @app.put("/niches", status_code=204)
    def replace_niches(analysis: Analysis) -> None:
        niche_store.replace(analysis)

    @app.get("/niches")
    def niches() -> list[NicheSummary]:
        return niche_store.niches()

    @app.get("/gaps")
    def gaps(niche_id: str | None = None) -> list[Gap]:
        return niche_store.gaps(niche_id)

    @app.get("/stats")
    def stats() -> Stats:
        return store.stats()

    return app


app = create_app()
