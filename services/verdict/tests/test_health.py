from factory import CONFIG
from fastapi.testclient import TestClient

from src.main import create_app

client = TestClient(create_app(CONFIG))


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "verdict"}
