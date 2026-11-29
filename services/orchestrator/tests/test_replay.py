import json
from pathlib import Path
from typing import Any

import pytest
from tests_support import USER, Client, World

from src.config import Settings
from src.replay import ReplayError, read_records, replay

pytestmark = pytest.mark.asyncio


async def recorded_run(client: Client, world: World) -> list[dict[str, Any]]:
    """A run with a question, a retry, a declined approval and a backed objection."""
    world.evidence = world.evidence[:2]
    world.questions = [{"id": "mobile", "question": "Does it need an app?"}]
    world.failures["validators /assess/demand"] = ["timeout"]
    world.objections = [
        {
            "dimension": "competition",
            "claim": "A rival exists",
            "evidence_ids": ["card_a#c1"],
            "severity": "minor",
        }
    ]
    run = await client.start()
    run_id = run.view.run_id
    await client.http.post(
        f"/runs/{run_id}/answer", json={"user_id": USER, "answers": {"mobile": "no"}}
    )
    await client.settle(run_id)
    await client.http.post(f"/runs/{run_id}/approve", json={"user_id": USER, "approved": False})
    await client.settle(run_id)
    assert run.view.status == "done"
    return world.traces


async def test_replay_reproduces_the_verdict_without_any_service(
    client: Client, world: World, settings: Settings
) -> None:
    records = await recorded_run(client, world)
    calls = len(world.calls)
    report = await replay(records, settings)
    assert report.matches, report
    assert report.diverged == []
    assert report.actual[0]["verdict"] == "GO"
    assert report.actual == report.expected
    assert len(world.calls) == calls


async def test_replay_notices_when_the_verdict_inputs_change(
    client: Client, world: World, settings: Settings
) -> None:
    records = await recorded_run(client, world)
    for record in records:
        if record["tool"] == "http:POST verdict/verdict":
            record["input"] = record["input"].replace("portfolio", "startup")
    report = await replay(records, settings)
    assert not report.matches
    assert report.diverged == ["POST verdict/verdict"]


async def test_replay_of_a_discover_run(client: Client, world: World, settings: Settings) -> None:
    world.ideate_rounds = [["Good A", "Bad B"]]
    world.fatal_titles = {"Bad B"}
    response = await client.http.post(
        "/runs", json={"kind": "discover", "user_id": USER, "count": 1}
    )
    await client.settle(response.json()["run_id"])
    report = await replay(world.traces, settings)
    assert report.matches and report.diverged == []


async def test_replay_needs_a_finished_run(settings: Settings) -> None:
    with pytest.raises(ReplayError):
        await replay([], settings)


async def test_trace_files_in_both_forms_are_read(
    client: Client, world: World, tmp_path: Path
) -> None:
    run = await client.start()
    run_id = run.view.run_id
    document = tmp_path / "trace.json"
    document.write_text(json.dumps({"run_id": run_id, "records": world.traces}), "utf-8")
    lines = tmp_path / "trace.jsonl"
    lines.write_text("".join(json.dumps(r) + "\n" for r in world.traces), "utf-8")
    assert read_records(run_id, document, "") == world.traces
    assert read_records(run_id, lines, "") == world.traces
