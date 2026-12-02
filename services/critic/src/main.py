"""M12 Critic and Guardrails: claim checks, the input rail and approval above budget."""

import logging
import os
from collections import Counter
from collections.abc import Mapping
from pathlib import Path

import httpx2
from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse

from src.approval import decide
from src.claims import assess
from src.guard import is_suspicious
from src.judge import Judge
from src.models import (
    ApprovalRequest,
    ApprovalResponse,
    CheckRequest,
    CheckResponse,
    ClaimResult,
    Evidence,
    InputRequest,
    InputResponse,
)
from src.prompts import PromptError, load_prompt
from src.rails import check_input

SERVICE = "critic"
METRICS = (
    "claims",
    "unsupported_claims",
    "blocked_injections",
    "blocked_inputs",
    "redactions",
    "approvals_required",
    "judge_overrides",
    "judge_errors",
)
log = logging.getLogger(SERVICE)


def create_app(
    client: httpx2.Client | None = None,
    prompts_dir: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> FastAPI:
    settings = os.environ if env is None else env
    folder = prompts_dir or Path(settings.get("PROMPTS_DIR", "/app/prompts"))
    app = FastAPI(title=f"scd-{SERVICE}")
    metrics: Counter[str] = Counter()

    prompt_error = ""
    judge: Judge | None = None
    try:
        prompt = load_prompt(folder, "critic_judge")
    except PromptError as error:
        prompt_error = str(error)
        log.error("%s", error)
    else:
        if settings.get("MODEL_URL"):
            timeout = float(settings.get("MODEL_TIMEOUT_SECONDS", "60"))
            judge = Judge(
                settings["MODEL_URL"],
                settings.get("MODEL_NAME", "critic"),
                prompt,
                client or httpx2.Client(timeout=timeout),
            )

    def review(request: CheckRequest) -> CheckResponse:
        evidence: dict[str, Evidence] = {}
        blocked: dict[str, None] = {}  # ordered set
        for item in request.evidence:
            evidence.setdefault(item.evidence_id, item)
            if is_suspicious(item.quote):
                blocked[item.evidence_id] = None
        metrics["blocked_injections"] += len(blocked)
        results = []
        for claim in request.claims:
            supported, reason = assess(claim, evidence, blocked.keys())
            if supported and judge is not None:
                quotes = [evidence[value].quote for value in dict.fromkeys(claim.evidence_ids)]
                opinion = judge.opinion(claim.claim, quotes)
                if opinion is None:
                    metrics["judge_errors"] += 1
                elif not opinion.supported:
                    metrics["judge_overrides"] += 1
                    supported, reason = (
                        False,
                        f"rejected by the model judge: {opinion.reason}"[:300],
                    )
            metrics["claims"] += 1
            metrics["unsupported_claims"] += not supported
            results.append(
                ClaimResult(
                    claim=claim.claim,
                    dimension=claim.dimension,
                    evidence_ids=claim.evidence_ids,
                    supported=supported,
                    reason=reason,
                )
            )
        return CheckResponse(results=results, blocked_evidence=list(blocked))

    @app.get("/health")
    def health() -> dict[str, str]:
        """Liveness: the process is running."""
        return {"status": "ok", "service": SERVICE}

    @app.get("/ready")
    def ready() -> dict[str, str]:
        """Readiness: the prompt files are mounted. The optional judge is not required."""
        if prompt_error:
            raise HTTPException(503, prompt_error)
        return {"status": "ready", "service": SERVICE}

    @app.post("/input")
    def input_rail(request: InputRequest) -> InputResponse:
        response = check_input(request.text, request.short)
        metrics["blocked_inputs"] += not response.allowed
        metrics["redactions"] += sum(r.startswith("redacted") for r in response.reasons)
        return response

    @app.post("/check")
    def check(request: CheckRequest) -> CheckResponse:
        return review(request)

    @app.post("/approval")
    def approval(request: ApprovalRequest) -> ApprovalResponse:
        response = decide(request)
        metrics["approvals_required"] += response.required
        return response

    @app.get("/metrics", response_class=PlainTextResponse)
    def prometheus() -> str:
        return "".join(f"critic_{name}_total {metrics[name]}\n" for name in METRICS)

    return app


app = create_app()
