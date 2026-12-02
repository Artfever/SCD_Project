import json
from pathlib import Path
from typing import Any

import jsonschema
import pytest
import yaml
from factory import CONFIG, ROOT, objection, request_data
from fastapi.testclient import TestClient

from src.config import load_config
from src.main import create_app

client = TestClient(create_app(CONFIG))
SCHEMA = json.loads((ROOT / "contracts" / "verdict.schema.json").read_text("utf-8"))


@pytest.mark.parametrize(
    "data",
    [
        request_data(),
        request_data(cards=1),
        request_data({"competition": None}),
        request_data(facts={"estimated_hours": 900}),
        request_data(objections=[objection("risk")]),
    ],
)
def test_every_answer_matches_the_contract(data: dict[str, Any]) -> None:
    response = client.post("/verdict", json=data)
    assert response.status_code == 200, response.text
    jsonschema.validate(response.json(), SCHEMA)


def test_whatif_returns_before_and_after() -> None:
    body = {"request": request_data(), "change": {"dimension": "competition", "score": 3}}
    answer = client.post("/whatif", json=body).json()
    assert (answer["before"]["score"], answer["after"]["score"]) == (70.5, 73.5)


def test_whatif_rejects_a_score_for_an_abstained_dimension() -> None:
    body = {
        "request": request_data({"risk": None}),
        "change": {"dimension": "risk", "score": 4},
    }
    assert client.post("/whatif", json=body).status_code == 422


@pytest.mark.parametrize(
    "broken",
    [
        {"scores": []},
        {"goal": "fame"},
        {"evidence": []},  # the scores would then cite ids that do not exist
    ],
)
def test_invalid_requests_are_rejected(broken: dict[str, Any]) -> None:
    assert client.post("/verdict", json=request_data() | broken).status_code == 422


def test_a_score_without_evidence_is_rejected() -> None:
    data = request_data()
    data["scores"][0]["evidence_ids"] = []
    assert client.post("/verdict", json=data).status_code == 422


def test_config_ready_and_metrics() -> None:
    assert client.get("/config").json()["thresholds"]["t_go"] == 70
    assert client.get("/ready").json()["rules"] == "w2"
    client.post("/verdict", json=request_data())
    assert 'verdict_decisions_total{verdict="GO"}' in client.get("/metrics").text


def test_not_ready_without_rules(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CONFIG_DIR", str(tmp_path))
    broken = TestClient(create_app())
    assert broken.get("/health").status_code == 200
    assert broken.get("/ready").status_code == 503
    assert broken.post("/verdict", json=request_data()).status_code == 503


def test_weights_that_do_not_sum_to_100_are_refused(tmp_path: Path) -> None:
    document = yaml.safe_load((ROOT / "config" / "verdict.yaml").read_text("utf-8"))
    document["weights"]["startup"]["learning"] = 50
    path = tmp_path / "verdict.yaml"
    path.write_text(yaml.safe_dump(document), "utf-8")
    with pytest.raises(ValueError, match="not 100"):
        load_config(path)
