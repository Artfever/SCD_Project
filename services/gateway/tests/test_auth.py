import json

import httpx2
import pytest
from fakes import LOGIN, SECRET, Backends, gateway, login

from src import tokens
from src.settings import load_settings
from src.tokens import Identity, InvalidTokenError

WHO = Identity(user_id="u_1", email="a@example.com")


def test_register_returns_a_working_token() -> None:
    backends = Backends()
    backends.answers["GET profile/users/u_1/ideas"] = httpx2.Response(200, json=[])
    client = gateway(backends)
    body = client.post("/auth/register", json=LOGIN | {"email": " A@Example.com "}).json()
    assert body["user"] == {"id": "u_1", "email": "a@example.com"}
    assert json.loads(backends.seen[0].content)["email"] == "a@example.com"
    headers = {"Authorization": f"Bearer {body['token']}"}
    assert client.get("/ideas", headers=headers).json() == []


def test_register_and_login_errors_are_passed_on() -> None:
    backends = Backends()
    backends.answers["POST profile/users"] = httpx2.Response(409, json={"detail": "taken"})
    backends.answers["POST profile/users/verify"] = httpx2.Response(
        401, json={"detail": "invalid email or password"}
    )
    client = gateway(backends)
    assert client.post("/auth/register", json=LOGIN).status_code == 409
    assert client.post("/auth/login", json=LOGIN).status_code == 401
    assert "gateway_auth_failures_total 1" in client.get("/metrics").text


def test_bad_input_is_refused_without_echoing_the_password() -> None:
    backends = Backends()
    response = gateway(backends).post(
        "/auth/register", json={"email": "no", "password": "hunter2-secret"}
    )
    assert response.status_code == 422
    assert "hunter2" not in response.text
    assert backends.seen == []


@pytest.mark.parametrize(
    "header", [None, "Bearer", "Bearer nonsense", "Basic abc", "Bearer v1.e30.forged"]
)
def test_requests_without_a_valid_token_are_refused(header: str | None) -> None:
    backends = Backends()
    headers = {"Authorization": header} if header else {}
    response = gateway(backends).get("/profile", headers=headers)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert backends.seen == []


def test_tampered_and_expired_tokens_are_refused() -> None:
    token = tokens.issue(SECRET, WHO, ttl=60, now=1000)
    assert tokens.verify(SECRET, token, now=1059) == WHO
    other = tokens.issue(SECRET, Identity("u_2", "b@example.com"), ttl=60, now=1000)
    # The payload of one token with the signature of another
    swapped = f"v1.{other.split('.')[1]}.{token.split('.')[2]}"
    for bad, now in ((token, 1060), (swapped, 1000), (token[:-2], 1000), ("a.b.c", 1000)):
        with pytest.raises(InvalidTokenError):
            tokens.verify(SECRET, bad, now=now)
    with pytest.raises(InvalidTokenError):
        tokens.verify(b"x" * 32, token, now=1000)


def test_a_token_stops_working_when_it_expires() -> None:
    now = [1_000_000.0]
    backends = Backends()
    backends.answers["GET profile/users/u_1/ideas"] = lambda _: httpx2.Response(200, json=[])
    client = gateway(backends, now, token_ttl=100)
    headers = login(client)
    assert client.get("/ideas", headers=headers).status_code == 200
    now[0] += 101
    assert client.get("/ideas", headers=headers).status_code == 401


def test_the_secret_must_be_long_enough() -> None:
    with pytest.raises(ValueError):
        load_settings({"AUTH_SECRET": "short"})
    first, second = load_settings({}), load_settings({"AUTH_SECRET": ""})
    assert len(first.auth_secret) >= 32
    assert first.auth_secret != second.auth_secret
    configured = load_settings(
        {"AUTH_SECRET": "k" * 32, "CORS_ORIGINS": "http://a, http://b", "CRITIC_URL": "http://c/"}
    )
    assert configured.cors_origins == ("http://a", "http://b")
    assert configured.urls["critic"] == "http://c"
