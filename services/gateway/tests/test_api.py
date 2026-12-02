import json
from typing import Any

import httpx2
import pytest
from fakes import Backends, gateway, login, stream

IDEA = "Export boards without losing the comments"
PROFILE: dict[str, Any] = {
    "skills": ["python"],
    "hours_per_week": 10,
    "weeks_available": 12,
    "team_size": 2,
    "compute": "laptop",
    "goal": "portfolio",
    "interests": [],
}


def accepted(run_id: str = "run_1") -> httpx2.Response:
    return httpx2.Response(202, json={"run_id": run_id})


def sent(request: httpx2.Request) -> Any:
    return json.loads(request.content)


def test_validate_forwards_the_screened_text_and_the_user_of_the_token() -> None:
    backends = Backends()
    backends.answers["POST critic/input"] = lambda request: httpx2.Response(
        200, json={"allowed": True, "text": f"clean: {sent(request)['text']}", "reasons": []}
    )
    backends.answers["POST orchestrator/runs"] = accepted()
    client = gateway(backends)
    response = client.post(
        "/validate", json={"text": IDEA, "title": "Export"}, headers=login(client)
    )
    assert (response.status_code, response.json()) == (202, {"run_id": "run_1"})
    assert sent(backends.asked("orchestrator")[0]) == {
        "kind": "validate",
        "text": f"clean: {IDEA}",
        "title": "clean: Export",
        "user_id": "u_1",
    }


def test_a_client_cannot_choose_the_user() -> None:
    backends = Backends()
    client = gateway(backends)
    headers = login(client)
    for path, body in (
        ("/validate", {"text": IDEA, "user_id": "u_2"}),
        ("/discover", {"user_id": "u_2"}),
        ("/runs/run_1/approve", {"approved": True, "user_id": "u_2"}),
    ):
        assert client.post(path, json=body, headers=headers).status_code == 422, path
    spoofed = client.put("/profile", json=PROFILE | {"user_id": "u_2"}, headers=headers)
    assert spoofed.status_code == 422
    assert backends.asked("orchestrator") == []


def test_the_input_rail_rejects_with_reasons() -> None:
    backends = Backends()
    backends.answers["POST critic/input"] = httpx2.Response(
        200, json={"allowed": False, "text": "", "reasons": ["prompt injection"]}
    )
    client = gateway(backends)
    response = client.post("/validate", json={"text": IDEA}, headers=login(client))
    assert response.status_code == 422
    assert response.json() == {"detail": "input rejected: prompt injection"}
    assert backends.asked("orchestrator") == []
    assert "gateway_input_rejected_total 1" in client.get("/metrics").text


@pytest.mark.parametrize(
    "critic",
    [
        httpx2.ConnectError("down"),
        httpx2.Response(500),
        httpx2.Response(200, json={"allowed": "yes", "text": ""}),
        httpx2.Response(200, content=b"not json"),
    ],
)
def test_the_input_rail_fails_closed(critic: Any) -> None:
    backends = Backends()
    backends.answers["POST critic/input"] = critic
    client = gateway(backends)
    headers = login(client)
    for path, body in (
        ("/validate", {"text": IDEA}),
        ("/discover", {"niche": "education"}),
        ("/ideas/idea_1/whatif", {"change": {}, "apply": True, "text": IDEA}),
        ("/runs/run_1/answer", {"answers": {"users": "students"}}),
    ):
        assert client.post(path, json=body, headers=headers).status_code == 503, path
    assert backends.asked("orchestrator") == []


