"""Passwords, validation and the cache: no database needed."""

import os
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src import passwords
from src.cache import MemoryCache, RedisCache
from src.database import Database
from src.main import create_app
from src.models import CacheKey
from src.repositories import Repository
from src.services import ResultCache

KEY: dict[str, Any] = {
    "kind": "verdict",
    "user_id": "u_1",
    "profile_version": 1,
    "rubric_version": "competition@v1,demand_pain@v1",
    "weights_version": "w1",
    "subject": "Export boards with comments",
}


def client() -> TestClient:
    unused = Repository(Database("postgresql://nobody@127.0.0.1:1/none"))
    return TestClient(create_app(unused, MemoryCache()))


def key(**changes: Any) -> str:
    return ResultCache.key(CacheKey(**(KEY | changes)))


def test_passwords_are_salted_and_verified() -> None:
    first = passwords.hash_password("correct horse")
    assert first != passwords.hash_password("correct horse")
    assert "correct" not in first
    assert passwords.verify_password("correct horse", first)
    assert not passwords.verify_password("wrong horse", first)
    assert not passwords.verify_password("correct horse", "plain$text")
    assert not passwords.verify_password("anything", passwords.UNKNOWN_USER_HASH)


@pytest.mark.parametrize(
    "change",
    [
        {"user_id": "u_2"},
        {"profile_version": 2},
        {"rubric_version": "competition@v2,demand_pain@v1"},
        {"weights_version": "w2"},
        {"subject": "Another idea"},
        {"kind": "retrieval"},
    ],
)
def test_every_input_changes_the_cache_key(change: dict[str, Any]) -> None:
    assert key() != key(**change)


def test_cache_fields_cannot_imitate_each_other() -> None:
    assert key(rubric_version="a:wb", weights_version="c") != key(
        rubric_version="a", weights_version="b:wc"
    )


def test_stored_results_are_found_and_counted() -> None:
    api = client()
    miss = api.post("/cache/lookup", json=KEY).json()
    assert (miss["hit"], miss["value"]) == (False, None)
    stored = api.post("/cache/store", json=KEY | {"value": {"verdict": "GO"}}).json()["key"]
    hit = api.post("/cache/lookup", json=KEY).json()
    assert hit == {"hit": True, "key": stored, "value": {"verdict": "GO"}}
    assert api.get("/metrics").text == (
        "profile_cache_hits_total 1\nprofile_cache_misses_total 1\n"
    )


def test_memory_entries_expire_and_the_oldest_go_first() -> None:
    now = [0.0]
    cache = MemoryCache(max_entries=2, clock=lambda: now[0])
    for name in ("a", "b", "c"):
        cache.set(name, name.upper(), ttl=10)
    assert (cache.get("a"), cache.get("b")) == (None, "B")
    now[0] = 11
    assert cache.get("b") is None


def test_an_unreachable_redis_is_a_miss_not_an_error() -> None:
    cache = RedisCache("redis://127.0.0.1:1/0")
    cache.set("key", "value", 5)
    assert cache.get("key") is None


def test_real_redis_round_trip() -> None:
    url = os.environ.get("TEST_REDIS_URL")
    if not url:
        pytest.skip("TEST_REDIS_URL is not set")
    cache, name = RedisCache(url), f"test:{uuid.uuid4().hex}"
    assert cache.get(name) is None
    cache.set(name, "value", 5)
    assert cache.get(name) == "value"


def test_validation_errors_never_echo_the_password() -> None:
    response = client().post("/users", json={"email": "not an email", "password": "hunter2-secret"})
    assert response.status_code == 422
    assert "hunter2" not in response.text
    short = client().post("/users", json={"email": "a@b.co", "password": "short"})
    assert short.status_code == 422
