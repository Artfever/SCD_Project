"""Every gate and every threshold edge (Project section 5)."""

from collections.abc import Mapping
from typing import Any

import pytest
from factory import CONFIG, request

from src.service import evaluate

LEVEL = {d: 3.5 for d in ("demand_pain", "competition", "differentiation", "feasibility", "risk")}


def decide(scores: Mapping[str, float | None] | None = None, **options: Any) -> Any:
    return evaluate(request(scores, **options), CONFIG)


def test_worked_example_gives_70_5() -> None:
    result = decide()
    assert (result.verdict, result.score) == ("GO", 70.5)
    assert result.gates.model_dump() == dict.fromkeys(
        ("evidence", "feasibility", "risk", "duplicate"), "pass"
    )


def test_same_input_gives_the_same_output() -> None:
    assert decide() == decide()


@pytest.mark.parametrize(
    ("cards", "platforms", "verdict"),
    [(2, 2, "INSUFFICIENT_EVIDENCE"), (3, 1, "INSUFFICIENT_EVIDENCE"), (3, 2, "GO")],
)
def test_evidence_gate(cards: int, platforms: int, verdict: str) -> None:
    result = decide(
        cards=cards, platforms=platforms, scores={"competition": 3.5}, confidence={"risk": 0.9}
    )
    assert result.verdict == verdict
    assert result.gates.evidence == ("pass" if verdict == "GO" else "fail")
    if verdict != "GO":
        assert result.missing and result.gates.feasibility == "not_checked"


def test_only_cited_evidence_counts() -> None:
    data = request()
    one = data.model_copy(
        update={
            "scores": [s.model_copy(update={"evidence_ids": ["card_0#c0"]}) for s in data.scores]
        }
    )
    assert evaluate(one, CONFIG).gates.evidence == "fail"


@pytest.mark.parametrize(("estimate", "gate"), [(240, "pass"), (241, "fail")])
def test_feasibility_gate_states_the_hours_gap(estimate: int, gate: str) -> None:
    result = decide(facts={"estimated_hours": estimate, "available_hours": 240})
    assert result.gates.feasibility == gate
    if gate == "fail":
        assert result.verdict == "NO-GO"
        assert "1 hours short" in result.reason
        assert result.gates.risk == "not_checked"


def test_unknown_effort_is_not_guessed() -> None:
    result = decide(facts={"estimated_hours": None})
    assert result.verdict == "INSUFFICIENT_EVIDENCE"
    assert result.gates.feasibility == "not_checked"


def test_risk_gate_names_the_blocker() -> None:
    result = decide(facts={"blockers": ["collects data behind a login"]})
    assert (result.verdict, result.gates.risk) == ("NO-GO", "fail")
    assert "collects data behind a login" in result.reason


def test_a_zero_risk_score_is_a_blocker() -> None:
    assert decide({"risk": 0}).gates.risk == "fail"
    assert decide({"risk": 0.5}).gates.risk == "pass"


@pytest.mark.parametrize(("differentiation", "gate"), [(2.9, "fail"), (3.0, "pass")])
def test_duplicate_gate_names_the_product(differentiation: float, gate: str) -> None:
    result = decide(
        {"differentiation": differentiation},
        facts={"duplicate": {"card_id": "card_x", "name": "BoardKeeper", "similarity": 0.8}},
    )
    assert result.gates.duplicate == gate
    if gate == "fail":
        assert result.verdict == "NO-GO" and "BoardKeeper" in result.reason


def test_first_failing_gate_wins() -> None:
    result = decide(cards=1, facts={"estimated_hours": 999, "blockers": ["illegal"]})
    assert result.verdict == "INSUFFICIENT_EVIDENCE"


def test_missing_floor_dimension_abstains_and_says_which() -> None:
    result = decide({"competition": None})
    assert result.verdict == "INSUFFICIENT_EVIDENCE"
    assert result.missing == ["evidence to score Competition"]


def test_missing_learning_score_rescales_the_other_weights() -> None:
    result = decide({"learning": None})
    assert result.score == pytest.approx((352.5 - 90) / 80 * 20, abs=0.01)
    assert result.verdict != "INSUFFICIENT_EVIDENCE"


def test_low_confidence_abstains() -> None:
    confidence = dict.fromkeys(
        ("demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"), 0.28
    )
    # 0.7 * 0.28 + 0.3 * min(1, 5 / 5) = 0.496
    result = decide(confidence=confidence)
    assert (result.verdict, result.confidence) == ("INSUFFICIENT_EVIDENCE", 0.496)
    # 0.7 * 0.29 + 0.3 = 0.503
    assert decide(confidence=dict.fromkeys(confidence, 0.29)).verdict == "GO"


def test_confidence_formula() -> None:
    assert decide(cards=3, platforms=2).confidence == pytest.approx(0.7 * 0.8 + 0.3 * 0.6)


@pytest.mark.parametrize(
    ("level", "verdict"), [(3.5, "GO"), (3.49, "PIVOT"), (2.5, "PIVOT"), (2.49, "NO-GO")]
)
def test_thresholds(level: float, verdict: str) -> None:
    # Equal scores make the weighted score exactly 20 times the level
    result = decide(dict.fromkeys(LEVEL, level) | {"learning": level})
    assert (result.verdict, result.score) == (verdict, pytest.approx(level * 20))


def test_floor_breach_turns_go_into_pivot_and_names_the_dimension() -> None:
    result = decide(dict.fromkeys(LEVEL, 5.0) | {"learning": 5.0, "competition": 1.4})
    assert result.score is not None and result.score >= 70
    assert (result.verdict, result.weakest_dimension) == ("PIVOT", "competition")
    assert "floor" in result.reason


def test_floor_itself_is_not_a_breach() -> None:
    assert decide(dict.fromkeys(LEVEL, 5.0) | {"competition": 1.5}).verdict == "GO"


def test_learning_has_no_floor() -> None:
    assert decide(dict.fromkeys(LEVEL, 5.0) | {"learning": 0.0}).verdict == "GO"


def test_weights_follow_the_goal() -> None:
    assert decide(goal="startup").score != decide(goal="course_project").score
    assert decide(goal="startup").weights["demand_pain"] == 25


def test_versions_are_recorded() -> None:
    versions = decide().versions
    assert (versions.engine, versions.profile_weights) == ("m11@v1", "w1")
    assert "risk@v1" in versions.rubrics
