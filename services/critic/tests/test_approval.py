from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.main import create_app

PROMPTS = Path(__file__).resolve().parents[3] / "prompts"
client = TestClient(create_app(prompts_dir=PROMPTS, env={}))
BUDGET = {"tokens": 1000, "pages": 5, "steps": 10, "cost_usd": 0.05}


def ask(estimate: dict[str, Any], spent: dict[str, Any]) -> dict[str, Any]:
    body = {"action": "deep_search", "estimate": estimate, "spent": spent, "budget": BUDGET}
    result: dict[str, Any] = client.post("/approval", json=body).json()
    return result


@pytest.mark.parametrize(
    ("name", "spent", "extra"),
    [("tokens", 900, 101), ("pages", 3, 3), ("steps", 10, 1), ("cost_usd", 0.04, 0.02)],
)
def test_required_above_any_cap(name: str, spent: float, extra: float) -> None:
    answer = ask({name: extra}, {name: spent})
    assert answer["required"] is True
    assert name in answer["reason"]


def test_not_required_exactly_at_the_cap() -> None:
    answer = ask({"tokens": 100, "cost_usd": 0.02}, {"tokens": 900, "cost_usd": 0.03})
    assert answer["required"] is False
    assert answer["estimate"]["tokens"] == 100


def test_a_budget_with_a_missing_or_misspelt_cap_is_rejected() -> None:
    body = {"action": "x", "estimate": {}, "budget": {"max_tokens": 5}}
    assert client.post("/approval", json=body).status_code == 422
