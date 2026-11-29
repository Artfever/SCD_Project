from pathlib import Path

import pytest
from tests_support import USER, Client, World, client_for, settings_for

from src.discover import TRANSITIONS, State, pick_niches
from src.machine import TransitionError, drive
from src.records import Gap, Niche, Profile

pytestmark = pytest.mark.asyncio


async def discover(client: Client, count: int = 2) -> str:
    response = await client.http.post(
        "/runs", json={"kind": "discover", "user_id": USER, "count": count}
    )
    assert response.status_code == 202, response.text
    run_id: str = response.json()["run_id"]
    await client.settle(run_id)
    return run_id


async def test_debate_drops_defeated_ideas_and_stops_after_three_rounds(
    client: Client, world: World
) -> None:
    world.ideate_rounds = [["Good A", "Bad B"], ["Bad C"], ["Bad D"], ["Good E"]]
    world.fatal_titles = {"Bad B", "Bad C", "Bad D"}
    run = client.run(await discover(client))
    assert run.view.status == "done"
    assert [b["round"] for b in world.sent("ideation", "/ideate")] == [1, 2, 3]
    assert [d.title for d in run.view.dropped] == ["Bad B", "Bad C", "Bad D"]
    assert run.view.dropped[0].evidence_ids == ["card_a#c1"]
    assert [i.title for i in run.view.ideas] == ["Good A"]
    idea = run.view.ideas[0]
    assert idea.gap_evidence_ids == ["card_a#c1"]
    assert idea.verdict is not None and idea.verdict["verdict"] == "GO"
    assert world.ideas[idea.idea_id]["source"] == "generated"
    assert [e.type for e in run.events].count("idea_dropped") == 3
    # Later rounds ask only for what is still missing and never repeat a title
    assert world.sent("ideation", "/ideate")[1]["count"] == 1
    assert world.sent("ideation", "/ideate")[1]["exclude_titles"] == ["bad b", "good a"]
    assert idea.verdict["run_id"] in run.view.run_id
    assert f"{idea.idea_id}:1" in run.verdicts


async def test_enough_survivors_end_the_debate_early(client: Client, world: World) -> None:
    world.ideate_rounds = [["Good A", "Good B"], ["Good C"]]
    run = client.run(await discover(client))
    assert len(world.sent("ideation", "/ideate")) == 1
    assert [i.title for i in run.view.ideas] == ["Good A", "Good B"]
    # Discover never stops to ask questions or to offer a deeper search
    assert world.count("validators", "/intake") == 0


async def test_an_unsupported_objection_does_not_defeat_an_idea(
    client: Client, world: World
) -> None:
    world.ideate_rounds = [["Bad B"]]
    world.fatal_titles = {"Bad B"}
    world.unsupported = {"Bad B already exists"}
    run = client.run(await discover(client, count=1))
    assert run.view.dropped == []
    assert [i.title for i in run.view.ideas] == ["Bad B"]


async def test_declined_budget_keeps_completed_ideas(world: World, tmp_path: Path) -> None:
    world.ideate_rounds = [["Good A", "Good B"]]
    # Enough for the debate and one validation
    async with client_for(world, settings_for(tmp_path, run={"max_steps": 18})) as client:
        run_id = await discover(client)
        run = client.run(run_id)
        assert run.view.status == "awaiting_approval"
        await client.http.post(f"/runs/{run_id}/approve", json={"user_id": USER, "approved": False})
        run = await client.settle(run_id)
        assert run.view.status == "done"
        assert [i.title for i in run.view.ideas] == ["Good A"]
        assert run.view.error == "Stopped at the budget: 1 of 2 ideas were validated."


async def test_no_matching_niche_is_explained(client: Client, world: World) -> None:
    response = await client.http.post(
        "/runs", json={"kind": "discover", "user_id": USER, "niche": "gardening"}
    )
    run = await client.settle(response.json()["run_id"])
    assert run.view.status == "failed"
    assert run.view.error == "No niche with a known gap matching 'gardening' was found."


async def test_niche_choice_prefers_the_profile_then_rising() -> None:
    profile = Profile(
        user_id="u",
        hours_per_week=5,
        weeks_available=4,
        team_size=1,
        compute="laptop",
        goal="startup",
        interests=["health"],
    )
    niches = [
        Niche(id="a", name="finance", status="rising", trend_slope=0.9),
        Niche(id="b", name="health apps", status="flat"),
        Niche(id="c", name="games", status="saturated"),
        Niche(id="d", name="no gaps", status="rising"),
    ]
    gaps = [Gap(id=f"g{n}", niche_id=n, score=0.1) for n in ("a", "b", "c")]
    chosen, found = pick_niches(niches, gaps, profile, None)
    assert [n.id for n in chosen] == ["b", "a", "c"]
    assert len(found) == 3
    assert [n.id for n in pick_niches(niches, gaps, profile, "Finance")[0]] == ["a"]


async def test_the_state_machine_refuses_a_move_that_skips_the_critic() -> None:
    async def skip() -> State:
        return State.VALIDATE

    with pytest.raises(TransitionError):
        await drive(State.SKEPTIC, State.DONE, {State.SKEPTIC: skip}, TRANSITIONS, lambda _: None)
