from pathlib import Path

import httpx2
from fastapi.testclient import TestClient

from src.main import create_app

PROMPTS = Path(__file__).resolve().parents[3] / "prompts"


def service(status: int, prompts: Path = PROMPTS) -> TestClient:
    transport = httpx2.MockTransport(lambda _: httpx2.Response(status, json={}))
    return TestClient(create_app(httpx2.Client(transport=transport), prompts, env={}))


def test_health() -> None:
    response = service(200).get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "ideation"}


def test_ready() -> None:
    response = service(200).get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "service": "ideation"}


def test_not_ready_without_the_knowledge_base_or_prompts(tmp_path: Path) -> None:
    assert service(503).get("/ready").status_code == 503
    assert service(200, tmp_path).get("/ready").status_code == 503
