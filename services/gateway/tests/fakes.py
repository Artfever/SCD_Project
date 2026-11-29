"""Stand-ins for the services behind the gateway."""

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx2
from fastapi.testclient import TestClient

from src.limits import MemoryLimiter
from src.main import create_app
from src.settings import Settings, default_urls

SECRET = b"s" * 32
LOGIN = {"email": "a@example.com", "password": "correct horse"}
USER = {"id": "u_1", "email": "a@example.com", "created_at": "2026-11-29T10:00:00Z"}


class Backends:
    """Answers by "METHOD service/path" and remembers what was asked."""

    def __init__(self) -> None:
        self.seen: list[httpx2.Request] = []
        self.answers: dict[str, Any] = {
            "POST profile/users": lambda _: httpx2.Response(201, json=USER),
            "POST profile/users/verify": lambda _: httpx2.Response(200, json=USER),
        }

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.seen.append(request)
        key = f"{request.method} {request.url.host}{request.url.path}"
        if key == "POST critic/input" and key not in self.answers:
            text = json.loads(request.content)["text"]
            return httpx2.Response(200, json={"allowed": True, "text": text, "reasons": []})
        answer = self.answers.get(key, httpx2.Response(404, json={"detail": "not found"}))
        if isinstance(answer, Exception):
            raise answer
        if callable(answer):
            return answer(request)  # type: ignore[no-any-return]
        return answer  # type: ignore[no-any-return]

    def asked(self, service: str) -> list[httpx2.Request]:
        return [request for request in self.seen if request.url.host == service]


async def stream(*chunks: bytes) -> AsyncIterator[bytes]:
    for chunk in chunks:
        yield chunk


def gateway(backends: Backends, now: list[float] | None = None, **changes: Any) -> TestClient:
    time = now or [1_000_000.0]

    def clock() -> float:
        return time[0]

    settings = Settings(auth_secret=SECRET, urls=default_urls(), **changes)
    app = create_app(settings, httpx2.MockTransport(backends), MemoryLimiter(clock), clock)
    return TestClient(app)


def login(client: TestClient) -> dict[str, str]:
    response = client.post("/auth/login", json=LOGIN)
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}
