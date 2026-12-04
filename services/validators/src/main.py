"""M9 Validation agents: four scorers that cite evidence or abstain."""

import os
from collections.abc import Callable, Mapping
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

import httpx2
from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse

from src.agents import AGENTS, Context
from src.effort import questions
from src.judge import Judge
from src.models import (
    Agent,
    AssessRequest,
    AssessResponse,
    Call,
    IntakeRequest,
    IntakeResponse,
    Versions,
)
from src.rubrics import RubricError, RubricSet, load_rubrics
from src.tools import Endpoints, Metrics, Toolbox

SERVICE = "validators"
MODEL_WEIGHT = 0.7
PROGRESS_TIMEOUT_SECONDS = 1.0


def endpoints_from_env(env: Mapping[str, str]) -> Endpoints:
    return Endpoints(
        kb=env.get("KB_URL", "http://kb:8000").rstrip("/"),
        analyst=env.get("ANALYST_URL", "http://analyst:8000").rstrip("/"),
        scorer=env.get("SCORER_URL", "http://scorer:8000").rstrip("/"),
        profile=env.get("PROFILE_URL", "http://profile:8000").rstrip("/"),
        orchestrator=env.get("ORCHESTRATOR_URL", "http://orchestrator:8000").rstrip("/"),
        scorer_timeout=float(env.get("SCORER_TIMEOUT_SECONDS", "150")),
    )


def model_weight_from_env(env: Mapping[str, str]) -> float:
    weight = float(env.get("MODEL_WEIGHT", str(MODEL_WEIGHT)))
    if not 0 <= weight <= 1:
        raise ValueError("MODEL_WEIGHT must be between 0 and 1")
    return weight


def progress_reporter(
    client: httpx2.Client, orchestrator: str, run_id: str
) -> Callable[[Call], None]:
    url = f"{orchestrator}/runs/{quote(run_id, safe='')}/progress"

    def report(call: Call) -> None:
        body = {"agent": call.agent, "tool": call.tool, "tokens": call.tokens_in + call.tokens_out}
        try:
            client.post(url, json=body, timeout=PROGRESS_TIMEOUT_SECONDS).raise_for_status()
        except httpx2.HTTPError:
            # Only the live display is lost: the answer carries every call again
            pass

    return report


def create_app(client: httpx2.Client | None = None, rubrics_dir: Path | None = None) -> FastAPI:
    app = FastAPI(title=f"scd-{SERVICE}")
    http = client or httpx2.Client()
    endpoints = endpoints_from_env(os.environ)
    weight = model_weight_from_env(os.environ)
    directory = rubrics_dir or Path(os.environ.get("RUBRICS_DIR", "/app/rubrics"))
    metrics = Metrics()

    # A failed load is not cached, so rubrics mounted late are picked up
    cached = lru_cache(maxsize=1)(lambda: load_rubrics(directory))

    def rubrics() -> RubricSet:
        try:
            return cached()
        except RubricError as error:
            raise HTTPException(503, str(error)) from error

    @app.get("/health")
    def health() -> dict[str, str]:
        """Liveness: the process is running."""
        return {"status": "ok", "service": SERVICE}

    @app.get("/ready")
    def ready() -> dict[str, str]:
        """Readiness: the rubrics load and the knowledge base answers."""
        rubrics()
        try:
            http.get(f"{endpoints.kb}/ready", timeout=3).raise_for_status()
        except httpx2.HTTPError as error:
            raise HTTPException(503, "knowledge base unavailable") from error
        return {"status": "ready", "service": SERVICE}

    @app.get("/versions")
    def versions() -> Versions:
        current = rubrics()
        return Versions(rubrics=current.labels, digest=current.digest)

    @app.post("/intake")
    def intake(request: IntakeRequest) -> IntakeResponse:
        return IntakeResponse(questions=questions(request.idea, request.profile, request.answers))

    @app.post("/assess/{agent}")
    def assess(agent: Agent, request: AssessRequest) -> AssessResponse:
        current = rubrics()
        metrics.add("assessments")
        cache_scope = {
            "user_id": request.profile.user_id,
            "profile_version": request.profile.version,
            "rubric_version": current.digest,
            # Retrieval does not depend on the weights
            "weights_version": "none",
        }
        report = progress_reporter(http, endpoints.orchestrator, request.run_id)
        toolbox = Toolbox(
            agent, http, endpoints, metrics, cache_scope, run_id=request.run_id, report=report
        )
        context = Context(request, toolbox, current, Judge(toolbox, request.idea, weight))
        result = AGENTS[agent](context)
        return AssessResponse(
            agent=agent,
            scores=result.scores,
            evidence=result.evidence,
            facts=result.facts,
            claims=result.claims,
            calls=toolbox.calls,
        )

    @app.get("/metrics", response_class=PlainTextResponse)
    def prometheus() -> str:
        return metrics.render()

    return app


app = create_app()
