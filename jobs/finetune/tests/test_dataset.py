import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx2

from src.dataset import (
    DIMENSIONS,
    draft,
    load_rubrics,
    main,
    read_rows,
    report,
    review,
    split,
    validator_features,
)

RUBRICS = Path(__file__).resolve().parents[3] / "rubrics"
VALIDATORS = RUBRICS.parent / "services" / "validators"


def fake_services() -> tuple[httpx2.Client, httpx2.Client]:
    def kb(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/search":
            hits = [
                {"card_id": f"card_{n}", "evidence_id": f"card_{n}#c0", "quote": "q", "source": "s"}
                for n in range(8)
            ]
            return httpx2.Response(200, json={"results": hits})
        return httpx2.Response(200, json={"name": request.url.path[-6:], "summary": "does a"})

    def scorer(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        if request.url.path == "/prompt":
            evidence = " ".join(f"[{e['evidence_id']}] {e['quote']}" for e in body["evidence"])
            messages = [
                {"role": "system", "content": "rubric"},
                {"role": "user", "content": f"IDEA: {body['idea']} EVIDENCE: {evidence}"},
            ]
            return httpx2.Response(200, json=messages)
        abstained = body["rubric"]["dimension"] == "risk"
        return httpx2.Response(
            200,
            json={
                "score": None if abstained else 3,
                "confidence": 0.5,
                "evidence_ids": [body["evidence"][0]["evidence_id"]],
                "reason": "r",
                "model": "drafter",
                "abstained": abstained,
            },
        )

    return (
        httpx2.Client(base_url="http://kb", transport=httpx2.MockTransport(kb)),
        httpx2.Client(base_url="http://scorer", transport=httpx2.MockTransport(scorer)),
    )


def drafted(path: Path) -> list[dict[str, Any]]:
    draft(*fake_services(), load_rubrics(RUBRICS), path, 5, {"card_0"})
    return read_rows(path)


def test_draft_builds_chat_rows_and_can_resume(tmp_path: Path) -> None:
    path = tmp_path / "d.jsonl"
    rows = drafted(path)
    assert len(rows) == 5 * (len(DIMENSIONS) - 1)
    assert "card_0" not in {row["idea_id"] for row in rows}
    assert [m["role"] for m in rows[0]["messages"]] == ["system", "user", "assistant"]
    own = f"[{rows[0]['idea_id']}#c0]"
    assert own not in rows[0]["messages"][1]["content"]
    assert len(drafted(path)) == len(rows)


def test_review_corrects_deletes_and_quits(tmp_path: Path) -> None:
    path = tmp_path / "d.jsonl"
    total = len(drafted(path))
    replies: Iterator[str] = iter(["", "9", "4", "better reason", "d", "q"])
    assert review(path, "me", lambda _: next(replies)) == 2
    rows = read_rows(path)
    assert len(rows) == total - 1
    checked = [row for row in rows if row["checked"]]
    assert {row["checked_by"] for row in checked} == {"me"}
    answers = [json.loads(row["messages"][2]["content"]) for row in checked]
    assert {(a["score"], a["reason"]) for a in answers} == {(3, "r"), (4.0, "better reason")}
    # A different dimension is offered each time
    assert len({row["dimension"] for row in checked}) == 2


def test_split_keeps_each_idea_on_one_side(tmp_path: Path) -> None:
    rows = drafted(tmp_path / "d.jsonl")
    for row in rows:
        row["checked"] = row["idea_id"] == rows[0]["idea_id"] or row["dimension"] == "learning"
    train, test = split(rows)
    assert test and train
    assert not {r["idea_id"] for r in train} & {r["idea_id"] for r in test}
    assert all(row["checked"] for row in test)
    assert split([row | {"checked": False} for row in rows])[1] == []


def test_report_says_what_is_missing(tmp_path: Path) -> None:
    problems = report(drafted(tmp_path / "d.jsonl"))
    assert any("need 300" in p for p in problems)
    assert any("risk" in p for p in problems)
    assert main(["report", "--file", str(tmp_path / "d.jsonl")]) == 1
    assert main(["split", "--input", str(tmp_path / "d.jsonl"), "--out", str(tmp_path / "o")]) == 0


def test_drafting_is_paced_and_stops_when_the_model_keeps_failing(tmp_path: Path) -> None:
    kb, _ = fake_services()
    asked: list[str] = []
    slept: list[float] = []

    def broken(request: httpx2.Request) -> httpx2.Response:
        asked.append(request.url.path)
        return httpx2.Response(502)

    scorer = httpx2.Client(base_url="http://scorer", transport=httpx2.MockTransport(broken))
    rubrics = load_rubrics(RUBRICS)
    result = draft(kb, scorer, rubrics, tmp_path / "d.jsonl", 5, set(), 4.0, slept.append)
    assert (result["failed"], result["stopped"]) == (8, 1)
    assert len(asked) == 8
    assert slept == [4.0] * 7


def test_features_come_from_the_validators_and_vary_by_student() -> None:
    features = validator_features(VALIDATORS)
    first = features("card_1", "Lecture flashcards. A web app with a database and user accounts")
    assert first["feasibility"]["estimated_hours"] > 0
    assert {"wanted_skill_overlap", "new_skills", "demonstrable_output"} <= set(first["learning"])
    hours = {
        features(f"card_{n}", "A web app")["feasibility"]["available_hours"] for n in range(12)
    }
    assert len(hours) > 1


def test_only_student_rubrics_get_features_and_abstentions_are_remembered(tmp_path: Path) -> None:
    kb, scorer = fake_services()
    asked: list[dict[str, Any]] = []
    scorer.event_hooks = {"request": [lambda r: asked.append(json.loads(r.content))]}
    path = tmp_path / "d.jsonl"
    rubrics = load_rubrics(RUBRICS)

    def features(idea: str, text: str, student: int | None = None) -> dict[str, Any]:
        return {
            "feasibility": {"estimated_hours": 1},
            "learning": {"new_skills": []},
            "risk": {"personal_data": False},
        }

    draft(kb, scorer, rubrics, path, 2, set(), features=features)
    sent = {r["rubric"]["dimension"]: r.get("features") for r in asked}
    assert sent["feasibility"] == {"estimated_hours": 1}
    assert sent["competition"] is None
    assert sent["risk"] == {"personal_data": False}
    asked.clear()
    again = draft(kb, scorer, rubrics, path, 2, set(), features=features)
    assert (again["drafted"], again["skipped"], asked) == (0, 0, [])


HARD = RUBRICS.parent / "jobs" / "finetune" / "hard_ideas.jsonl"


def test_hard_ideas_are_drafted_first_for_their_own_rubrics(tmp_path: Path) -> None:
    kb, scorer = fake_services()
    asked: list[dict[str, Any]] = []
    scorer.event_hooks = {"request": [lambda r: asked.append(json.loads(r.content))]}
    written = [json.loads(line) for line in HARD.read_text("utf-8").splitlines()]
    features = validator_features(VALIDATORS)
    path = tmp_path / "d.jsonl"
    draft(
        kb, scorer, load_rubrics(RUBRICS), path, 0, set(), features=features, written=written[-2:]
    )
    scored = [r for r in asked if "rubric" in r]
    assert {r["rubric"]["dimension"] for r in scored} == {"feasibility"}
    assert all(r["features"]["estimated_hours"] > r["features"]["available_hours"] for r in scored)
    assert {row["idea_id"] for row in read_rows(path)} == {idea["id"] for idea in written[-2:]}


def test_hard_ideas_trigger_the_production_rules_and_are_not_in_the_labelled_set() -> None:
    written = [json.loads(line) for line in HARD.read_text("utf-8").splitlines()]
    assert len({idea["id"] for idea in written}) == len(written) >= 20
    features = validator_features(VALIDATORS)
    flagged = oversized = 0
    for idea in written:
        text = f"{idea['title']}. {idea['text']}"
        result = features(idea["id"], text, idea.get("student"))
        if idea["dimensions"] == ["risk"]:
            flagged += any(result["risk"].values())
        else:
            hours = result["feasibility"]
            oversized += hours["estimated_hours"] > hours["available_hours"]
    assert flagged >= 8
    assert oversized == 10
    labelled = (RUBRICS.parent / "eval" / "labelled" / "ideas.jsonl").read_text("utf-8").lower()
    assert not [idea["title"] for idea in written if idea["title"].lower() in labelled]
