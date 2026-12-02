"""Small builders for verdict requests. The defaults pass every gate."""

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from src.config import Config, load_config
from src.models import DIMENSIONS, VerdictRequest

ROOT = Path(__file__).resolve().parents[3]
SHIPPED: Config = load_config(ROOT / "config" / "verdict.yaml")
# The tests of the engine follow the worked example and the boundaries of the project
# description (T_go 70, floor 1.5), whatever values were tuned for the shipped file.
CONFIG: Config = SHIPPED.model_copy(
    update={
        "thresholds": SHIPPED.thresholds.model_copy(update={"t_go": 70.0, "floor": 1.5}),
    }
)

# Project section 5.4
WORKED = {
    "demand_pain": 3.5,
    "competition": 2.0,
    "differentiation": 3.0,
    "feasibility": 4.0,
    "risk": 3.5,
    "learning": 4.5,
}
PLATFORMS = ("hackernews", "github", "devto")


def evidence(cards: int = 5, platforms: int = 3) -> list[dict[str, str]]:
    return [
        {
            "evidence_id": f"card_{n}#c0",
            "card_id": f"card_{n}",
            "source": PLATFORMS[n % platforms],
            "url": f"https://example.org/{n}",
        }
        for n in range(cards)
    ]


def score(
    dimension: str, value: float | None, confidence: float = 0.8, ids: list[str] | None = None
) -> dict[str, Any]:
    abstained = value is None
    return {
        "dimension": dimension,
        "score": value,
        "confidence": 0.0 if abstained else confidence,
        "evidence_ids": [] if abstained else ids or ["card_0#c0"],
        "features": {},
        "reason": "test",
        "rubric_version": f"{dimension}@v1",
        "model": "test",
        "abstained": abstained,
    }


def request_data(
    scores: Mapping[str, float | None] | None = None,
    *,
    goal: str = "portfolio",
    confidence: dict[str, float] | None = None,
    cards: int = 5,
    platforms: int = 3,
    facts: dict[str, Any] | None = None,
    objections: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    values: dict[str, float | None] = {**WORKED, **(scores or {})}
    items = evidence(cards, platforms)
    # Each score cites every card, so the evidence counts are exactly what the test asked for
    ids = [item["evidence_id"] for item in items]
    return {
        "idea_id": "idea_5",
        "version": 1,
        "run_id": "run_90",
        "goal": goal,
        "scores": [
            score(d, values[d], (confidence or {}).get(d, 0.8), ids or ["card_0#c0"])
            for d in DIMENSIONS
        ],
        "evidence": items,
        "facts": {"estimated_hours": 100, "available_hours": 240} | (facts or {}),
        "objections": objections or [],
    }


def request(scores: Mapping[str, float | None] | None = None, **options: Any) -> VerdictRequest:
    return VerdictRequest.model_validate(request_data(scores, **options))


def objection(dimension: str, claim: str = "claim", supported: bool = True) -> dict[str, Any]:
    return {
        "dimension": dimension,
        "claim": claim,
        "supported": supported,
        "evidence_ids": ["card_0#c0"],
    }
