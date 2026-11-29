"""M7 Niche and Trend Analyst."""

from typing import Any

import httpx2
from fastapi import FastAPI, HTTPException

from src.models import Summary
from src.runner import knowledge_base, run

SERVICE = "analyst"


def create_app(client: httpx2.Client | None = None) -> FastAPI:
    app = FastAPI(title=f"scd-{SERVICE}")
    kb = client or knowledge_base()

    def read(path: str) -> Any:
        try:
            response = kb.get(path)
            response.raise_for_status()
        except httpx2.HTTPError as error:
            raise HTTPException(502, "knowledge base unavailable") from error
        return response.json()

    @app.get("/health")
    def health() -> dict[str, str]:
        """Liveness: the process is running."""
        return {"status": "ok", "service": SERVICE}

    @app.get("/ready")
    def ready() -> dict[str, str]:
        """Readiness: the knowledge base answers (502 otherwise)."""
        read("/ready")
        return {"status": "ready", "service": SERVICE}

    @app.post("/analyze")
    def analyze() -> Summary:
        try:
            return run(kb)
        except httpx2.HTTPError as error:
            raise HTTPException(502, "knowledge base unavailable") from error

    @app.get("/niches")
    def niches() -> Any:
        return read("/niches")

    @app.get("/gaps")
    def gaps() -> Any:
        return read("/gaps")

    return app


app = create_app()
