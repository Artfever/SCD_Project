"""M8 Idea Generator agents: Ideator, Gap Analyst and Skeptic.

The debate loop itself is run by the orchestrator (M3), which also calls the critic.
"""

import logging
import os
from collections import Counter
from collections.abc import Mapping
from pathlib import Path

import httpx2
from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse

from src.gap_analyst import GapAnalyst
from src.ideator import Ideator
from src.knowledge import KnowledgeBase
from src.llm import Model
from src.models import (
    GapAnalysisRequest,
    IdeasResponse,
    IdeateRequest,
    SkepticRequest,
    SkepticResponse,
)
from src.prompts import Prompt, PromptError, load_prompt
from src.skeptic import Skeptic

SERVICE = "ideation"
METRICS = (
    "ideas",
    "dropped_gaps",
    "objections",
    "fatal_objections",
    "blocked_injections",
    "invalid_outputs",
    "fallbacks",
    "kb_errors",
)
log = logging.getLogger(SERVICE)


def create_app(
    client: httpx2.Client | None = None,
    prompts_dir: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> FastAPI:
    settings = os.environ if env is None else env
    folder = prompts_dir or Path(settings.get("PROMPTS_DIR", "/app/prompts"))
    http = client or httpx2.Client(timeout=float(settings.get("MODEL_TIMEOUT_SECONDS", "60")))
    app = FastAPI(title=f"scd-{SERVICE}")
    metrics: Counter[str] = Counter()

    prompts: dict[str, Prompt] = {}
    prompt_error = ""
    try:
        for name in ("ideation_ideator", "ideation_skeptic"):
            prompts[name] = load_prompt(folder, name)
    except PromptError as error:
        prompt_error = str(error)
        log.error("%s", error)

    model = (
        Model(
            settings["MODEL_URL"],
            settings.get("MODEL_NAME", "ideation"),
            http,
            metrics,
            int(settings.get("MODEL_MAX_TOKENS") or 300),
        )
        if settings.get("MODEL_URL")
        else None
    )
    knowledge = KnowledgeBase(settings.get("KB_URL", "http://kb:8000"), http)
    ideator = Ideator(model, prompts.get("ideation_ideator"), metrics)
    analyst = GapAnalyst(knowledge, metrics)
    # No model for the Skeptic: it would send the title of a student's own idea out of the
    # cluster, and the critic accepts an objection by its words, so a model's wording could
    # change a score and with it a verdict (decision record 0005)
    skeptic = Skeptic(knowledge, None, None, metrics)

    @app.get("/health")
    def health() -> dict[str, str]:
        """Liveness: the process is running."""
        return {"status": "ok", "service": SERVICE}

    @app.get("/ready")
    def ready() -> dict[str, str]:
        """Readiness: the prompts are mounted and the knowledge base answers."""
        if prompt_error:
            raise HTTPException(503, prompt_error)
        if not knowledge.ready():
            raise HTTPException(503, "knowledge base unavailable")
        return {"status": "ready", "service": SERVICE}

    @app.post("/ideate")
    def ideate(request: IdeateRequest) -> IdeasResponse:
        ideas, calls = ideator.propose(request)
        return IdeasResponse(ideas=ideas, calls=calls)

    @app.post("/gap-analysis")
    def gap_analysis(request: GapAnalysisRequest) -> IdeasResponse:
        ideas, calls = analyst.analyse(request.ideas)
        return IdeasResponse(ideas=ideas, calls=calls)

    @app.post("/skeptic")
    def object_to(request: SkepticRequest) -> SkepticResponse:
        objections, evidence, calls = skeptic.object_to(request)
        return SkepticResponse(
            objections=objections,
            evidence=[item.model_dump(exclude_none=True) for item in evidence],
            calls=calls,
        )

    @app.get("/metrics", response_class=PlainTextResponse)
    def prometheus() -> str:
        return "".join(f"ideation_{name}_total {metrics[name]}\n" for name in METRICS)

    return app


app = create_app()
