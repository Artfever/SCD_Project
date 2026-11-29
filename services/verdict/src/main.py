"""M11 Verdict Engine: fixed rules, no model, no network."""

import logging
from collections import Counter

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse

from src.config import Config, load_config
from src.models import Verdict, VerdictRequest, WhatIfRequest, WhatIfResponse
from src.service import ChangeError, apply_change, evaluate

SERVICE = "verdict"
VERDICTS = ("GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE")
log = logging.getLogger(SERVICE)


def create_app(config: Config | None = None) -> FastAPI:
    app = FastAPI(title=f"scd-{SERVICE}")
    metrics: Counter[str] = Counter()
    failure = ""
    if config is None:
        try:
            config = load_config()
        except (OSError, ValueError) as error:
            # Stay alive but not ready, so the rollout stops and the log says why
            failure = str(error)
            log.error("verdict rules could not be loaded: %s", failure)

    def rules() -> Config:
        if config is None:
            raise HTTPException(503, "verdict rules are not loaded")
        return config

    @app.get("/health")
    def health() -> dict[str, str]:
        """Liveness: the process is running."""
        return {"status": "ok", "service": SERVICE}

    @app.get("/ready")
    def ready() -> dict[str, str]:
        """Readiness: the rules in verdict.yaml were loaded and are valid."""
        return {"status": "ready", "service": SERVICE, "rules": f"w{rules().version}"}

    @app.get("/config")
    def current_config() -> Config:
        return rules()

    @app.post("/verdict")
    def verdict(request: VerdictRequest) -> Verdict:
        result = evaluate(request, rules())
        metrics[result.verdict] += 1
        return result

    @app.post("/whatif")
    def whatif(body: WhatIfRequest) -> WhatIfResponse:
        try:
            changed = apply_change(body.request, body.change)
        except ChangeError as error:
            raise HTTPException(422, str(error)) from error
        return WhatIfResponse(
            before=evaluate(body.request, rules()), after=evaluate(changed, rules())
        )

    @app.get("/metrics", response_class=PlainTextResponse)
    def prometheus() -> str:
        return "".join(
            f'verdict_decisions_total{{verdict="{name}"}} {metrics[name]}\n' for name in VERDICTS
        )

    return app


app = create_app()
