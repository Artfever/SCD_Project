from pathlib import Path

from fastapi.testclient import TestClient

from src.config import Settings
from src.main import create_app


def service(tmp_path: Path, trace_dir: Path) -> TestClient:
    settings = Settings(
        trace_dir=trace_dir,
        prompts_dir=tmp_path,
        rubrics_dir=tmp_path,
        config_dir=tmp_path,
        kb_url="http://kb",
        analyst_url="http://analyst",
    )
    return TestClient(create_app(settings))


def test_health(tmp_path: Path) -> None:
    response = service(tmp_path, tmp_path / "t").get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "agentops"}


def test_ready_follows_the_trace_volume(tmp_path: Path) -> None:
    assert service(tmp_path, tmp_path / "t").get("/ready").status_code == 200
    blocked = tmp_path / "file"
    blocked.write_text("not a folder", "utf-8")
    assert service(tmp_path, blocked).get("/ready").status_code == 503
