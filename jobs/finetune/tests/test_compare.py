"""The comparison through a model server, against a stand-in for the server."""

import json
from pathlib import Path

import httpx2
import pytest

from src.compare import response_formats, run
from src.dataset import read_rows, write_rows
from tests.test_train import row

ANSWER = json.dumps({"score": 4, "evidence_ids": ["card_a#c0"], "abstain": False})


def server(requests: list[httpx2.Request], status: int = 200) -> httpx2.Client:
    def handle(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return httpx2.Response(status, json={"choices": [{"message": {"content": ANSWER}}]})

    return httpx2.Client(transport=httpx2.MockTransport(handle))


def test_schema_comes_from_the_scoring_service() -> None:
    (answer_format,) = response_formats([row("a")])
    schema = answer_format["json_schema"]["schema"]
    assert schema["properties"]["evidence_ids"]["items"]["enum"] == ["card_a#c0", "card_b#c1"]
    assert list(schema["properties"])[0] == "reason"


def test_scores_each_row_once_and_continues(tmp_path: Path) -> None:
    data, out = tmp_path / "test.jsonl", tmp_path / "out.jsonl"
    write_rows(data, [row("a"), row("b")])
    requests: list[httpx2.Request] = []
    result = run(data, out, "http://model/v1/", server(requests), key="k", sleep=lambda _: None)
    assert result["examples"] == 2
    assert result["mean_absolute_error"] == 1.0
    body = json.loads(requests[0].content)
    assert str(requests[0].url) == "http://model/v1/chat/completions"
    assert requests[0].headers["Authorization"] == "Bearer k"
    assert [m["role"] for m in body["messages"]] == ["system", "user"]
    assert body["temperature"] == 0
    run(data, out, "http://model/v1", server(requests), sleep=lambda _: None)
    assert len(requests) == 2
    assert len(read_rows(out)) == 2


def test_stops_when_the_server_keeps_failing(tmp_path: Path) -> None:
    data = tmp_path / "test.jsonl"
    write_rows(data, [row("a")])
    requests: list[httpx2.Request] = []
    client = server(requests, 429)
    with pytest.raises(SystemExit, match="429"):
        run(data, tmp_path / "out.jsonl", "http://model/v1", client, sleep=lambda _: None)
    assert len(requests) == 3
