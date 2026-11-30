"""Score the training rows in a spreadsheet.

python -m src.sheet export --out data/review.xlsx          # needs M6 and M10 for declined ideas
python -m src.sheet export --out data/review.xlsx --no-blanks
python -m src.sheet import --out data/review.xlsx --reviewer <your-name>
"""

import argparse
import json
import os
import re
import shutil
import sys
from collections.abc import Iterator
from itertools import zip_longest
from pathlib import Path
from typing import Any

import httpx2
from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from src.dataset import (
    DIMENSIONS,
    EVIDENCE,
    FEATURE_DIMENSIONS,
    Features,
    Row,
    load_rubrics,
    read_rows,
    validator_features,
    write_rows,
)

# name, width, filled in by the person
COLUMNS: tuple[tuple[str, int, bool], ...] = (
    ("key", 12, False),
    ("dimension", 15, False),
    ("idea", 45, False),
    ("evidence", 90, False),
    ("features", 28, False),
    ("model score", 8, False),
    ("model evidence", 10, False),
    ("model reason", 45, False),
    ("YOUR SCORE", 10, True),
    ("your evidence", 12, True),
    ("your reason", 45, True),
    ("delete", 8, True),
)
ITEM = re.compile(r"^\[([^\]\n]+)\] ", re.MULTILINE)
# Confidence recorded for a row the model declined and a person scored
HUMAN_CONFIDENCE = 0.8
MINIMUM = 60


def key_of(row: Row) -> str:
    return f"{row['idea_id']}|{row['dimension']}"


def parse_request(row: Row) -> tuple[str, list[tuple[str, str]], str]:
    """The idea, the evidence as (id, quote) pairs and the features of a row's user message."""
    content = row["messages"][1]["content"]
    idea, _, rest = content.removeprefix("IDEA: ").partition("\nEVIDENCE:\n")
    evidence_text, _, features = rest.partition("\nFEATURES: ")
    parts = ITEM.split(evidence_text)
    evidence = [(parts[i], parts[i + 1].strip()) for i in range(1, len(parts) - 1, 2)]
    return idea, evidence, features


def answer_of(row: Row) -> Row:
    answer: Row = json.loads(row["messages"][2]["content"])
    return answer


def ordered(rows: list[Row], blanks: list[Row]) -> list[Row]:
    """Declined ideas first, then the dimensions in turn, so any first part covers all of them."""
    groups = [
        sorted((r for r in rows if r["dimension"] == d), key=lambda r: key_of(r)[::-1])
        for d in DIMENSIONS
    ]
    mixed = [row for turn in zip_longest(*groups) for row in turn if row is not None]
    return [*blanks, *mixed]


def blank_rows(
    kb: httpx2.Client,
    scorer: httpx2.Client,
    rubrics: dict[str, Any],
    written: list[Row],
    rows: list[Row],
    features: Features,
) -> Iterator[Row]:
    """Hand-written ideas without a label, with the exact messages a model would get."""
    done = {(row["idea_id"], row["dimension"]) for row in rows}
    for idea in written:
        text = f"{idea['title']}. {idea['text']}"[:1000]
        for dimension in idea["dimensions"]:
            if (idea["id"], dimension) in done:
                continue
            found = kb.post("/search", json={"query": text[:500], "k": EVIDENCE})
            found.raise_for_status()
            request: Row = {
                "rubric": rubrics[dimension],
                "idea": text,
                "evidence": [
                    {
                        "evidence_id": h["evidence_id"],
                        "quote": h["quote"][:600],
                        "source": h["source"],
                    }
                    for h in found.json()["results"]
                ],
            }
            if dimension in FEATURE_DIMENSIONS:
                computed = features(idea["id"], text, idea.get("student"))
                request["features"] = computed[dimension]
            messages = scorer.post("/prompt", json=request)
            messages.raise_for_status()
            yield {
                "idea_id": idea["id"],
                "dimension": dimension,
                "checked": False,
                "checked_by": None,
                "labelled_by": None,
                "messages": messages.json(),
            }


