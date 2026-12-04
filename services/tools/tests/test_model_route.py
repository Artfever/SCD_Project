"""The hosted model route: one address, one model, the key kept inside M5."""

import json
from dataclasses import replace
from typing import Any

import httpx2
from fastapi.testclient import TestClient

from src.config import Settings, load_settings
from src.main import create_app

HOSTED = Settings(
    intervals={},
    model_url="https://models.example/v1beta/openai/",
    model_name="hosted-1",
    model_key="secret-key",
    model_interval=0.0,
)
ASK = {"messages": [{"role": "user", "content": "score this"}], "max_tokens": 50}


def call(
    body: dict[str, Any],
    settings: Settings = HOSTED,
    upstream: httpx2.Response | None = None,
) -> tuple[httpx2.Response, list[httpx2.Request], str]:
    seen: list[httpx2.Request] = []
    reply = upstream or httpx2.Response(
        200, json={"choices": [{"message": {"content": "{}"}}], "secret": "kept back"}
    )

    def handle(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return reply

    with TestClient(create_app(settings, httpx2.MockTransport(handle))) as client:
        response = client.post("/v1/chat/completions", json=body)
        return response, seen, client.get("/metrics").text


def test_forwards_to_the_configured_model_with_the_key() -> None:
    response, seen, metrics = call(ASK | {"model": "expensive", "tools": [{"x": 1}]})
    assert response.status_code == 200
    assert response.json() == {
        "model": "hosted-1",
        "choices": [{"message": {"content": "{}"}}],
        "usage": {},
    }
    assert str(seen[0].url) == "https://models.example/v1beta/openai/chat/completions"
    assert seen[0].headers["Authorization"] == "Bearer secret-key"
    sent = json.loads(seen[0].content)
    assert sent["model"] == "hosted-1"
    assert "tools" not in sent
    assert "tools_model_calls_total 1" in metrics


def test_refuses_without_a_key_or_https_and_for_huge_prompts() -> None:
    for settings in (
        Settings(intervals={}),
        Settings(intervals={}, model_url="https://m/v1", model_name="m"),
        Settings(intervals={}, model_url="http://m/v1", model_name="m", model_key="k"),
    ):
        response, seen, _ = call(ASK, settings)
        assert (response.status_code, seen) == (503, [])
    long = {"messages": [{"role": "user", "content": "x" * 100_001}]}
    assert call(long)[0].status_code == 413
    assert call({"messages": []})[0].status_code == 422
    assert call(ASK | {"max_tokens": 100_000})[0].status_code == 422


def test_upstream_failures_do_not_leak_details() -> None:
    for upstream, status in (
        (httpx2.Response(429, text="quota for secret-key"), 429),
        (httpx2.Response(500, text="secret-key"), 502),
        (httpx2.Response(302, headers={"location": "https://elsewhere.example"}), 502),
        (httpx2.Response(200, text="not json"), 502),
    ):
        response, seen, metrics = call(ASK, upstream=upstream)
        assert response.status_code == status
        assert "secret-key" not in response.text
        assert len(seen) == 1
        assert "tools_model_errors_total 1" in metrics


def test_settings_come_from_the_environment() -> None:
    settings = load_settings(
        {
            "HOSTED_MODEL_URL": "https://m/v1",
            "HOSTED_MODEL_NAME": "m",
            "HOSTED_MODEL_KEY": "",
        }
    )
    assert (settings.model_url, settings.model_key, settings.model_interval) == (
        "https://m/v1",
        None,
        4.0,
    )


def test_a_run_cannot_use_more_than_its_model_tokens() -> None:
    settings = replace(HOSTED, run_max_model_tokens=100)
    reply = httpx2.Response(200, json={"choices": [], "usage": {"total_tokens": 100}})
    with TestClient(create_app(settings, httpx2.MockTransport(lambda _: reply))) as client:
        run = {"X-Run-Id": "run_1"}
        first = client.post("/v1/chat/completions", json=ASK, headers=run)
        second = client.post("/v1/chat/completions", json=ASK, headers=run)
        assert (first.status_code, second.status_code) == (200, 429)
