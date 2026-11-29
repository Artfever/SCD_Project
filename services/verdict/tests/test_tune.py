import json
from pathlib import Path
from typing import Any

import pytest
from factory import CONFIG, ROOT, request_data

from src.tune import main, measure, read_requests, tune

CONFIG_FILE = str(ROOT / "config" / "verdict.yaml")


def level(value: float) -> dict[str, float]:
    names = ("demand_pain", "competition", "differentiation", "feasibility", "risk", "learning")
    return dict.fromkeys(names, value)


def write(path: Path, rows: list[tuple[str, dict[str, Any]]]) -> Path:
    lines = [
        json.dumps({"id": f"i{n}", "human_verdict": verdict, "request": data})
        for n, (verdict, data) in enumerate(rows)
    ]
    path.write_text("\n".join(lines), "utf-8")
    return path


def test_a_false_go_moves_the_threshold_up(tmp_path: Path) -> None:
    # Scores 72, which the starting values call GO, but people rejected it
    rows = [("NO-GO", request_data(level(3.6))), ("GO", request_data(level(4.5)))]
    items = read_requests(write(tmp_path / "r.jsonl", rows), CONFIG)
    assert measure(items, CONFIG).false_go == 1
    tuned = tune(items, CONFIG)
    assert measure(items, tuned).false_go == 0
    assert measure(items, tuned).agreement >= measure(items, CONFIG).agreement


def test_perfect_agreement_changes_nothing(tmp_path: Path) -> None:
    rows = [("GO", request_data(level(4.5))), ("NO-GO", request_data(level(2.0)))]
    items = read_requests(write(tmp_path / "r.jsonl", rows), CONFIG)
    assert tune(items, CONFIG) == CONFIG


def test_report_has_both_matrices_and_the_warning(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rows = write(tmp_path / "r.jsonl", [("GO", request_data(level(4.0)))])
    out = tmp_path / "out" / "tuning.md"
    code = main(["--requests", str(rows), "--config", CONFIG_FILE, "--report", str(out)])
    text = capsys.readouterr().out
    assert code == 0 and out.exists()
    assert "## Before" in text and "## After" in text and "false GO" in text
    assert "only 1 labelled ideas" in text


def test_an_empty_set_produces_no_numbers(tmp_path: Path) -> None:
    empty = tmp_path / "empty.jsonl"
    empty.write_text("", "utf-8")
    assert main(["--requests", str(empty), "--config", CONFIG_FILE]) == 1


def test_a_broken_line_names_its_position(tmp_path: Path) -> None:
    path = tmp_path / "bad.jsonl"
    path.write_text('{"id": "x"}\n', "utf-8")
    with pytest.raises(SystemExit, match="bad.jsonl:1"):
        read_requests(path, CONFIG)
