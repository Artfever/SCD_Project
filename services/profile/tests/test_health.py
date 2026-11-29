from fastapi.testclient import TestClient

from src.database import Database
from src.main import create_app
from src.repositories import Repository

# Nothing listens on port 1: these tests need no database
DOWN = Repository(Database("postgresql://nobody@127.0.0.1:1/none"))


def test_health_does_not_need_the_database() -> None:
    response = TestClient(create_app(DOWN)).get("/health")
    assert response.json() == {"status": "ok", "service": "profile"}


def test_not_ready_without_the_database() -> None:
    response = TestClient(create_app(DOWN)).get("/ready")
    assert (response.status_code, response.json()) == (503, {"detail": "database unavailable"})
