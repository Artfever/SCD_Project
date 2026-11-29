"""M1 API Gateway: the only public entrance. Login, limits, validation and live progress."""

import asyncio
import os
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

import httpx2
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse

from src.limits import RateLimiter, limiter_from_url
from src.middleware import BodyLimit, Metrics, RequestMetrics
from src.routes import api_routes, auth_routes
from src.security import Security
from src.settings import Settings, load_settings
from src.upstream import Upstream

SERVICE = "gateway"
# What the gateway cannot work without, and the probe that shows it
DEPENDENCIES = {"profile": "/ready", "orchestrator": "/health"}


def create_app(
    settings: Settings | None = None,
    transport: httpx2.AsyncBaseTransport | None = None,
    limiter: RateLimiter | None = None,
    clock: Callable[[], float] = time.time,
) -> FastAPI:
    settings = settings or load_settings(os.environ)
    rate_limiter = limiter or limiter_from_url(settings.redis_url)
    client = httpx2.AsyncClient(
        transport=transport, timeout=settings.timeout, follow_redirects=False
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await client.aclose()
        await rate_limiter.close()

    app = FastAPI(title=f"scd-{SERVICE}", lifespan=lifespan)
    metrics = Metrics()
    upstream = Upstream(client, settings.urls, metrics)
    security = Security(settings, rate_limiter, metrics, clock)

    # The last one added runs first
    app.add_middleware(BodyLimit, max_bytes=settings.max_body_bytes)
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_methods=["GET", "POST", "PUT"],
            allow_headers=["Authorization", "Content-Type"],
            expose_headers=["Retry-After"],
        )
    app.add_middleware(RequestMetrics, metrics=metrics)

    @app.exception_handler(RequestValidationError)
    def invalid(_: Request, error: RequestValidationError) -> JSONResponse:
        # The default answer echoes the input, which can be a password
        problems = [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors()]
        return JSONResponse({"detail": "; ".join(problems)}, status_code=422)

    @app.get("/health")
    def health() -> dict[str, str]:
        """Liveness: the process is running."""
        return {"status": "ok", "service": SERVICE}

    @app.get("/ready")
    async def ready() -> dict[str, str]:
        """Readiness: accounts and runs can be served (503 otherwise)."""

        async def up(name: str, path: str) -> bool:
            try:
                response = await client.get(f"{settings.urls[name]}{path}", timeout=2)
            except httpx2.HTTPError:
                return False
            return response.is_success

        results = await asyncio.gather(*(up(*item) for item in DEPENDENCIES.items()))
        down = [name for name, ok in zip(DEPENDENCIES, results, strict=True) if not ok]
        if down:
            raise HTTPException(503, f"unavailable: {', '.join(down)}")
        return {"status": "ready", "service": SERVICE}

    @app.get("/metrics", response_class=PlainTextResponse)
    def metrics_text() -> str:
        return metrics.text()

    app.include_router(auth_routes(security, upstream))
    app.include_router(api_routes(security, upstream, settings.long_timeout))
    return app


app = create_app()
