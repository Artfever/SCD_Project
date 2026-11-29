"""Sensitivity, what would make this GO, and challenge penalties."""

import pytest
from factory import CONFIG, WORKED, objection, request

from src.analysis import shift_weight
from src.models import Change
from src.service import ChangeError, apply_change, evaluate

# Risk is the least confident score, as the one that moves in the sensitivity runs
CONFIDENCE = {"risk": 0.6}


def test_weight_shift_keeps_the_total_at_100() -> None:
    shifted = shift_weight(CONFIG.weights["portfolio"], "feasibility", 0.8)
    assert shifted["feasibility"] == pytest.approx(20)
    assert shifted["learning"] == pytest.approx(20 + 5 * 20 / 75)
    assert sum(shifted.values()) == pytest.approx(100)


def test_worked_example_is_borderline_through_the_feasibility_weight() -> None:
    result = evaluate(request(confidence=CONFIDENCE), CONFIG)
    assert (result.verdict, result.stability) == ("GO", "BORDERLINE")
    assert result.sensitivity.runs == 14
    lowered = next(
        f for f in result.sensitivity.flips if f.change == "Feasibility weight lowered by 20%"
    )
    assert (lowered.verdict, lowered.score) == ("PIVOT", 69.87)


def test_worked_example_with_competition_raised_is_73_5() -> None:
    after = evaluate(
        apply_change(request(confidence=CONFIDENCE), Change(dimension="competition", score=3.0)),
        CONFIG,
    )
    assert (after.verdict, after.score, after.stability) == ("GO", 73.5, "STABLE")


def test_a_borderline_go_is_offered_a_stable_one() -> None:
    result = evaluate(request(confidence=CONFIDENCE), CONFIG)
    assert result.what_would_make_go
    best = result.what_would_make_go[0]
    assert (best.new_verdict, best.stability) == ("GO", "STABLE")
    assert best.new_value is not None and best.dimension is not None
    assert best.new_value > WORKED[best.dimension]


def test_a_stable_go_needs_nothing_and_shows_what_would_lose_it() -> None:
    strong = dict.fromkeys(WORKED, 4.5)
    result = evaluate(request(strong), CONFIG)
    assert (result.verdict, result.stability, result.what_would_make_go) == ("GO", "STABLE", [])
    assert result.sensitivity.flipped == 0
    assert result.flips_if
    assert all(option.new_verdict != "GO" for option in result.flips_if)


def test_pivot_gets_the_smallest_single_raise() -> None:
    result = evaluate(request({"competition": 1.0}), CONFIG)
    assert result.verdict == "PIVOT"
    assert result.what_would_make_go
    assert all(option.new_verdict == "GO" for option in result.what_would_make_go)


def test_two_raises_are_offered_when_one_is_not_enough() -> None:
    result = evaluate(request(dict.fromkeys(WORKED, 2.0)), CONFIG)
    assert result.verdict == "NO-GO"
    for option in result.what_would_make_go:
        assert option.new_verdict == "GO"


@pytest.mark.parametrize(
    ("facts", "words"),
    [
        ({"estimated_hours": 300}, "gap of 60 hours"),
        ({"blockers": ["spyware"]}, "Remove the blocker: spyware"),
        (
            {"duplicate": {"card_id": "c", "name": "BoardKeeper", "similarity": 0.9}},
            "Differentiate from BoardKeeper",
        ),
    ],
)
def test_a_failed_gate_says_what_must_change(facts: dict[str, object], words: str) -> None:
    strong = dict.fromkeys(WORKED, 4.0) | {"differentiation": 2.0}
    result = evaluate(request(strong, facts=facts), CONFIG)
    assert result.verdict == "NO-GO"
    assert words in result.what_would_make_go[0].change


def test_missing_evidence_gets_no_invented_change() -> None:
    result = evaluate(request(cards=1), CONFIG)
    assert result.what_would_make_go == [] and result.flips_if == []
    assert result.missing


def test_accepted_objections_lower_score_and_confidence() -> None:
    result = evaluate(request(objections=[objection("competition", "a")]), CONFIG)
    changed = next(s for s in result.scores if s.dimension == "competition")
    assert changed.score == 1.5
    assert changed.confidence == pytest.approx(0.7)
    assert result.score == pytest.approx(70.5 - 15 * 0.5 / 5)
    assert result.challenge[0].score_penalty == 0.5


def test_penalty_is_capped_at_one_point() -> None:
    objections = [objection("competition", claim) for claim in "abcd"]
    result = evaluate(request(objections=objections), CONFIG)
    changed = next(s for s in result.scores if s.dimension == "competition")
    assert changed.score == 1.0
    assert result.challenge[0].confidence_penalty == pytest.approx(0.4)


def test_unsupported_and_repeated_objections_do_not_add_up() -> None:
    objections = [
        objection("competition", "a", supported=False),
        objection("risk", "b"),
        objection("risk", "b"),
    ]
    result = evaluate(request(objections=objections), CONFIG)
    assert [(p.dimension, p.score_penalty) for p in result.challenge] == [("risk", 0.5)]


def test_what_if_changes_hours_and_blockers() -> None:
    blocked = request(facts={"estimated_hours": 300, "blockers": ["spyware"]})
    after = apply_change(blocked, Change(available_hours=400, clear_blockers=True))
    assert evaluate(after, CONFIG).gates.feasibility == "pass"
    assert after.facts.blockers == []
    assert blocked.facts.blockers == ["spyware"]


def test_what_if_never_invents_a_score_without_evidence() -> None:
    with pytest.raises(ChangeError):
        apply_change(request({"risk": None}), Change(dimension="risk", score=5))


@pytest.mark.parametrize(
    ("scores", "facts"),
    [
        ({"competition": 1.0}, {}),
        ({}, {"estimated_hours": 300}),
        ({}, {"blockers": ["spyware"]}),
        (
            {"differentiation": 2.0, "competition": 4.0},
            {"duplicate": {"card_id": "c", "name": "BoardKeeper", "similarity": 0.9}},
        ),
    ],
)
def test_applying_a_suggestion_gives_what_it_promised(
    scores: dict[str, float], facts: dict[str, object]
) -> None:
    before = request(scores, facts=facts, confidence=CONFIDENCE)
    options = evaluate(before, CONFIG).what_would_make_go
    expressible = [option for option in options if option.change_request is not None]
    assert expressible
    for option in expressible:
        assert option.change_request is not None
        after = evaluate(apply_change(before, option.change_request), CONFIG)
        assert (after.verdict, after.score, after.stability) == (
            option.new_verdict,
            option.new_score,
            option.stability,
        )


def test_a_suggestion_needing_two_scores_carries_no_single_change() -> None:
    # 56 points: no single raise reaches 70, two together can
    result = evaluate(request(dict.fromkeys(WORKED, 2.8)), CONFIG)
    assert result.what_would_make_go
    assert all(option.change_request is None for option in result.what_would_make_go)


def test_the_verdict_keeps_only_the_cited_evidence() -> None:
    data = request()
    one = data.model_copy(
        update={
            "scores": [s.model_copy(update={"evidence_ids": ["card_1#c0"]}) for s in data.scores]
        }
    )
    assert [item.url for item in evaluate(one, CONFIG).evidence] == ["https://example.org/1"]
