from fastapi.testclient import TestClient
from tests_support import FakeModels

from src.main import create_app
from src.ranking import fuse
from src.repository import Repository
from src.seed import load_fixture


def search(repository: Repository, query: str, mode: str, **filters: object) -> list[str]:
    client = TestClient(create_app(repository))
    body = {"query": query, "mode": mode, "k": 3} | filters
    response = client.post("/search", json=body)
    assert response.status_code == 200
    return [result["name"] for result in response.json()["results"]]


def test_fusion_prefers_items_found_by_both_lists() -> None:
    assert [item for item, _ in fuse([["a", "b", "c"], ["b", "d"]])] == ["b", "a", "d", "c"]
    assert fuse([]) == []


def test_vector_search_finds_a_synonym_that_keywords_miss(repository: Repository) -> None:
    repository.models = FakeModels()
    repository.upsert(load_fixture())
    assert "LedgerLite" not in search(repository, "accounting", "keyword")
    assert search(repository, "accounting", "vector")[0] == "LedgerLite"
    assert "LedgerLite" in search(repository, "accounting", "hybrid")
    assert search(repository, "accounting", "rerank")[0] == "LedgerLite"


def test_filters_apply_to_vector_results(repository: Repository) -> None:
    repository.models = FakeModels()
    repository.upsert(load_fixture())
    assert search(repository, "accounting", "hybrid", niche="health") == ["TrailMeal"]


def test_cards_stored_without_models_are_embedded_later(repository: Repository) -> None:
    repository.upsert(load_fixture())
    assert search(repository, "accounting", "rerank") == []
    repository.models = FakeModels()
    client = TestClient(create_app(repository))
    assert client.post("/reindex").json() == {"embedded": 16}
    assert client.post("/reindex").json() == {"embedded": 0}
    assert search(repository, "accounting", "rerank")[0] == "LedgerLite"


def test_stats_report_coverage(repository: Repository) -> None:
    repository.upsert(load_fixture())
    stats = TestClient(create_app(repository)).get("/stats").json()
    assert stats["chunks_without_embedding"] == 16
    assert stats["top_tags"][0] == {"tag": "education", "cards": 3}
