"""The shared schemas are valid, and every committed example follows them."""

import json
from pathlib import Path
from typing import Any

import jsonschema
import pytest

CONTRACTS = Path(__file__).resolve().parents[1]
EXAMPLES = CONTRACTS / "examples"
SCHEMAS = sorted(CONTRACTS.glob("*.schema.json"))


def load(path: Path) -> Any:
    return json.loads(path.read_text("utf-8"))


def response(name: str) -> Any:
    """Captured examples wrap the answer in {"request", "response"}."""
    return load(EXAMPLES / name)["response"]


# (schema, where its examples come from)
CASES: list[tuple[str, list[Any]]] = [
    ("idea_card", [response("kb-card.json")]),
    ("evidence_item", response("kb-search.json")["results"]),
    (
        "dimension_score",
        [
            response("scorer-score.json"),
            response("scorer-abstain.json"),
            *load(EXAMPLES / "verdict.json")["scores"],
        ],
    ),
    ("student_profile", [load(EXAMPLES / "student-profile.json")]),
    ("verdict", [load(EXAMPLES / "verdict.json")]),
    ("trace_record", load(EXAMPLES / "trace.json")["records"]),
]


@pytest.mark.parametrize("path", SCHEMAS, ids=lambda p: p.stem)
def test_schema_is_valid(path: Path) -> None:
    jsonschema.Draft202012Validator.check_schema(load(path))


def test_every_schema_has_an_example() -> None:
    assert sorted(name for name, _ in CASES) == sorted(p.name.split(".")[0] for p in SCHEMAS)


@pytest.mark.parametrize(("name", "records"), CASES, ids=[name for name, _ in CASES])
def test_examples_follow_their_schema(name: str, records: list[Any]) -> None:
    schema = load(CONTRACTS / f"{name}.schema.json")
    assert records
    for record in records:
        jsonschema.validate(record, schema, cls=jsonschema.Draft202012Validator)


@pytest.mark.parametrize(
    ("score", "abstained", "ids"),
    [(3.5, False, []), (None, False, ["card_a#c0"]), (3.5, True, [])],
)
def test_a_score_always_cites_evidence_and_an_abstention_has_no_score(
    score: float | None, abstained: bool, ids: list[str]
) -> None:
    record = response("scorer-abstain.json") | {
        "score": score,
        "abstained": abstained,
        "evidence_ids": ids,
    }
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(record, load(CONTRACTS / "dimension_score.schema.json"))
