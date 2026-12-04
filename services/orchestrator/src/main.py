"""M3 Orchestrator: runs the Validate and Discover workflows and reports their progress."""

import asyncio
import logging
import os
from collections import Counter
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

import httpx2
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse

from src import ideas
from src.api import (
    AnswerRequest,
    ApproveRequest,
    ChallengeRequest,
    ChallengeResult,
    Identifier,
    ProgressRequest,
    RunView,
    Started,
    StartRequest,
    WhatIfPreview,
    WhatIfRequest,
)
from src.config import Settings, load_settings
from src.errors import OrchestratorError
from src.manager import RunManager
from src.services import ServiceClient, ServiceError, Sleep

SERVICE = "orchestrator"
METRICS = (
    "runs",
    "runs_failed",
    "cache_hits",
    "memo_hits",
    "retries",
    "agent_failures",
    "approvals_requested",
    "budget_stops",
    "blocked_injections",
    "ideas_dropped",
)

log = logging.getLogger(SERVICE)


def configure_logging() -> None:
    """Trace records are JSON lines on stdout; other messages keep a readable prefix."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    traces = logging.getLogger("orchestrator.trace")
    if not traces.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        traces.addHandler(handler)
        traces.propagate = False
    # One line per downstream request would drown the traces
    logging.getLogger("httpx2").setLevel(logging.WARNING)


def create_app(
    settings: Settings | None = None,
    transport: httpx2.AsyncBaseTransport | None = None,
    sleep: Sleep = asyncio.sleep,
) -> FastAPI:
    settings = settings or load_settings(os.environ)
    client = httpx2.AsyncClient(transport=transport)
    metrics: Counter[str] = Counter()
    services = ServiceClient(settings.urls, client, sleep=sleep, metrics=metrics)
    manager = RunManager(settings, services, metrics)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        configure_logging()
        yield
        await manager.shutdown()
        await client.aclose()

    app = FastAPI(title=f"scd-{SERVICE}", lifespan=lifespan)
    app.state.manager = manager

    @app.exception_handler(OrchestratorError)
    async def refused(_: Request, error: OrchestratorError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=error.status)

    @app.exception_handler(ServiceError)
    async def downstream(_: Request, error: ServiceError) -> JSONResponse:
        log.error("%s", error)
        detail = f"the {error.service} service is unavailable"
        return JSONResponse({"detail": detail}, status_code=502)

    @app.get("/health")
    def health() -> dict[str, str]:
        """Liveness: the process is running."""
        return {"status": "ok", "service": SERVICE}

    @app.get("/ready")
    async def ready() -> dict[str, str]:
        """Readiness: budgets are loaded and a verdict can be computed (503 otherwise)."""
        manager.budgets  # noqa: B018  # raises when the config is missing
        for service in ("verdict", "validators"):
            try:
                await services.request(service, "GET", "/ready", timeout=3)
            except ServiceError:
                raise HTTPException(503, f"{service} is not ready") from None
        return {"status": "ready", "service": SERVICE}

    @app.post("/runs", status_code=202)
    async def start(request: StartRequest) -> Started:
        run = await manager.start(request)
        return Started(run_id=run.view.run_id)

    @app.get("/runs/{run_id}")
    async def view(run_id: Identifier, user_id: Identifier) -> RunView:
        return (await manager.get(run_id, user_id)).view

    @app.get("/runs/{run_id}/events")
    async def events(
        run_id: Identifier, user_id: Identifier, after: Annotated[int, Query(ge=0)] = 0
    ) -> StreamingResponse:
        run = await manager.get(run_id, user_id)

        async def stream() -> AsyncIterator[str]:
            async for event in run.stream(after, settings.heartbeat):
                if event is None:
                    yield ": keep-alive\n\n"
                else:
                    yield f"id: {event.seq}\ndata: {event.model_dump_json()}\n\n"

        headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
        return StreamingResponse(stream(), media_type="text/event-stream", headers=headers)

    @app.post("/runs/{run_id}/progress", status_code=204)
    async def progress(run_id: Identifier, request: ProgressRequest) -> None:
        """From the scorer agents, inside the cluster only: the gateway does not forward it."""
        manager.progress(run_id, request.agent, request.tool, request.tokens)

    @app.post("/runs/{run_id}/answer")
    async def answer(run_id: Identifier, request: AnswerRequest) -> RunView:
        return (await manager.answer(run_id, request.user_id, request.answers)).view

    @app.post("/runs/{run_id}/approve")
    async def approve(run_id: Identifier, request: ApproveRequest) -> RunView:
        return (await manager.approve(run_id, request.user_id, request.approved)).view

    @app.post("/ideas/{idea_id}/challenge")
    async def challenge(idea_id: Identifier, request: ChallengeRequest) -> ChallengeResult:
        return await ideas.challenge(manager, idea_id, request)

    @app.post("/ideas/{idea_id}/whatif", response_model=None)
    async def whatif(
        idea_id: Identifier, request: WhatIfRequest, response: Response
    ) -> WhatIfPreview | Started:
        if not request.apply:
            return await ideas.preview(manager, idea_id, request)
        run = await ideas.apply(manager, idea_id, request)
        response.status_code = 202
        return Started(run_id=run.view.run_id)

    @app.get("/metrics", response_class=PlainTextResponse)
    def show_metrics() -> str:
        lines = [f"orchestrator_{name}_total {metrics[name]}\n" for name in METRICS]
        lines.append(f"orchestrator_runs_active {len(manager.active())}\n")
        return "".join(lines)

    return app


app = create_app()
