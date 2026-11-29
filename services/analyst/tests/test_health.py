import httpx2
from fastapi.testclient import TestClient

from src.main import create_app


def service(status: int) -> TestClient:
    transport = httpx2.MockTransport(lambda _: httpx2.Response(status, json=[]))
    return TestClient(create_app(httpx2.Client(base_url="http://kb", transport=transport)))


def test_health_does_not_need_the_knowledge_base() -> None:
    assert service(503).get("/health").json() == {"status": "ok", "service": "analyst"}


def test_ready_follows_the_knowledge_base() -> None:
    assert service(200).get("/ready").status_code == 200
    assert service(503).get("/ready").status_code == 502


def test_stored_results_are_passed_through() -> None:
    assert service(200).get("/niches").json() == []
    assert service(200).get("/gaps").json() == []
    assert service(503).post("/analyze").status_code == 502
