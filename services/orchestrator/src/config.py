"""Settings from the environment and the run budgets from `CONFIG_DIR/budgets.yaml`."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

SERVICES = (
    "profile",
    "kb",
    "analyst",
    "scouts",
    "validators",
    "ideation",
    "verdict",
    "critic",
    "agentops",
)
# The course description limits the debate to three rounds, whatever the file says
MAX_DEBATE_ROUNDS = 3


class Estimate(BaseModel):
    """What a step is expected to cost, as shown to the user before approval."""

    tokens: int = Field(default=0, ge=0)
    pages: int = Field(default=0, ge=0)
    steps: int = Field(default=0, ge=0)
    cost_usd: float = Field(default=0.0, ge=0)


class RunLimits(BaseModel):
    max_steps: int = Field(ge=0)
    max_tokens: int = Field(ge=0)
    max_pages: int = Field(ge=0)
    max_cost_usd: float = Field(ge=0)


class Retries(BaseModel):
    attempts: int = Field(ge=1, le=5)
    backoff_seconds: float = Field(ge=0)


class Timeouts(BaseModel):
    default: float = Field(gt=0)
    scoring: float = Field(gt=0)


class DiscoverLimits(BaseModel):
    max_rounds: int = Field(ge=1)
    max_ideas: int = Field(ge=1, le=10)


class Budgets(BaseModel):
    version: int
    run: RunLimits
    price_per_1k_tokens_usd: float = Field(ge=0)
    deep_search: Estimate
    retries: Retries
    timeouts_seconds: Timeouts
    discover: DiscoverLimits


@dataclass(frozen=True)
class Settings:
    urls: Mapping[str, str]
    config_dir: Path
    max_active_runs: int = 20
    max_runs_per_user: int = 3
    max_finished_runs: int = 200
    # A run waiting for the user is given up after this long
    pause_timeout: float = 1800.0
    memo_ttl: float = 3600.0
    heartbeat: float = 15.0


def load_settings(env: Mapping[str, str]) -> Settings:
    return Settings(
        urls={
            name: env.get(f"{name.upper()}_URL", f"http://{name}:8000").rstrip("/")
            for name in SERVICES
        },
        config_dir=Path(env.get("CONFIG_DIR", "/app/config")),
        max_active_runs=int(env.get("MAX_ACTIVE_RUNS", "20")),
        max_runs_per_user=int(env.get("MAX_RUNS_PER_USER", "3")),
        pause_timeout=float(env.get("PAUSE_TIMEOUT_SECONDS", "1800")),
        memo_ttl=float(env.get("MEMO_TTL_SECONDS", "3600")),
    )


def load_budgets(config_dir: Path) -> Budgets:
    text = (config_dir / "budgets.yaml").read_text("utf-8")
    return Budgets.model_validate(yaml.safe_load(text))
