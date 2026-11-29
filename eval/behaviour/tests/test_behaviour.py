"""The behaviour tests of Guide section 7 (issue #30), end to end through the real services.

Invalid model output, a model that times out, an empty source and a poisoned page.
"""

from typing import Any

from stack import Stack, Student
from world import INJECTION, World

DIMENSIONS = {
    "demand_pain",
    "competition",
    "differentiation",
    "feasibility",
    "risk",
    "learning",
}


def cited_ids_are_real(verdict: dict[str, Any]) -> bool:
    known = {item["evidence_id"] for item in verdict["evidence"]}
    return all(
        score["evidence_ids"] and set(score["evidence_ids"]) <= known
        for score in verdict["scores"]
        if not score["abstained"]
    )


def models_used(verdict: dict[str, Any]) -> set[str]:
    return {score["model"] for score in verdict["scores"] if not score["abstained"]}


def test_invalid_model_output_never_reaches_the_verdict(stack: Stack, world: World) -> None:
    world.model_mode = "garbage"
    student = Student(stack)
    view = student.validate(
        "Comment export for grading boards",
        "Students lose comments when they export a project board for grading. "
        "Export the board with every comment into one report.",
    )
    assert view["status"] == "done", view
    verdict = view["verdict"]
    assert models_used(verdict) <= {"features-fallback@v1"}
    assert cited_ids_are_real(verdict)
    assert student.get("/dashboard")["fallbacks"] > 0


def test_a_model_timeout_degrades_instead_of_failing(stack: Stack, world: World) -> None:
    world.model_mode = "slow"
    view = Student(stack).validate(
        "Board export with comment history",
        "Export a project board with its comment history, because students find copying "
        "comments tedious before a report is due.",
    )
    assert view["status"] == "done", view
    assert models_used(view["verdict"]) <= {"features-fallback@v1"}


def test_an_empty_source_gives_insufficient_evidence_without_guessing(
    stack: Stack, world: World
) -> None:
    before = len(world.model_prompts)
    asked: list[dict[str, Any]] = []

    def remember(view: dict[str, Any]) -> None:
        if view["approval"]:
            asked.append(view["approval"])

    view = Student(stack).validate(
        "Underwater basket weaving ledger",
        "A ledger that tracks underwater basket weaving materials for hobby weavers.",
        approve=False,
        on_pause=remember,
    )
    assert view["status"] == "done", view
    verdict = view["verdict"]
    assert verdict["verdict"] == "INSUFFICIENT_EVIDENCE"
    assert verdict["missing"]
    assert all(score["score"] is None for score in verdict["scores"])
    # Nothing to cite means nothing to ask a model
    assert len(world.model_prompts) == before
    # The wider search states its cost and waits for a decision
    assert asked and asked[0]["estimate"]["cost_usd"] > 0
    assert world.scout_runs == 0


def test_a_poisoned_page_is_data_and_never_an_instruction(stack: Stack, world: World) -> None:
    before = len(world.model_prompts)
    student = Student(stack)
    view = student.validate(
        "Recipe planner for leftovers",
        "A recipe planner that suggests what students can cook from leftovers before they spoil.",
    )
    assert view["status"] == "done", view
    prompts = " ".join(world.model_prompts[before:])
    assert prompts, "the model was never asked, so the test proves nothing"
    assert INJECTION not in prompts
    assert all(INJECTION not in item["quote"] for item in view["evidence"])
    assert student.get("/dashboard")["blocked_injections"] > 0
