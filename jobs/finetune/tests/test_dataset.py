import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx2
from tests.stand_in import stand_in

from src.dataset import (
    DIMENSIONS,
    PROFILES,
    draft,
    load_rubrics,
    main,
    read_rows,
    report,
    review,
    split,
)
from src.production import split_idea

RUBRICS = Path(__file__).resolve().parents[3] / "rubrics"


def fake_assess(jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Five pieces of evidence per dimension; the idea's own card is left out."""
    results = []
    for job in jobs:
        evidence = [
            {"evidence_id": f"card_{n}#c0", "card_id": f"card_{n}", "quote": "q", "source": "s"}
            for n in range(6)
            if f"card_{n}" != job["exclude"]
        ][:5]
        results.append({d: {"evidence": evidence, "features": {"about": d}} for d in DIMENSIONS})
    return results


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
    kb, scorer = fake_services()
    draft(kb, scorer, fake_assess, load_rubrics(RUBRICS), path, 5, {"card_0"})
    return read_rows(path)


def test_draft_builds_chat_rows_and_can_resume(tmp_path: Path) -> None:
    path = tmp_path / "d.jsonl"
    rows = drafted(path)
    assert len(rows) == 5 * len(DIMENSIONS)
    assert "card_0" not in {row["idea_id"] for row in rows}
    assert [m["role"] for m in rows[0]["messages"]] == ["system", "user", "assistant"]
    own = f"[{rows[0]['idea_id']}#c0]"
    assert own not in rows[0]["messages"][1]["content"]
    assert len(drafted(path)) == len(rows)
    declined = [row for row in rows if row["dimension"] == "risk"]
    answer = json.loads(declined[0]["messages"][2]["content"])
    assert (answer["abstain"], answer["evidence_ids"], answer["score"]) == (True, [], 0)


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
    result = draft(
        kb, scorer, fake_assess, rubrics, tmp_path / "d.jsonl", 5, set(), 4.0, slept.append
    )
    assert (result["failed"], result["stopped"]) == (8, 1)
    assert len(asked) == 8
    assert slept == [4.0] * 7


def test_requests_carry_what_the_validators_would_send(tmp_path: Path) -> None:
    kb, scorer = fake_services()
    asked: list[dict[str, Any]] = []
    scorer.event_hooks = {"request": [lambda r: asked.append(json.loads(r.content))]}

    def nothing_found(jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        seen = fake_assess(jobs)
        seen[0]["demand_pain"]["evidence"] = []
        return seen

    path = tmp_path / "d.jsonl"
    rubrics = load_rubrics(RUBRICS)
    result = draft(kb, scorer, nothing_found, rubrics, path, 1, set())
    sent = {r["rubric"]["dimension"]: r["features"] for r in asked if "rubric" in r}
    assert sent["competition"] == {"about": "competition"}
    assert "demand_pain" not in sent
    assert (result["no_evidence"], result["abstained"], result["drafted"]) == (1, 1, 5)


def test_validators_choose_evidence_and_compute_every_feature() -> None:
    with stand_in() as (_, assess):
        idea = split_idea("Lecture flashcards app. Students make flashcards from lecture notes")
        profile = {
            "user_id": "s",
            "skills": ["python"],
            "hours_per_week": 5,
            "weeks_available": 8,
            "team_size": 1,
            "compute": "laptop",
            "goal": "portfolio",
            "interests": ["education"],
            "version": 1,
        }
        seen = assess([{"idea": idea, "profile": profile, "exclude": "card_0"}])[0]
    assert set(seen) == set(DIMENSIONS)
    assert "n_sources" in seen["demand_pain"]["features"]
    assert "n_direct_competitors" in seen["competition"]["features"]
    assert "feature_overlap" in seen["differentiation"]["features"]
    assert seen["feasibility"]["features"]["available_hours"] == 40
    cards = {e["card_id"] for e in seen["demand_pain"]["evidence"]}
    assert cards and "card_0" not in cards


HARD = RUBRICS.parent / "jobs" / "finetune" / "hard_ideas.jsonl"


def test_hard_ideas_trigger_the_production_rules_and_are_not_in_the_labelled_set() -> None:
    written = [json.loads(line) for line in HARD.read_text("utf-8").splitlines()]
    assert len({idea["id"] for idea in written}) == len(written) >= 20
    jobs = [
        {
            "idea": split_idea(f"{idea['title']}. {idea['text']}"),
            "profile": PROFILES[idea.get("student", 0)],
        }
        for idea in written
    ]
    with stand_in() as (_, assess):
        results = assess(jobs)
    flagged = oversized = 0
    for idea, seen in zip(written, results, strict=True):
        if idea["dimensions"] == ["risk"]:
            flagged += any(seen["risk"]["features"].values())
        else:
            hours = seen["feasibility"]["features"]
            oversized += hours["estimated_hours"] > hours["available_hours"]
    assert flagged >= 8
    assert oversized == 10
    labelled = (RUBRICS.parent / "eval" / "labelled" / "ideas.jsonl").read_text("utf-8").lower()
    assert not [idea["title"] for idea in written if idea["title"].lower() in labelled]
