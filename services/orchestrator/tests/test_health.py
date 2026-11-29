from pathlib import Path

from fastapi.testclient import TestClient

from src.main import app
from src.replay import main

client = TestClient(app)


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "orchestrator"}


def test_the_replay_command_reports_an_unreadable_trace(tmp_path: Path) -> None:
    assert main(["run_x", "--file", str(tmp_path / "missing.json")]) == 2