def _put(sheet: Any, row: int, column: int, value: object) -> None:
    if isinstance(value, str):
        value = ILLEGAL_CHARACTERS_RE.sub("", value)
    cell = sheet.cell(row=row, column=column, value=value)
    if isinstance(value, str):
        # Fetched text must never be read as a spreadsheet formula
        cell.data_type = "s"
    cell.alignment = Alignment(wrap_text=True, vertical="top")


def export(rows: list[Row], blanks: list[Row], rubrics: dict[str, Any], path: Path) -> int:
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = "Rows"
    yellow = PatternFill("solid", start_color="FFF2CC")
    for column, (name, width, mine) in enumerate(COLUMNS, start=1):
        _put(sheet, 1, column, name)
        cell = sheet.cell(row=1, column=column)
        cell.font = Font(bold=True)
        if mine:
            cell.fill = yellow
        sheet.column_dimensions[get_column_letter(column)].width = width
    everything = ordered(rows, blanks)
    for number, row in enumerate(everything, start=2):
        idea, evidence, features = parse_request(row)
        listed = "\n".join(f"{n}) {quote}" for n, (_, quote) in enumerate(evidence, start=1))
        answer = answer_of(row) if len(row["messages"]) > 2 else {}
        numbers = {evidence_id: n for n, (evidence_id, _) in enumerate(evidence, start=1)}
        cited = ", ".join(str(numbers[i]) for i in answer.get("evidence_ids", []) if i in numbers)
        values: list[object] = [
            key_of(row),
            row["dimension"],
            idea,
            listed,
            features,
            answer.get("score", "declined"),
            cited,
            answer.get("reason", ""),
        ]
        # A row checked earlier shows its checked score, so that nobody does it twice
        values += [answer["score"] if row["checked"] else None, None, None, None]
        for column, value in enumerate(values, start=1):
            _put(sheet, number, column, value)
        for column, (_, _, mine) in enumerate(COLUMNS, start=1):
            if mine:
                sheet.cell(row=number, column=column).fill = yellow
    check = DataValidation(type="decimal", operator="between", formula1="0", formula2="5")
    check.error = "A score is a number from 0 to 5"
    check.showErrorMessage = True
    sheet.add_data_validation(check)
    check.add(f"I2:I{len(everything) + 1}")
    sheet.freeze_panes = "C2"
    sheet.auto_filter.ref = sheet.dimensions

    guide = book.create_sheet("How to score")
    lines = [
        "Fill YOUR SCORE (0-5, higher is better for the student) for every row you check,",
        f"also when you agree with the model. Check at least {MINIMUM} rows.",
        "your evidence: numbers from the evidence column, such as 1, 3. Empty keeps the model's.",
        "your reason: empty keeps the model's. Declined rows need your evidence and your reason.",
        "delete: type x to drop a row. Save the file as .xlsx and close it before importing.",
    ]
    for number, line in enumerate(lines, start=1):
        _put(guide, number, 1, line)
    line_number = len(lines) + 2
    for dimension, rubric in rubrics.items():
        _put(guide, line_number, 1, f"{dimension}: {rubric.get('question', '')}")
        guide.cell(row=line_number, column=1).font = Font(bold=True)
        for level in range(5, -1, -1):
            line_number += 1
            _put(guide, line_number, 1, f"{level}: {rubric['anchors'][level]}")
        line_number += 2
    guide.column_dimensions["A"].width = 120
    path.parent.mkdir(parents=True, exist_ok=True)
    book.save(path)
    return len(everything)


