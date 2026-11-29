from pathlib import Path

import httpx2
from fastapi.testclient import TestClient

from src.main import app, create_app

RUBRICS = Path(__file__).resolve().parents[3] / "rubrics"


def kb(status: int) -> httpx2.Client:
    return httpx2.Client(transport=httpx2.MockTransport(lambda _: httpx2.Response(status)))


def test_health() -> None:
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "validators"}


def test_ready_needs_rubrics_and_knowledge_base(tmp_path: Path) -> None:
    assert TestClient(create_app(kb(200), RUBRICS)).get("/ready").status_code == 200
    assert TestClient(create_app(kb(503), RUBRICS)).get("/ready").status_code == 503
    assert TestClient(create_app(kb(200), tmp_path)).get("/ready").status_code == 503
