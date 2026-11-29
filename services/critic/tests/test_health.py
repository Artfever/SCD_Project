from pathlib import Path

from fastapi.testclient import TestClient

from src.main import create_app

PROMPTS = Path(__file__).resolve().parents[3] / "prompts"
client = TestClient(create_app(prompts_dir=PROMPTS, env={}))


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "critic"}


def test_ready() -> None:
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "service": "critic"}


def test_not_ready_without_prompt_files(tmp_path: Path) -> None:
    assert TestClient(create_app(prompts_dir=tmp_path, env={})).get("/ready").status_code == 503
