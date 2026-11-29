import httpx2
from fakes import Backends, gateway


def test_health() -> None:
    response = gateway(Backends()).get("/health")
    assert response.json() == {"status": "ok", "service": "gateway"}


def test_ready_follows_the_services_it_needs() -> None:
    backends = Backends()
    backends.answers["GET profile/ready"] = lambda _: httpx2.Response(200, json={})
    backends.answers["GET orchestrator/health"] = lambda _: httpx2.Response(200, json={})
    client = gateway(backends)
    assert client.get("/ready").json() == {"status": "ready", "service": "gateway"}
    backends.answers["GET profile/ready"] = httpx2.ConnectError("down")
    response = client.get("/ready")
    assert (response.status_code, response.json()) == (503, {"detail": "unavailable: profile"})