def apply(
    path: Path, rows: list[Row], blanks: list[Row], reviewer: str
) -> tuple[list[Row], list[str], int, int]:
    """Return the new rows, the problems, and how many rows were checked and deleted."""
    sheet = load_workbook(path, read_only=True, data_only=True)["Rows"]
    table = sheet.iter_rows(values_only=True)
    names = [str(name) for name in next(table)]
    known = {key_of(row): row for row in [*blanks, *rows]}
    existing = {key_of(row) for row in rows}
    deleted: set[str] = set()
    problems: list[str] = []
    checked = 0
    for line, values in enumerate(table, start=2):
        entry = dict(zip(names, values, strict=False))
        key = str(entry.get("key") or "")
        if key not in known:
            if key:
                problems.append(f"line {line}: unknown key {key}")
            continue
        if str(entry.get("delete") or "").strip():
            deleted.add(key)
            continue
        if entry.get("YOUR SCORE") in (None, ""):
            continue
        row = known[key]
        old = answer_of(row) if len(row["messages"]) > 2 else {}
        evidence = [evidence_id for evidence_id, _ in parse_request(row)[1]]
        try:
            score = float(str(entry["YOUR SCORE"]))
        except ValueError:
            score = -1.0
        if not 0 <= score <= 5:
            problems.append(f"line {line}: the score is not a number from 0 to 5")
            continue
        cited = list(old.get("evidence_ids", []))
        if str(entry.get("your evidence") or "").strip():
            picked = [int(n) for n in re.findall(r"\d+", str(entry["your evidence"]))]
            if not picked or not all(1 <= n <= len(evidence) for n in picked):
                problems.append(f"line {line}: evidence numbers must be 1 to {len(evidence)}")
                continue
            cited = [evidence[n - 1] for n in dict.fromkeys(picked)]
        reason = str(entry.get("your reason") or "").strip() or old.get("reason", "")
        if not cited or not reason:
            problems.append(f"line {line}: a declined row needs your evidence and your reason")
            continue
        answer = {
            "reason": reason,
            "evidence_ids": cited,
            "score": score,
            "confidence": old.get("confidence", HUMAN_CONFIDENCE),
            "abstain": False,
        }
        unchanged = bool(row["checked"]) and answer == old
        reply = {"role": "assistant", "content": json.dumps(answer, ensure_ascii=False)}
        row["messages"] = [*row["messages"][:2], reply]
        if not unchanged:
            row["checked"], row["checked_by"] = True, reviewer
            checked += 1
        if key not in existing:
            rows.append(row)
            existing.add(key)
    kept = [row for row in rows if key_of(row) not in deleted]
    return kept, problems, checked, len(rows) - len(kept)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["export", "import"])
    parser.add_argument("--out", type=Path, default=Path("data/review.xlsx"), help="spreadsheet")
    parser.add_argument("--file", type=Path, default=Path("data/drafts.jsonl"))
    parser.add_argument("--ideas-file", type=Path, default=Path("hard_ideas.jsonl"))
    parser.add_argument("--rubrics", type=Path, default=Path("../../rubrics"))
    parser.add_argument("--validators", type=Path, default=Path("../../services/validators"))
    parser.add_argument("--no-blanks", action="store_true", help="leave out declined ideas")
    parser.add_argument("--reviewer", default=os.environ.get("USERNAME", ""))
    args = parser.parse_args(argv)
    rows = read_rows(args.file)
    rubrics = load_rubrics(args.rubrics)
    blank_file = args.file.with_suffix(".blank.jsonl")
    if args.command == "export":
        blanks: list[Row] = []
        if not args.no_blanks:
            kb = httpx2.Client(
                base_url=os.environ.get("KB_URL", "http://127.0.0.1:8001"), timeout=60
            )
            scorer = httpx2.Client(
                base_url=os.environ.get("SCORER_URL", "http://127.0.0.1:8002"), timeout=60
            )
            features = validator_features(args.validators)
            written = read_rows(args.ideas_file)
            blanks = list(blank_rows(kb, scorer, rubrics, written, rows, features))
            write_rows(blank_file, blanks)
        if args.out.exists():
            parser.error(f"{args.out} exists: it may hold your scores, move it away first")
        total = export(rows, blanks, rubrics, args.out)
        print(f"{total} rows ({len(blanks)} declined by the model) -> {args.out}")
        return 0
    if not args.reviewer:
        parser.error("--reviewer is required")
    new, problems, checked, deleted = apply(args.out, rows, read_rows(blank_file), args.reviewer)
    if args.file.exists():
        shutil.copy2(args.file, args.file.with_suffix(".before-import.jsonl"))
    write_rows(args.file, new)
    total = sum(row["checked"] for row in new)
    print(f"checked now {checked}, deleted {deleted}, checked in total {total} of {len(new)}")
    for problem in problems:
        print("not imported,", problem)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