def test_run_actions_are_forwarded() -> None:
    backends = Backends()
    backends.answers |= {
        "POST orchestrator/runs": accepted(),
        "POST orchestrator/runs/run_1/answer": httpx2.Response(200, json={"status": "running"}),
        "POST orchestrator/runs/run_1/approve": httpx2.Response(
            409, json={"detail": "not waiting"}
        ),
        "POST orchestrator/ideas/idea_1/challenge": httpx2.Response(
            200, json={"outcome": "defended"}
        ),
        "POST orchestrator/ideas/idea_1/whatif": accepted("run_2"),
    }
    client = gateway(backends)
    headers = login(client)

    assert client.post("/discover", json={"count": 3}, headers=headers).status_code == 202
    answered = client.post(
        "/runs/run_1/answer", json={"answers": {"users": " students "}}, headers=headers
    )
    assert answered.json() == {"status": "running"}
    refused = client.post("/runs/run_1/approve", json={"approved": True}, headers=headers)
    assert (refused.status_code, refused.json()) == (409, {"detail": "not waiting"})
    challenged = client.post("/ideas/idea_1/challenge", json={"dimension": "risk"}, headers=headers)
    assert challenged.json() == {"outcome": "defended"}
    change = {"dimension": "competition", "score": 3}
    applied = client.post(
        "/ideas/idea_1/whatif", json={"change": change, "apply": True}, headers=headers
    )
    assert (applied.status_code, applied.json()) == (202, {"run_id": "run_2"})

    assert [sent(request) for request in backends.asked("orchestrator")] == [
        {"kind": "discover", "count": 3, "user_id": "u_1"},
        {"user_id": "u_1", "answers": {"users": "students"}},
        {"user_id": "u_1", "approved": True},
        {"dimension": "risk", "user_id": "u_1"},
        {"change": {"dimension": "competition", "score": 3.0}, "apply": True, "user_id": "u_1"},
    ]


def test_missing_profile_is_passed_through() -> None:
    backends = Backends()
    backends.answers["POST orchestrator/runs"] = httpx2.Response(
        400, json={"detail": "profile required"}
    )
    client = gateway(backends)
    response = client.post("/validate", json={"text": IDEA}, headers=login(client))
    assert (response.status_code, response.json()) == (400, {"detail": "profile required"})


@pytest.mark.parametrize("failure", [httpx2.Response(500, text="stack"), httpx2.ReadTimeout("x")])
def test_upstream_failures_become_502_without_details(failure: Any) -> None:
    backends = Backends()
    backends.answers["GET profile/users/u_1/profile"] = failure
    client = gateway(backends)
    response = client.get("/profile", headers=login(client))
    assert (response.status_code, response.json()) == (502, {"detail": "profile unavailable"})
    assert "gateway_upstream_errors_total 1" in client.get("/metrics").text


def test_ids_cannot_smuggle_a_query_string() -> None:
    backends = Backends()
    client = gateway(backends)
    headers = login(client)
    for path in ("/runs/run_1%3Fuser_id=u_2", "/ideas/a%23b/versions", "/runs/a%20b/trace"):
        assert client.get(path, headers=headers).status_code == 422, path
    assert [request.url.path for request in backends.seen] == ["/users/verify"]


def test_the_trace_is_only_shown_to_the_owner_of_the_run() -> None:
    backends = Backends()
    backends.answers["GET agentops/runs/run_1/trace"] = httpx2.Response(
        200, json={"run_id": "run_1", "records": []}
    )
    client = gateway(backends)
    headers = login(client)
    assert client.get("/runs/run_1/trace", headers=headers).status_code == 404
    assert backends.asked("agentops") == []

    backends.answers["GET orchestrator/runs/run_1"] = lambda _: httpx2.Response(
        200, json={"run_id": "run_1"}
    )
    assert client.get("/runs/run_1", headers=headers).json() == {"run_id": "run_1"}
    assert client.get("/runs/run_1/trace", headers=headers).json()["records"] == []
    owners = {request.url.params["user_id"] for request in backends.asked("orchestrator")}
    assert owners == {"u_1"}


def test_events_are_streamed_through() -> None:
    events = [b'data: {"seq": 1}\n\n', b'data: {"seq": 2}\n\n']
    backends = Backends()
    backends.answers["GET orchestrator/runs/run_1/events"] = lambda _: httpx2.Response(
        200, content=stream(*events), headers={"content-type": "text/event-stream"}
    )
    client = gateway(backends)
    headers = login(client)
    with client.stream("GET", "/runs/run_1/events?after=1", headers=headers) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        assert response.headers["x-accel-buffering"] == "no"
        assert b"".join(response.iter_bytes()) == b"".join(events)
    asked = backends.asked("orchestrator")[0]
    assert dict(asked.url.params) == {"user_id": "u_1", "after": "1"}
    assert client.get("/runs/run_9/events", headers=headers).status_code == 404
    assert 'route="/runs/{run_id}/events"' in client.get("/metrics").text


