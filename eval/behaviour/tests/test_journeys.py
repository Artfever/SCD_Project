"""What the user can do (Project section 2, U1 to U10), through the public API only."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import jsonschema
from stack import PROFILE, ROOT, Stack, Student
from test_behaviour import DIMENSIONS, cited_ids_are_real

VERDICT_SCHEMA = json.loads((ROOT / "contracts" / "verdict.schema.json").read_text("utf-8"))
TITLE = "Comment preserving board export"
TEXT = (
    "Students lose comments when they export a project board. Export every board with all "
    "comments and attachments into one readable report."
)


def run_command(folder: str, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", *arguments],
        cwd=ROOT / folder,
        env=os.environ | {"CONFIG_DIR": str(ROOT / "config")},
        capture_output=True,
        text=True,
        timeout=180,
    )


def test_validate_challenge_what_if_history_and_compare(stack: Stack) -> None:
    student = Student(stack)
    view = student.validate(TITLE, TEXT)
    assert view["status"] == "done", view
    verdict = view["verdict"]
    jsonschema.validate(verdict, VERDICT_SCHEMA)
    assert verdict["verdict"] in ("GO", "PIVOT"), verdict
    assert {score["dimension"] for score in verdict["scores"]} == DIMENSIONS
    assert cited_ids_are_real(verdict)
    assert verdict["sensitivity"]["runs"] == 14
    assert view["spent"]["steps"] > 0

    # The live stream replays every step and ends
    events = student.http.get(f"/runs/{view['run_id']}/events").text
    assert '"done"' in events and '"step_started"' in events

    # Every step is traced under the run id
    records = student.get(f"/runs/{view['run_id']}/trace")["records"]
    agents = {record["agent"] for record in records}
    assert {"demand_scorer", "market_scorer", "risk_scorer"} <= agents

    # Press Challenge on a claim
    idea = view["idea_id"]
    challenged = student.post(f"/ideas/{idea}/challenge", {"dimension": "demand_pain"})
    assert challenged["outcome"] in ("defended", "removed")
    jsonschema.validate(challenged["verdict"], VERDICT_SCHEMA)

    # Preview a change, then apply it as version 2
    change = {"available_hours": 10}
    preview = student.post(f"/ideas/{idea}/whatif", {"change": change, "apply": False})
    assert preview["after"]["verdict"] == "NO-GO", preview["after"]
    assert preview["after"]["gates"]["feasibility"] == "fail"
    started = student.post(f"/ideas/{idea}/whatif", {"change": change, "apply": True})
    second = student.finish(started["run_id"])
    assert (second["status"], second["version"]) == ("done", 2), second
    assert second["verdict"]["verdict"] == "NO-GO"

    versions = student.get(f"/ideas/{idea}/versions")["versions"]
    assert [v["version"] for v in versions] == [1, 2]
    assert all(v["verdict"] for v in versions)

    other = student.validate(
        "Board report exporter for student teams",
        "Student teams want every comment of their board in the export report they hand in.",
    )
    compared = student.get(f"/compare?ids={idea},{other['idea_id']}")
    assert [item["id"] for item in compared] == [idea, other["idea_id"]]


def test_short_titles_niches_and_answers_are_accepted(stack: Stack) -> None:
    student = Student(stack)
    student.post("/discover", {"niche": "export", "count": 1}, status=202)
    started = student.post("/validate", {"title": "Planner", "text": "A simple planner."})
    view = student.get(f"/runs/{started['run_id']}")
    for _ in range(100):
        if view["status"] != "running":
            break
        time.sleep(0.2)
        view = student.get(f"/runs/{started['run_id']}")
    assert view["status"] == "awaiting_answer", view
    answers = {question["id"]: "no" for question in view["questions"]}
    student.post(f"/runs/{started['run_id']}/answer", {"answers": answers}, status=200)


def test_a_second_identical_run_is_served_from_the_cache(stack: Stack) -> None:
    student = Student(stack)
    text = (
        "Export a board with every comment into a printable report, because students find "
        "copying comments out of a board tedious."
    )
    first = student.validate("Printable board report", text)
    again = student.post(
        "/validate", {"title": "Printable board report", "text": text, "idea_id": first["idea_id"]}
    )
    second = student.finish(again["run_id"])
    assert (first["cache_hit"], second["cache_hit"]) == (False, True), second
    assert second["verdict"]["score"] == first["verdict"]["score"]


def test_a_changed_profile_changes_the_answer(stack: Stack) -> None:
    student = Student(stack)
    text = "Export every board comment into a report, since students lose comments on export."
    before = student.validate("Board comment report", text)
    student.put("/profile", PROFILE | {"hours_per_week": 1, "weeks_available": 2, "team_size": 1})
    after = student.validate("Board comment report", text)
    assert before["verdict"]["gates"]["feasibility"] == "pass"
    assert after["verdict"]["gates"]["feasibility"] == "fail"
    assert after["cache_hit"] is False


def test_discover_ranks_ideas_that_cite_their_gap(stack: Stack) -> None:
    student = Student(stack)
    started = student.post("/discover", {"count": 2})
    view = student.finish(started["run_id"])
    assert view["status"] == "done", view
    assert view["ideas"] or view["dropped"], view
    for idea in view["ideas"]:
        assert idea["gap_evidence_ids"]
        jsonschema.validate(idea["verdict"], VERDICT_SCHEMA)
    for dropped in view["dropped"]:
        assert dropped["evidence_ids"]


def test_another_student_sees_nothing(stack: Stack) -> None:
    owner, stranger = Student(stack), Student(stack)
    view = owner.validate(TITLE + " archive", TEXT)
    stranger.get(f"/runs/{view['run_id']}", status=404)
    stranger.get(f"/runs/{view['run_id']}/trace", status=404)
    stranger.get(f"/ideas/{view['idea_id']}/versions", status=404)
    stranger.post(f"/ideas/{view['idea_id']}/challenge", {"dimension": "risk"}, status=404)
    assert stranger.get("/ideas") == []


def test_a_stored_run_replays_to_the_same_verdict(stack: Stack) -> None:
    student = Student(stack)
    view = student.validate(
        "Replayable board export",
        "Export a project board with comments to a report so that students can replay history.",
    )
    assert view["status"] == "done", view
    result = run_command(
        "services/orchestrator",
        "src.replay",
        view["run_id"],
        "--agentops",
        stack.urls["agentops"],
        "--config-dir",
        str(ROOT / "config"),
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(result.stdout)["matches"] is True


def test_the_evaluation_harness_runs_against_the_gateway(stack: Stack, tmp_path: Path) -> None:
    item: dict[str, Any] = {
        "id": "idea_e2e_01",
        "title": "Board export for evaluation",
        "text": TEXT,
        "profile": PROFILE,
        "case_type": "clear_go",
        "drafted_by": "test",
        "answers": {"*": "Students who hand in project work"},
        "labels": {"Artfever": "GO", "TahaSohail-Goat": "GO"},
        "human_verdict": "GO",
    }
    (tmp_path / "ideas.jsonl").write_text(json.dumps(item) + "\n", "utf-8")
    results = tmp_path / "results"
    result = run_command(
        "jobs/evaluation",
        "src.harness",
        "--gateway",
        stack.urls["gateway"],
        "--labelled",
        str(tmp_path),
        "--results",
        str(results),
        "--config",
        str(ROOT / "config"),
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert not [line for line in result.stdout.splitlines() if line.startswith("FAIL ")], (
        result.stdout
    )
    # The recorded decision can be fed straight into the tuning tool of M11
    tuned = run_command(
        "services/verdict",
        "src.tune",
        "--requests",
        str(results / "requests.jsonl"),
        "--config",
        str(ROOT / "config" / "verdict.yaml"),
    )
    assert tuned.returncode == 0, tuned.stdout + tuned.stderr
    assert "## After" in tuned.stdout
