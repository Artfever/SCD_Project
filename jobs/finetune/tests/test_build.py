"""Building the second training set, with the validators computing the features."""

import json
from typing import Any

import httpx2

from src.build import abstains, build, parts, with_input
from tests.stand_in import stand_in


def row(idea: str, dimension: str, text: str, quote: str, abstain: bool = False) -> dict[str, Any]:
    answer = {"reason": "r", "evidence_ids": [] if abstain else ["card_1#c0"], "score": 3}
    return {
        "idea_id": idea,
        "dimension": dimension,
        "checked": True,
        "checked_by": "me",
        "messages": [
            {"role": "system", "content": "rubric"},
            {"role": "user", "content": f"IDEA: {text}\nEVIDENCE:\n[card_1#c0] {quote}"},
            {"role": "assistant", "content": json.dumps(answer | {"abstain": abstain})},
        ],
    }


# Twelve ideas that share no content word with one another's evidence
TOPICS = (
    "garden beetroot", "violin rosin", "harbour tide", "pottery kiln", "glacier crampon",
    "falcon perch", "sourdough crumb", "telescope nebula", "marathon blister", "origami crease",
    "beehive nectar", "canoe paddle",
)  # fmt: skip


def rows() -> list[dict[str, Any]]:
    return [
        row(f"idea{n}", dimension, f"{topic} diary. Notes about {topic}", f"{topic}\nsecond line")
        for n, topic in enumerate(TOPICS)
        for dimension in ("demand_pain", "competition", "differentiation", "risk")
    ]


def test_evidence_with_line_breaks_survives_rewriting() -> None:
    original = row("a", "risk", "Title. Text", "one\ntwo")
    idea, evidence = parts(original)
    assert (idea, evidence) == ("Title. Text", [("card_1#c0", "one\ntwo")])
    rewritten = with_input(original, idea, evidence, {"b": 1, "a": None})
    content = rewritten["messages"][1]["content"]
    assert content.endswith('[card_1#c0] one\ntwo\nFEATURES: {"a": null, "b": 1}')
    assert parts(rewritten) == (idea, evidence)


def test_build_adds_features_abstentions_and_keeps_the_test_ideas() -> None:
    checked = rows()
    test = [r for r in checked if r["idea_id"] in ("idea0", "idea1")]
    drafted = [row("new", "learning", "New. Idea", "q", abstain=True)]
    with stand_in() as (url, assess), httpx2.Client(base_url=url) as kb:
        training, held, irrelevant = build(checked, drafted, test, kb, assess)

    assert [(r["idea_id"], r["dimension"]) for r in held] == [
        (r["idea_id"], r["dimension"]) for r in test
    ]
    assert [r["messages"][2] for r in held] == [r["messages"][2] for r in test]
    assert not {r["idea_id"] for r in training} & {"idea0", "idea1"}
    for item in [*training, *held]:
        if item["dimension"] != "risk" and item["idea_id"] != "new":
            assert "\nFEATURES: " in item["messages"][1]["content"]
    abstaining = [r for r in training if abstains(r)]
    assert "new" in {r["idea_id"] for r in abstaining}
    built = [r for r in abstaining if r.get("by_construction")]
    assert built and not any(r["checked"] for r in built)
    for item in [*built, *irrelevant]:
        idea, evidence = parts(item)
        assert idea.split()[0] not in evidence[0][1]
    assert len(abstaining) / len(training) <= 0.21
    assert irrelevant and all(abstains(r) for r in irrelevant)
    assert {r["idea_id"] for r in irrelevant} <= {"idea0", "idea1"}
