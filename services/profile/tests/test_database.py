"""The API against a real Postgres (skipped without TEST_DATABASE_URL)."""

import json
from pathlib import Path
from typing import Any

import jsonschema
from fastapi.testclient import TestClient

from src.database import Database

CONTRACTS = Path(__file__).resolve().parents[3] / "contracts"
LOGIN = {"email": "Student@Example.com", "password": "correct horse"}
PROFILE: dict[str, Any] = {
    "skills": ["python"],
    "hours_per_week": 10,
    "weeks_available": 12,
    "team_size": 2,
    "compute": "laptop",
    "goal": "portfolio",
    "interests": ["education"],
}


def new_user(client: TestClient, email: str = "a@example.com") -> str:
    response = client.post("/users", json={"email": email, "password": "correct horse"})
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def new_idea(client: TestClient, user: str) -> str:
    body = {"title": "Export", "text": "Export boards with comments", "source": "own"}
    response = client.post(f"/users/{user}/ideas", json=body)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def verdict(idea: str, version: int = 1, label: str = "PIVOT") -> dict[str, Any]:
    score = {
        "dimension": "demand_pain",
        "score": 3.5,
        "confidence": 0.7,
        "evidence_ids": ["card_a#c1"],
        "reason": "one post",
    }
    return {
        "idea_id": idea,
        "version": version,
        "run_id": "run_1",
        "verdict": label,
        "stability": "STABLE",
        "score": 61.5,
        "confidence": 0.6,
        "scores": [score],
    }


def test_migrations_run_once(database: Database) -> None:
    assert database.migrate() == ["001_users.sql"]
    assert database.migrate() == []


def test_register_and_login(client: TestClient) -> None:
    created = client.post("/users", json=LOGIN)
    assert created.status_code == 201
    assert created.json()["email"] == "student@example.com"
    assert set(created.json()) == {"id", "email", "created_at"}
    assert client.post("/users", json=LOGIN).status_code == 409
    assert client.post("/users/verify", json=LOGIN).json()["id"] == created.json()["id"]
    wrong = client.post("/users/verify", json=LOGIN | {"password": "wrong horse"})
    unknown = client.post("/users/verify", json=LOGIN | {"email": "no@example.com"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_profile_version_rises_only_on_change(client: TestClient) -> None:
    user = new_user(client)
    url = f"/users/{user}/profile"
    assert client.get(url).status_code == 404
    first = client.put(url, json=PROFILE).json()
    assert (first["user_id"], first["version"]) == (user, 1)
    schema = json.loads((CONTRACTS / "student_profile.schema.json").read_text("utf-8"))
    jsonschema.validate(first, schema)
    assert client.put(url, json=PROFILE).json()["version"] == 1
    assert client.put(url, json=PROFILE | {"hours_per_week": 20}).json()["version"] == 2
    assert client.get(url).json()["hours_per_week"] == 20
    assert client.put(url, json=PROFILE | {"goal": "fame"}).status_code == 422
    assert client.put("/users/u_nobody/profile", json=PROFILE).status_code == 404


def test_ideas_versions_and_verdicts(client: TestClient) -> None:
    user = new_user(client)
    idea = new_idea(client, user)
    base = f"/users/{user}/ideas/{idea}"
    assert client.get(f"/users/{user}/ideas").json()[0]["latest"] is None

    assert client.put(f"{base}/versions/1/verdict", json=verdict(idea)).status_code == 204
    # Saving again replaces the verdict and its dimension scores
    again = client.put(f"{base}/versions/1/verdict", json=verdict(idea, label="GO"))
    assert again.status_code == 204
    summary = client.get(f"/users/{user}/ideas").json()[0]
    assert summary["latest"] == {
        "verdict": "GO",
        "stability": "STABLE",
        "score": 61.5,
        "confidence": 0.6,
    }

    added = client.post(f"{base}/versions", json={"text": "Narrower: export with comments"})
    assert (added.status_code, added.json()["version"]) == (201, 2)
    summary = client.get(f"/users/{user}/ideas").json()[0]
    assert (summary["latest_version"], summary["latest"]) == (2, None)

    detail = client.get(base).json()
    assert [v["version"] for v in detail["versions"]] == [1, 2]
    assert detail["versions"][0]["verdict"]["run_id"] == "run_1"
    assert detail["versions"][1]["verdict"] is None

    assert client.put(f"{base}/versions/9/verdict", json=verdict(idea, 9)).status_code == 404
    assert client.put(f"{base}/versions/2/verdict", json=verdict(idea, 1)).status_code == 422


def test_conversations(client: TestClient) -> None:
    user = new_user(client)
    url = f"/users/{user}/ideas/{new_idea(client, user)}/turns"
    for role, text in (("system", "Who is it for?"), ("user", "Students")):
        assert client.post(url, json={"role": role, "text": text}).status_code == 204
    assert [(t["role"], t["text"]) for t in client.get(url).json()] == [
        ("system", "Who is it for?"),
        ("user", "Students"),
    ]


def test_another_users_records_are_not_found(client: TestClient) -> None:
    owner, intruder = new_user(client), new_user(client, "b@example.com")
    idea = new_idea(client, owner)
    base = f"/users/{intruder}/ideas/{idea}"
    assert client.get(base).status_code == 404
    assert client.post(f"{base}/versions", json={"text": "mine now"}).status_code == 404
    assert client.put(f"{base}/versions/1/verdict", json=verdict(idea)).status_code == 404
    assert client.get(f"{base}/turns").status_code == 404
    assert client.post(f"{base}/turns", json={"role": "user", "text": "x"}).status_code == 404
    assert client.get(f"/users/{intruder}/ideas").json() == []

    run = {
        "user_id": owner,
        "status": "running",
        "cost_usd": 0.001,
        "latency_ms": 50,
        "snapshot": {"step": "intake"},
    }
    assert client.put("/runs/run_1", json=run).status_code == 204
    assert client.put("/runs/run_1", json=run | {"status": "done"}).status_code == 204
    assert client.put("/runs/run_1", json=run | {"user_id": intruder}).status_code == 404
    assert client.get(f"/runs/run_1?user_id={owner}").json() == run | {"status": "done"}
    assert client.get(f"/runs/run_1?user_id={intruder}").status_code == 404
    assert client.get("/runs/run_1").status_code == 422


def test_approvals_are_recorded(client: TestClient) -> None:
    body = {"run_id": "run_1", "action": "deep_search", "decision": "approved"}
    assert client.post("/approvals", json=body).status_code == 204
    assert client.post("/approvals", json=body | {"decision": "maybe"}).status_code == 422
    assert client.get("/ready").status_code == 200
