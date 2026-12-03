"""Challenge, what-if, live events, ownership and restarts."""

import json
from typing import Any

import pytest
from tests_support import USER, Client, World, client_for

from src.config import Settings
from src.validate import ValidateFlow

pytestmark = pytest.mark.asyncio


async def challenge(client: Client, dimension: str = "competition") -> Any:
    return await client.http.post(
        "/ideas/idea_1/challenge", json={"user_id": USER, "dimension": dimension}
    )


async def test_challenge_defends_a_backed_claim_and_counts_each_objection_once(
    client: Client, world: World
) -> None:
    await client.start()
    world.objections = [
        {
            "dimension": "competition",
            "claim": "A rival exists",
            "evidence_ids": ["card_a#c1"],
            "severity": "minor",
        }
    ]
    first = (await challenge(client)).json()
    assert first["outcome"] == "defended"
    assert [o["supported"] for o in first["objections"]] == [True]
    assert first["verdict"]["score"] == 79.5
    second = (await challenge(client)).json()
    assert second["verdict"]["score"] == 79.5
    assert len(world.sent("verdict", "/verdict")[-1]["objections"]) == 1
    assert world.ideas["idea_1"]["versions"][0]["verdict"] == second["verdict"]


async def test_challenge_removes_an_unsupported_claim(client: Client, world: World) -> None:
    first = await client.start()
    world.unsupported = {"competition is supported"}
    result = (await challenge(client)).json()
    assert result["outcome"] == "removed"
    assert result["verdict"]["verdict"] == "INSUFFICIENT_EVIDENCE"
    competition = result["verdict"]["scores"][1]
    assert competition["abstained"] is True and competition["evidence_ids"] == []
    run_id = result["verdict"]["run_id"]
    assert run_id != first.view.run_id
    view = (await client.http.get(f"/runs/{run_id}?user_id={USER}")).json()
    assert [c["supported"] for c in view["claims"] if c["dimension"] == "competition"] == [False]
    # The removed claim cannot come back from the cache
    again = await client.start(text=None, idea_id="idea_1")
    assert again.view.cache_hit is True
    assert again.view.verdict is not None
    assert again.view.verdict["verdict"] == "INSUFFICIENT_EVIDENCE"
    assert (await challenge(client)).status_code == 409


async def test_challenge_survives_a_restart(world: World, settings: Settings) -> None:
    async with client_for(world, settings) as client:
        await client.start()
    async with client_for(world, settings) as fresh:
        assert (await challenge(fresh)).status_code == 200


async def test_challenge_is_only_for_the_owner(client: Client, world: World) -> None:
    await client.start()
    response = await client.http.post(
        "/ideas/idea_1/challenge", json={"user_id": "intruder", "dimension": "risk"}
    )
    assert response.status_code == 404


async def test_whatif_previews_then_applies_hours(client: Client, world: World) -> None:
    await client.start()
    body: dict[str, Any] = {
        "user_id": USER,
        "change": {"available_hours": 480},
        "apply": False,
    }
    preview = await client.http.post("/ideas/idea_1/whatif", json=body)
    assert preview.status_code == 200
    assert preview.json()["after"]["verdict"] == "GO"
    assert world.sent("verdict", "/whatif")[0]["change"] == {"available_hours": 480.0}
    assert len(world.ideas["idea_1"]["versions"]) == 1

    applied = await client.http.post("/ideas/idea_1/whatif", json=body | {"apply": True})
    assert applied.status_code == 202
    run = await client.settle(applied.json()["run_id"])
    assert (run.view.status, run.view.version) == ("done", 2)
    # Only the resources changed, so only the agent that reads them ran again
    assert world.count("validators", "/assess/feasibility") == 2
    assert world.count("validators", "/assess/demand") == 1
    assert world.sent("verdict", "/verdict")[-1]["facts"]["available_hours"] == 480
    assert world.turns == ["What-if applied: 480 hours available"]


async def test_whatif_passes_on_a_change_the_engine_refuses(client: Client, world: World) -> None:
    await client.start()
    world.failures["verdict /whatif"] = [422]
    body = {"user_id": USER, "change": {"dimension": "risk", "score": 5}, "apply": False}
    response = await client.http.post("/ideas/idea_1/whatif", json=body)
    assert response.status_code == 422
    assert response.json()["detail"] == "this change cannot be applied: broken"


async def test_whatif_score_change_scores_the_revised_idea(client: Client, world: World) -> None:
    await client.start()
    revised = "Board export for lab teams only, with every comment kept in the printed report."
    body = {
        "user_id": USER,
        "change": {"dimension": "competition", "score": 5, "estimated_hours": 60},
        "apply": True,
        "text": revised,
    }
    applied = await client.http.post("/ideas/idea_1/whatif", json=body)
    run = await client.settle(applied.json()["run_id"])
    assert run.view.status == "done"
    assert world.ideas["idea_1"]["versions"][1]["text"] == revised
    assert world.count("validators", "/assess/demand") == 2
    # The scorers decide what the change is worth; only the stated estimate is taken over
    request = world.sent("verdict", "/verdict")[-1]
    assert request["facts"]["estimated_hours"] == 60
    assert request["scores"][1]["score"] == 4.0