def idea(idea_id: str, *verdicts: Any) -> httpx2.Response:
    versions = [{"version": n, "verdict": v} for n, v in enumerate(verdicts, start=1)]
    return httpx2.Response(
        200, json={"id": idea_id, "title": idea_id.upper(), "versions": versions}
    )


def test_compare_uses_the_newest_version_with_a_verdict() -> None:
    backends = Backends()
    backends.answers["GET profile/users/u_1/ideas/a"] = idea("a", {"verdict": "GO"}, None)
    backends.answers["GET profile/users/u_1/ideas/b"] = idea("b", None)
    client = gateway(backends)
    headers = login(client)
    assert client.get("/compare?ids=a,b", headers=headers).json() == [
        {"id": "a", "title": "A", "version": 1, "verdict": {"verdict": "GO"}},
        {"id": "b", "title": "B", "version": 1, "verdict": None},
    ]
    for ids in ("a", "a,a", "a,b,c,d,e", "a,b%3Fx"):
        assert client.get(f"/compare?ids={ids}", headers=headers).status_code == 422, ids
    assert client.get("/compare?ids=a,missing", headers=headers).status_code == 404


def test_read_only_proxies() -> None:
    backends = Backends()
    backends.answers |= {
        "GET profile/users/u_1/profile": httpx2.Response(200, json={"version": 1}),
        "PUT profile/users/u_1/profile": httpx2.Response(200, json={"version": 2}),
        "GET profile/users/u_1/ideas/a": idea("a", None),
        "GET analyst/niches": httpx2.Response(200, json=[{"id": "niche_1"}]),
        "GET agentops/dashboard": httpx2.Response(200, json={"runs": 1}),
        "GET agentops/drift": httpx2.Response(404, json={"detail": "no report"}),
        "POST agentops/drift": httpx2.Response(200, json={"drift": 0}),
    }
    client = gateway(backends)
    headers = login(client)
    assert client.get("/profile", headers=headers).json() == {"version": 1}
    assert client.put("/profile", json=PROFILE, headers=headers).json() == {"version": 2}
    assert client.get("/ideas/a/versions", headers=headers).json()["id"] == "a"
    assert client.get("/niches", headers=headers).json() == [{"id": "niche_1"}]
    assert client.get("/dashboard", headers=headers).json() == {"runs": 1}
    assert client.get("/drift", headers=headers).status_code == 404
    assert client.post("/drift", headers=headers).json() == {"drift": 0}
    assert client.get("/niches").status_code == 401


def test_cors_is_off_unless_configured() -> None:
    preflight = {"Origin": "http://ui.test", "Access-Control-Request-Method": "GET"}
    closed = gateway(Backends()).options("/ideas", headers=preflight)
    assert "access-control-allow-origin" not in closed.headers
    opened = gateway(Backends(), cors_origins=("http://ui.test",))
    answer = opened.options("/ideas", headers=preflight)
    assert answer.headers["access-control-allow-origin"] == "http://ui.test"


def test_titles_niches_and_answers_use_the_short_form_of_the_rail() -> None:
    backends = Backends()
    backends.answers["POST orchestrator/runs"] = httpx2.Response(202, json={"run_id": "run_1"})
    backends.answers["POST orchestrator/runs/run_1/answer"] = httpx2.Response(200, json={})
    client = gateway(backends)
    headers = login(client)
    assert client.post("/discover", json={"niche": "education"}, headers=headers).status_code == 202
    assert (
        client.post("/validate", json={"text": IDEA, "title": "CI"}, headers=headers).status_code
        == 202
    )
    answered = client.post(
        "/runs/run_1/answer", json={"answers": {"hours": "100"}}, headers=headers
    )
    assert answered.status_code == 200
    asked = [json.loads(r.content) for r in backends.asked("critic")]
    assert {"text": "education", "short": True} in asked
    assert {"text": "CI", "short": True} in asked
    assert {"text": "100", "short": True} in asked
    # The idea itself still needs the full length
    assert {"text": IDEA, "short": False} in asked
