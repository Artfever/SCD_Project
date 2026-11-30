import json
from pathlib import Path
from typing import Any

import httpx2
from openpyxl import load_workbook

from src.dataset import load_rubrics, read_rows, write_rows
from src.sheet import answer_of, apply, blank_rows, export, main, parse_request

RUBRICS = Path(__file__).resolve().parents[3] / "rubrics"
USER = "IDEA: =cmd. A tool\nEVIDENCE:\n[card_a#c0] =HYPERLINK(1)\n[card_b#c1] Two [x] words"


def row(idea: str, dimension: str, score: float | None = 5) -> dict[str, Any]:
    messages = [{"role": "system", "content": "rubric"}, {"role": "user", "content": USER}]
    if score is not None:
        answer = {"reason": "model", "evidence_ids": ["card_a#c0"], "score": score}
        answer |= {"confidence": 0.9, "abstain": False}
        messages.append({"role": "assistant", "content": json.dumps(answer)})
    return {
        "idea_id": idea,
        "dimension": dimension,
        "checked": False,
        "checked_by": None,
        "labelled_by": "m" if score is not None else None,
        "messages": messages,
    }


def fill(path: Path, values: dict[str, dict[str, Any]]) -> None:
    book = load_workbook(path)
    sheet = book["Rows"]
    names = [cell.value for cell in sheet[1]]
    for line in range(2, sheet.max_row + 1):
        for name, value in values.get(str(sheet.cell(line, 1).value), {}).items():
            sheet.cell(line, names.index(name) + 1, value)
    book.save(path)


def test_request_is_split_into_idea_evidence_and_features() -> None:
    sample = row("i", "risk")
    sample["messages"][1]["content"] += '\nFEATURES: {"personal_data": true}'
    idea, evidence, features = parse_request(sample)
    assert idea == "=cmd. A tool"
    assert [e[0] for e in evidence] == ["card_a#c0", "card_b#c1"]
    assert evidence[1][1] == "Two [x] words"
    assert features == '{"personal_data": true}'


def test_export_puts_declined_rows_first_and_writes_no_formulas(tmp_path: Path) -> None:
    path = tmp_path / "r.xlsx"
    rows = [row("a", "demand_pain"), row("b", "demand_pain"), row("c", "risk")]
    assert export(rows, [row("hand_x", "risk", None)], load_rubrics(RUBRICS), path) == 4
    sheet = load_workbook(path)["Rows"]
    keys = [sheet.cell(line, 1).value for line in range(2, 6)]
    assert keys[0] == "hand_x|risk"
    assert {str(k).split("|")[1] for k in keys[1:3]} == {"demand_pain", "risk"}
    assert sheet["F2"].value == "declined"
    assert all(cell.data_type != "f" for line in sheet.iter_rows() for cell in line)


def test_scores_are_imported_and_only_filled_rows_count(tmp_path: Path) -> None:
    path = tmp_path / "r.xlsx"
    rows = [row("a", "risk"), row("b", "risk"), row("c", "risk"), row("d", "risk")]
    blanks = [row("hand_x", "risk", None), row("hand_y", "risk", None)]
    export(rows, blanks, load_rubrics(RUBRICS), path)
    fill(
        path,
        {
            "a|risk": {"YOUR SCORE": 5},
            "b|risk": {"YOUR SCORE": 1, "your evidence": "2", "your reason": "mine"},
            "c|risk": {"delete": "x"},
            "hand_x|risk": {"YOUR SCORE": 0, "your evidence": "1, 2", "your reason": "blocker"},
            "hand_y|risk": {"YOUR SCORE": 0},
        },
    )
    new, problems, checked, deleted = apply(path, rows, blanks, "me")
    by_idea = {r["idea_id"]: r for r in new}
    assert (checked, deleted) == (3, 1)
    assert set(by_idea) == {"a", "b", "d", "hand_x"}
    assert answer_of(by_idea["b"])["evidence_ids"] == ["card_b#c1"]
    assert answer_of(by_idea["a"])["reason"] == "model"
    assert answer_of(by_idea["hand_x"])["evidence_ids"] == ["card_a#c0", "card_b#c1"]
    assert (by_idea["d"]["checked"], by_idea["hand_x"]["checked_by"]) == (False, "me")
    assert len(problems) == 1 and "declined row" in problems[0]
    # Importing the same file again changes nothing
    again = apply(path, new, blanks, "me")
    assert again[2] == 0


def test_bad_values_are_reported_not_imported(tmp_path: Path) -> None:
    path = tmp_path / "r.xlsx"
    rows = [row("a", "risk"), row("b", "risk")]
    export(rows, [], load_rubrics(RUBRICS), path)
    fill(path, {"a|risk": {"YOUR SCORE": "high"}, "b|risk": {"YOUR SCORE": 2, "your evidence": 9}})
    new, problems, checked, _ = apply(path, rows, [], "me")
    assert (checked, len(problems)) == (0, 2)
    assert not any(r["checked"] for r in new)


def test_blank_rows_cover_only_unlabelled_hand_ideas() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        assert body["features"] == {"personal_data": True}
        assert body["evidence"] == [{"evidence_id": "card_a#c0", "quote": "q", "source": "s"}]
        return httpx2.Response(200, json=row("x", "risk", None)["messages"])

    def assess(jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        item = {"evidence_id": "card_a#c0", "quote": "q", "source": "s", "name": "n"}
        return [{"risk": {"evidence": [item], "features": {"personal_data": True}}}]

    client = httpx2.Client(base_url="http://s", transport=httpx2.MockTransport(handler))
    written = [
        {"id": "hand_x", "dimensions": ["risk"], "title": "t", "text": "words"},
        {"id": "hand_y", "dimensions": ["risk"], "title": "t", "text": "words"},
    ]
    rubrics = load_rubrics(RUBRICS)
    blanks = list(blank_rows(client, assess, rubrics, written, [row("hand_y", "risk")]))
    assert [b["idea_id"] for b in blanks] == ["hand_x"]


def test_command_line_never_overwrites_scores(tmp_path: Path) -> None:
    data, sheet = tmp_path / "d.jsonl", tmp_path / "r.xlsx"
    write_rows(data, [row("a", "risk")])
    options = ["--file", str(data), "--out", str(sheet), "--rubrics", str(RUBRICS)]
    assert main(["export", "--no-blanks", *options]) == 0
    try:
        main(["export", "--no-blanks", *options])
    except SystemExit as error:
        assert error.code == 2
    else:
        raise AssertionError("an existing spreadsheet was overwritten")
    fill(sheet, {"a|risk": {"YOUR SCORE": 3}})
    assert main(["import", "--reviewer", "me", *options]) == 0
    assert read_rows(data)[0]["checked"] is True
    assert (tmp_path / "d.before-import.jsonl").exists()