async def test_whatif_score_change_needs_a_revised_idea(client: Client, world: World) -> None:
    await client.start()
    original = world.ideas["idea_1"]["versions"][0]["text"]
    body: dict[str, Any] = {
        "user_id": USER,
        "change": {"dimension": "competition", "score": 5},
        "apply": True,
    }
    for text in (None, original):
        refused = await client.http.post("/ideas/idea_1/whatif", json=body | {"text": text})
        assert refused.status_code == 422, refused.json()
    assert len(world.ideas["idea_1"]["versions"]) == 1


async def test_whatif_estimate_keeps_the_idea_text(client: Client, world: World) -> None:
    await client.start()
    body = {"user_id": USER, "change": {"estimated_hours": 60}, "apply": True}
    applied = await client.http.post("/ideas/idea_1/whatif", json=body)
    await client.settle(applied.json()["run_id"])
    first, second = world.ideas["idea_1"]["versions"]
    assert second["text"] == first["text"]
    assert world.sent("verdict", "/verdict")[-1]["facts"]["estimated_hours"] == 60


async def test_whatif_needs_a_verdict(client: Client, world: World) -> None:
    world.questions = [{"id": "q", "question": "Who is it for?"}]
    await client.start()
    response = await client.http.post(
        "/ideas/idea_1/whatif", json={"user_id": USER, "change": {}, "apply": False}
    )
    assert response.status_code == 409


async def read_events(client: Client, run_id: str, after: int = 0) -> list[dict[str, Any]]:
    response = await client.http.get(f"/runs/{run_id}/events?user_id={USER}&after={after}")
    assert response.headers["content-type"].startswith("text/event-stream")
    return [
        json.loads(line.removeprefix("data: "))
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]


async def test_events_stream_progress_and_resume_after_a_sequence(
    client: Client, world: World
) -> None:
    run = await client.start()
    events = await read_events(client, run.view.run_id)
    assert [e["seq"] for e in events] == list(range(1, len(events) + 1))
    assert events[-1]["type"] == "done"
    assert {"step_started", "step_finished", "tool_call"} <= {e["type"] for e in events}
    assert events[-1]["spent"]["tokens"] == 480
    later = await read_events(client, run.view.run_id, after=events[-3]["seq"])
    assert later == events[-2:]


async def test_runs_are_private(client: Client, world: World) -> None:
    run = await client.start()
    run_id = run.view.run_id
    assert (await client.http.get(f"/runs/{run_id}?user_id=intruder")).status_code == 404
    assert (await client.http.get(f"/runs/{run_id}/events?user_id=intruder")).status_code == 404
    assert (await client.http.get(f"/runs/run_missing?user_id={USER}")).status_code == 404
    approve = await client.http.post(
        f"/runs/{run_id}/approve", json={"user_id": "intruder", "approved": True}
    )
    assert approve.status_code == 404
    assert (await client.http.get(f"/runs/..?user_id={USER}")).status_code in (404, 422)


async def test_a_restart_keeps_finished_runs_and_fails_paused_ones(
    world: World, settings: Settings
) -> None:
    async with client_for(world, settings) as client:
        finished = await client.start()
        world.questions = [{"id": "q", "question": "Who is it for?"}]
        paused = await client.start(text="Another idea about sharing lecture notes online")
        snapshot = dict(world.runs[paused.view.run_id])
    # As if the process had been killed while waiting
    world.runs[paused.view.run_id] = snapshot | {"status": "awaiting_answer"}
    world.runs[paused.view.run_id]["snapshot"]["view"]["status"] = "awaiting_answer"
    async with client_for(world, settings) as fresh:
        kept = await fresh.http.get(f"/runs/{finished.view.run_id}?user_id={USER}")
        assert (kept.json()["status"], kept.json()["verdict"]["verdict"]) == ("done", "GO")
        lost = await fresh.http.get(f"/runs/{paused.view.run_id}?user_id={USER}")
        assert lost.json()["status"] == "failed"
        assert "restarted" in lost.json()["error"]
        events = await read_events(fresh, paused.view.run_id)
        assert events[-1]["type"] == "failed"


async def test_internal_errors_stay_internal(
    client: Client, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(_: ValidateFlow) -> None:
        raise RuntimeError("password=hunter2")

    monkeypatch.setattr(ValidateFlow, "_scoring", broken)
    run = await client.start()
    assert run.view.status == "failed"
    assert run.view.error == "The run failed because of an internal error."
    view = await client.http.get(f"/runs/{run.view.run_id}?user_id={USER}")
    assert "hunter2" not in view.text
    assert "hunter2" not in str(world.runs[run.view.run_id])
