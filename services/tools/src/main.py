"""M5 Tool Layer: the single controlled exit to the internet."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx2
from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from src.config import Settings, load_settings
from src.fetcher import Fetcher, FetchResult, TooLargeError, UpstreamError
from src.limits import RateLimiter
from src.model_route import ChatRequest, ModelRoute, RouteError
from src.policy import PolicyError

SERVICE = "tools"
METRICS = (
    "requests",
    "cache_hits",
    "robots_blocked",
    "upstream_errors",
    "blocked_injections",
    "model_calls",
    "model_errors",
)


class FetchRequest(BaseModel):
    url: str = Field(max_length=2000)


def create_app(
    settings: Settings | None = None, transport: httpx2.AsyncBaseTransport | None = None
) -> FastAPI:
    settings = settings or load_settings(os.environ)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with httpx2.AsyncClient(
            transport=transport, timeout=settings.timeout, follow_redirects=False
        ) as client:
            app.state.fetcher = Fetcher(settings, client)
            # A model call takes longer than a page
            async with httpx2.AsyncClient(transport=transport, timeout=120) as slow:
                host = httpx2.URL(settings.model_url or "").host
                limiter = RateLimiter({host: settings.model_interval})
                app.state.route = ModelRoute(
                    slow,
                    settings.model_url,
                    settings.model_name,
                    settings.model_key,
                    limiter,
                )
                yield

    app = FastAPI(title=f"scd-{SERVICE}", lifespan=lifespan)

    @app.get("/health")
    def health() -> dict[str, str]:
        """Liveness: the process is running."""
        return {"status": "ok", "service": SERVICE}

    @app.get("/ready")
    def ready() -> dict[str, str]:
        """Readiness: the service has no dependency it must wait for."""
        return {"status": "ready", "service": SERVICE}

    @app.post("/fetch")
    async def fetch(request: FetchRequest) -> FetchResult:
        fetcher: Fetcher = app.state.fetcher
        try:
            return await fetcher.fetch(request.url)
        except PolicyError as error:
            raise HTTPException(403, str(error)) from error
        except TooLargeError as error:
            raise HTTPException(413, str(error)) from error
        except UpstreamError as error:
            raise HTTPException(502, str(error)) from error

    @app.post("/v1/chat/completions")
    async def chat(request: ChatRequest) -> dict[str, Any]:
        """The hosted model, for services that have no way out of the cluster."""
        route: ModelRoute = app.state.route
        fetcher: Fetcher = app.state.fetcher
        fetcher.metrics["model_calls"] += 1
        try:
            return await route.chat(request)
        except RouteError as error:
            fetcher.metrics["model_errors"] += 1
            raise HTTPException(error.status, str(error)) from error

    @app.get("/metrics", response_class=PlainTextResponse)
    def metrics() -> str:
        fetcher: Fetcher = app.state.fetcher
        return "".join(f"tools_{name}_total {fetcher.metrics[name]}\n" for name in METRICS)

    return app


app = create_app()
