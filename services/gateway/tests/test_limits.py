import asyncio

import httpx2
from fakes import LOGIN, Backends, gateway, login

from src.limits import MemoryLimiter, RedisLimiter

IDEA = {"text": "Export boards without losing the comments"}


def empty_list(_: httpx2.Request) -> httpx2.Response:
    return httpx2.Response(200, json=[])


def test_login_is_limited_per_address_until_the_window_ends() -> None:
    now = [600.0]
    client = gateway(Backends(), now, auth_limit=2)
    for _ in range(2):
        assert client.post("/auth/login", json=LOGIN).status_code == 200
    blocked = client.post("/auth/login", json=LOGIN)
    assert (blocked.status_code, blocked.headers["retry-after"]) == (429, "60")
    assert "gateway_rate_limited_total 1" in client.get("/metrics").text
    now[0] += 60
    assert client.post("/auth/login", json=LOGIN).status_code == 200


def test_starting_runs_has_its_own_limit() -> None:
    backends = Backends()
    backends.answers["POST orchestrator/runs"] = lambda _: httpx2.Response(
        202, json={"run_id": "run_1"}
    )
    backends.answers["GET profile/users/u_1/ideas"] = empty_list
    client = gateway(backends, run_limit=1)
    headers = login(client)
    assert client.post("/validate", json=IDEA, headers=headers).status_code == 202
    assert client.post("/validate", json=IDEA, headers=headers).status_code == 429
    assert client.get("/ideas", headers=headers).status_code == 200


def test_every_user_request_is_limited() -> None:
    backends = Backends()
    backends.answers["GET profile/users/u_1/ideas"] = empty_list
    client = gateway(backends, api_limit=1)
    headers = login(client)
    assert client.get("/ideas", headers=headers).status_code == 200
    assert client.get("/ideas", headers=headers).status_code == 429


def test_large_bodies_are_refused_even_when_their_size_is_not_announced() -> None:
    client = gateway(Backends(), max_body_bytes=200)
    large = {"email": "a@example.com", "password": "x" * 500}
    assert client.post("/auth/login", json=large).status_code == 413
    streamed = client.post("/auth/login", content=iter([b"x" * 150, b"x" * 150]))
    assert streamed.status_code == 413


def test_keys_are_counted_separately_and_old_windows_are_dropped() -> None:
    now = [0.0]
    limiter = MemoryLimiter(lambda: now[0], max_keys=2)

    async def scenario() -> None:
        assert await limiter.hit("a", 1) == 0
        assert await limiter.hit("a", 1) == 60
        assert await limiter.hit("b", 1) == 0
        now[0] = 61.0
        assert await limiter.hit("c", 1) == 0
        assert await limiter.hit("a", 1) == 0

    asyncio.run(scenario())


def test_an_unreachable_redis_still_limits_locally() -> None:
    limiter = RedisLimiter("redis://127.0.0.1:1/0", lambda: 0.0)

    async def scenario() -> None:
        assert await limiter.hit("a", 1) == 0
        assert await limiter.hit("a", 1) == 60
        await limiter.close()

    asyncio.run(scenario())
