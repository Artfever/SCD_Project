from fastapi.testclient import TestClient

from src.main import create_app


def test_health_does_not_need_a_model() -> None:
    client = TestClient(create_app([]))
    assert client.get("/health").json() == {"status": "ok", "service": "scorer"}
