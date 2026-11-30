"""The parts of training that need no model library (and so run in CI)."""

import json
from pathlib import Path
from typing import Any

from src.dataset import read_rows, write_rows
from src.train import Settings, example, judge, main, metrics, report, split_validation

DATA = Path(__file__).resolve().parents[1] / "data"


def row(idea: str, score: float = 3) -> dict[str, Any]:
    answer = {"reason": "r", "evidence_ids": ["card_a#c0"], "score": score}
    return {
        "idea_id": idea,
        "dimension": "risk",
        "checked": True,
        "messages": [
            {"role": "system", "content": "rubric"},
            {"role": "user", "content": "IDEA: x\nEVIDENCE:\n[card_a#c0] q\n[card_b#c1] p"},
            {"role": "assistant", "content": json.dumps(answer)},
        ],
    }


def answer(**changes: Any) -> str:
    values: dict[str, Any] = {"score": 4, "evidence_ids": ["card_a#c0"], "abstain": False}
    return json.dumps(values | changes)


def test_validation_holds_out_whole_ideas() -> None:
    rows = [row(f"idea{n}") for n in range(20) for _ in range(3)]
    training, validation = split_validation(rows)
    assert len({r["idea_id"] for r in validation}) == 2
    assert not {r["idea_id"] for r in training} & {r["idea_id"] for r in validation}
    assert split_validation([row("only")])[1] == []


def test_only_the_answer_is_the_completion() -> None:
    sample = example(row("a"))
    assert [m["role"] for m in sample["prompt"]] == ["system", "user"]
    assert [m["role"] for m in sample["completion"]] == ["assistant"]


def test_outputs_are_judged_like_the_service_reads_them() -> None:
    good = judge(row("a"), "Here: " + answer())
    assert (good["valid_json"], good["score"], good["real"]) == (True, 4.0, 1)
    invented = judge(row("a"), answer(evidence_ids=["card_a#c0", "card_z#c9"]))
    assert (invented["score"], invented["cited"], invented["real"]) == (None, 2, 1)
    assert judge(row("a"), answer(evidence_ids=[]))["score"] is None
    assert judge(row("a"), answer(score=9))["score"] is None
    assert judge(row("a"), answer(score=True))["score"] is None
    assert judge(row("a"), answer(abstain=True))["abstained"] is True
    for broken in ("", "no json", "{not: json}", "[1, 2]", "} {"):
        assert judge(row("a"), broken)["valid_json"] is False


def test_metrics_and_table(tmp_path: Path) -> None:
    base = {"valid_json": True, "abstained": False, "cited": 1, "real": 1, "seconds": 2.0}
    records: list[dict[str, Any]] = [
        base | {"score": 4.0, "expected": 4.0},
        base | {"score": 1.0, "expected": 4.0, "real": 0},
        base | {"score": None, "expected": 2.0, "valid_json": False, "cited": 0, "real": 0},
    ]
    records.append(base | {"score": None, "expected": None, "abstained": True, "cited": 0,
                           "real": 0})  # fmt: skip
    result = metrics(records)
    assert (result["abstained_rightly"], result["abstained_wrongly"]) == (1.0, 0.0)
    assert result["mean_absolute_error"] == 1.5
    assert result["within_1_point"] == 0.5
    assert result["valid_json"] == 0.75
    assert result["real_evidence_ids"] == 0.5
    assert metrics([])["mean_absolute_error"] is None
    write_rows(tmp_path / "eval-base.jsonl", records)
    write_rows(tmp_path / "eval-tuned.jsonl", records[:1])
    table = report([tmp_path / "eval-base.jsonl", tmp_path / "eval-tuned.jsonl"])
    assert "| mean_absolute_error | 1.5 | 0.0 |" in table
    assert main(["report", str(tmp_path / "eval-tuned.jsonl")]) == 0


def test_committed_data_is_ready_to_train() -> None:
    training = read_rows(DATA / "train.jsonl")
    test = read_rows(DATA / "test.jsonl")
    assert len(training) + len(test) >= 300
    assert sum(r["checked"] for r in test) >= 60 or len(test) >= 60
    assert not {r["idea_id"] for r in training} & {r["idea_id"] for r in test}
    for item in [*training, *test]:
        reply = json.loads(item["messages"][2]["content"])
        assert judge(item, item["messages"][2]["content"])["score"] == reply["score"]
    assert Settings().epochs > 0
