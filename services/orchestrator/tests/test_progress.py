"""Calls reported while a step runs are shown at once and charged only once."""

import pytest
from tests_support import USER, Client, World

pytestmark = pytest.mark.asyncio


async def test_a_reported_call_is_not_shown_or_charged_twice(client: Client, world: World) -> None:
    plain = (await client.start()).view.spent.tokens
    manager = client.app.state.manager
    inner = world._validators

    def reporting(request, parts, body):  # type: ignore[no-untyped-def]
        response = inner(request, parts, body)
        if parts and parts[0] == "assess":
            for call in response.json()["calls"]:
                tokens = call.get("tokens_in", 0) + call.get("tokens_out", 0)
                manager.progress(body["run_id"], call["agent"], call["tool"], tokens)
        return response

    world._validators = reporting  # type: ignore[method-assign]
    run = await client.start(text="Another board export tool that keeps comments for teams")
    assert run.view.spent.tokens == plain
    scored = [e for e in run.events if e.type == "tool_call" and e.message == "score"]
    assert len(scored) == 4
    answer = await client.http.post(
        f"/runs/{run.view.run_id}/progress", json={"agent": "a", "tool": "t", "tokens": 5}
    )
    # A finished run is no longer changed
    assert answer.status_code == 204 and run.view.spent.tokens == plain
    assert run.user_id == USER
