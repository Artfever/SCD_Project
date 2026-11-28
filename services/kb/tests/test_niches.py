from fastapi.testclient import TestClient
from tests_support import FakeModels

from src.main import create_app
from src.repository import Repository
from src.seed import load_fixture


def client_with_cards(repository: Repository) -> TestClient:
    repository.models = FakeModels()
    cards = load_fixture()
    cards[0] = cards[0].model_copy(update={"problem": cards[0].text})
    repository.upsert(cards)
    return TestClient(create_app(repository))


def analysis(card_ids: list[str]) -> dict[str, object]:
    niche = {
        "id": "niche_01",
        "name": "exports",
        "terms": ["export"],
        "size": len(card_ids),
        "trend_slope": 0.1,
        "status": "rising",
        "card_ids": card_ids,
        "months": [{"month": "2026-10-01", "launches": 2, "share": 0.5}],
    }
    gap = {
        "id": "gap_niche_01",
        "niche_id": "niche_01",
        "description": "Export is slow",
        "evidence_ids": [f"{card_ids[0]}#c1"],
        "complaints": 3,
        "sources": 2,
        "score": 0.4,
    }
    return {"niches": [niche], "gaps": [gap]}


def test_export_pages_through_cards_with_vectors(repository: Repository) -> None:
    client = client_with_cards(repository)
    first = client.get("/export", params={"limit": 5}).json()
    rest = client.get("/export", params={"after": first[-1]["card_id"], "limit": 5}).json()
    assert [len(first), len(rest)] == [5, 3]
    assert len(first[0]["embedding"]) == 384
    assert first[0]["problem_evidence_id"] == "card_seed01#c1"
    assert first[1]["problem_evidence_id"] == "card_seed02#c0"


def test_niches_are_replaced_and_filter_search(repository: Repository) -> None:
    client = client_with_cards(repository)
    body = analysis(["card_seed01", "card_deleted"])
    assert client.put("/niches", json=body).status_code == 204
    assert client.put("/niches", json=body).status_code == 204
    (niche,) = client.get("/niches").json()
    assert niche["months"][0]["launches"] == 2
    assert client.get("/gaps").json()[0]["evidence_ids"] == ["card_seed01#c1"]
    assert client.get("/gaps", params={"niche_id": "niche_02"}).json() == []
    hits = client.post("/search", json={"query": "export boards", "niche": "niche_01"}).json()
    assert [hit["card_id"] for hit in hits["results"]] == ["card_seed01"]


def test_empty_analysis_is_refused(repository: Repository) -> None:
    response = client_with_cards(repository).put("/niches", json={"niches": [], "gaps": []})
    assert response.status_code == 422
