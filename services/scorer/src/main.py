"""M10 Scoring Model: applies a rubric to an idea and its evidence."""

import os

import httpx2
from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse

from src.models import DimensionScore, ScoreRequest
from src.scoring import (
    Backend,
    Scorer,
    ScoringError,
    api_url,
    backends_from_env,
    prompt,
)

SERVICE = "scorer"
METRICS = ("scores", "abstentions", "invalid_outputs", "backend_errors", "fallbacks")


def create_app(
    backends: list[Backend] | None = None, client: httpx2.Client | None = None
) -> FastAPI:
    app = FastAPI(title=f"scd-{SERVICE}")
    timeout = float(os.environ.get("MODEL_TIMEOUT_SECONDS", "120"))
    scorer = Scorer(
        backends_from_env(os.environ) if backends is None else backends,
        client or httpx2.Client(timeout=timeout),
        structured=os.environ.get("STRUCTURED_OUTPUT", "on").lower() != "off",
    )

    @app.get("/health")
    def health() -> dict[str, str]:
        """Liveness: the process is running."""
        return {"status": "ok", "service": SERVICE}

    @app.get("/ready")
    def ready() -> dict[str, str]:
        """Readiness: a configured model answers. Without any model the service only abstains."""
        if not scorer.backends:
            return {"status": "ready", "service": SERVICE, "model": "not configured"}
        for backend in scorer.backends:
            try:
                headers = {"Authorization": f"Bearer {backend.api_key}"} if backend.api_key else {}
                url = api_url(backend.url, "/models")
                scorer.client.get(url, headers=headers, timeout=3).raise_for_status()
            except httpx2.HTTPError:
                continue
            return {"status": "ready", "service": SERVICE, "model": backend.model}
        raise HTTPException(503, "no model is reachable")

    @app.post("/prompt")
    def build_prompt(request: ScoreRequest) -> list[dict[str, str]]:
        """The exact messages a model receives, so that training data matches serving."""
        return prompt(request)

    @app.post("/score")
    def score(request: ScoreRequest) -> DimensionScore:
        try:
            return scorer.score(request)
        except ScoringError as error:
            raise HTTPException(502, str(error)) from error

    @app.get("/metrics", response_class=PlainTextResponse)
    def metrics() -> str:
        return "".join(f"scorer_{name}_total {scorer.metrics[name]}\n" for name in METRICS)

    return app


app = create_app()
