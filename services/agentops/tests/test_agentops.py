import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import httpx2
import jsonschema
import pytest
from fastapi.testclient import TestClient

from src.config import Settings
from src.drift import build_report, main
from src.main import create_app
from src.models import VerdictRecord

REPOSITORY = Path(__file__).resolve().parents[3]
SCHEMA = json.loads((REPOSITORY / "contracts" / "trace_record.schema.json").read_text("utf-8"))


def record(step: int, **changes: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "run_id": "run_1",
        "step_id": step,
        "parent_step": None,
        "agent": "demand_scorer",
        "kind": "tool_call",
        "tool": "search_kb",
        "input": "{}",
        "output": "{}",
        "tokens_in": 10,
        "tokens_out": 5,
        "cost_usd": 0.001,
        "latency_ms": 100,
        "retries": 0,
        "model": None,
        "cache_hit": False,
        "error": None,
        "ts": f"2026-11-29T10:00:{step:02d}+00:00",
    }
    return base | changes


def decision(step: int, tool: str, output: str = "", **changes: Any) -> dict[str, Any]:
    return record(
        step,
        kind="decision",
        agent="orchestrator",
        tool=tool,
        output=output,
        cost_usd=0.0,
        latency_ms=0,
        **changes,
    )


def verdict(run_id: str = "run_1", name: str = "GO", **changes: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "run_id": run_id,
        "idea_id": "idea_1",
        "version": 1,
        "verdict": name,
        "stability": "STABLE",
        "score": 71.0,
        "confidence": 0.7,
        "versions": {"engine": "m11@v1", "rubrics": "risk@v1", "profile_weights": "w1"},
        "gates": {"evidence": "pass"},
    }
    return base | changes


def stats(**changes: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "cards": 100,
        "chunks": 300,
        "chunks_without_embedding": 0,
        "stale_cards": 5,
        "sources": [
            {
                "source": "hackernews",
                "cards": 60,
                "newest_published": "2026-11-28",
                "last_fetched": "2026-11-28T10:00:00Z",
            },
            {
                "source": "devto",
                "cards": 40,
                "newest_published": "2026-11-20",
                "last_fetched": "2026-11-28T10:00:00Z",
            },
        ],
        "top_tags": [],
    }
    return base | changes


NICHES = [{"id": "niche_1", "size": 80, "status": "rising"}]


def settings(tmp_path: Path, max_run_bytes: int = 20_000_000) -> Settings:
    return Settings(
        trace_dir=tmp_path / "traces",
        prompts_dir=tmp_path / "prompts",
        rubrics_dir=REPOSITORY / "rubrics",
        config_dir=REPOSITORY / "config",
        kb_url="http://kb",
        analyst_url="http://analyst",
        max_run_bytes=max_run_bytes,
    )


def service(tmp_path: Path, answers: dict[str, Any] | None = None) -> TestClient:
    def handler(request: httpx2.Request) -> httpx2.Response:
        answer = (answers or {}).get(request.url.host)
        if answer is None:
            return httpx2.Response(503)
        return httpx2.Response(200, json=answer)

    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    return TestClient(create_app(settings(tmp_path), client))


def test_trace_is_written_and_read_back_in_step_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    client = service(tmp_path)
    records = [record(2, output="x" * 2000), record(1)]
    for item in records:
        jsonschema.validate(item, SCHEMA)
    assert client.post("/trace", json={"records": records}).status_code == 204
    # A retried batch must not double the run
    assert client.post("/trace", json={"records": records}).status_code == 204
    body = client.get("/runs/run_1/trace").json()
    assert [r["step_id"] for r in body["records"]] == [1, 2]
    assert len(body["records"][1]["output"]) == 2000
    logged = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert max(len(line["output"]) for line in logged) == 500
    summary = client.get("/runs").json()[0]
    assert (summary["steps"], summary["cost_usd"], summary["errors"]) == (2, 0.002, 0)
    assert summary["latency_ms"] == 1100
    assert "agentops_trace_records_total 4" in client.get("/metrics").text


@pytest.mark.parametrize("run_id", ["../evil", "a/b", "..", "", "x" * 81, ".hidden", "run\n"])
def test_unsafe_run_ids_are_rejected(tmp_path: Path, run_id: str) -> None:
    client = service(tmp_path)
    response = client.post("/trace", json={"records": [record(1, run_id=run_id)]})
    assert response.status_code == 422
    assert not list(tmp_path.rglob("*.jsonl"))
    assert client.get("/runs/..%2F..%2Fetc/trace").status_code == 404


def test_unknown_fields_and_unknown_runs_are_refused(tmp_path: Path) -> None:
    client = service(tmp_path)
    extra = record(1) | {"surprise": 1}
    assert client.post("/trace", json={"records": [extra]}).status_code == 422
    assert client.post("/trace", json={"records": []}).status_code == 422
    assert client.get("/runs/run_missing/trace").status_code == 404
    assert client.get("/runs").json() == []


def test_a_long_error_is_cut_not_refused(tmp_path: Path) -> None:
    client = service(tmp_path)
    long = record(1, error="e" * 5000)
    assert client.post("/trace", json={"records": [long]}).status_code == 204
    assert len(client.get("/runs/run_1/trace").json()["records"][0]["error"]) == 2000


def test_a_run_that_grows_too_large_is_refused(tmp_path: Path) -> None:
    client = TestClient(create_app(settings(tmp_path, max_run_bytes=1000)))
    assert client.post("/trace", json={"records": [record(1)]}).status_code == 204
    big = record(2, output="x" * 2000)
    assert client.post("/trace", json={"records": [big]}).status_code == 413
    assert len(client.get("/runs/run_1/trace").json()["records"]) == 1


def test_dashboard_numbers(tmp_path: Path) -> None:
    client = service(tmp_path)
    records = [
        record(1, latency_ms=100),
        record(2, latency_ms=300, error="ReadTimeout"),
        decision(3, "cache", cache_hit=True),
        decision(4, "cache"),
        decision(5, "fallback"),
        decision(6, "approval", "approved"),
        decision(7, "approval", "declined"),
        decision(8, "approval", "declined"),
        decision(9, "blocked_injection", "2"),
    ]
    client.post("/trace", json={"records": records})
    client.post("/verdicts", json=verdict(name="PIVOT"))
    # The newest verdict of the same idea version replaces the earlier one
    client.post("/verdicts", json=verdict(name="GO"))
    client.post("/verdicts", json=verdict("run_2", "NO-GO"))
    body = client.get("/dashboard").json()
    assert body["runs"] == 2
    assert body["verdicts"] == {"GO": 1, "PIVOT": 0, "NO-GO": 1, "INSUFFICIENT_EVIDENCE": 0}
    assert body["cost_per_verdict_usd"] == 0.001
    assert body["latency_ms_by_agent"] == {"demand_scorer": {"calls": 2, "mean": 200, "p95": 300}}
    assert body["cache_hit_rate"] == 0.5
    assert (body["fallbacks"], body["blocked_injections"], body["errors"]) == (1, 2, 1)
    assert body["approvals"] == {"approved": 1, "declined": 2}


def test_empty_dashboard(tmp_path: Path) -> None:
    body = service(tmp_path).get("/dashboard").json()
    assert (body["runs"], body["cost_per_verdict_usd"], body["cache_hit_rate"]) == (0, 0.0, 0.0)


def test_registry_lists_versions_and_hashes(tmp_path: Path) -> None:
    prompts = tmp_path / "prompts"
    prompts.mkdir()
    (prompts / "skeptic.yaml").write_bytes(b"version: 2\ntext: hi\n")
    (prompts / "README.md").write_text("ignored", "utf-8")
    first = service(tmp_path).get("/registry").json()
    assert [(p["name"], p["version"]) for p in first["prompts"]] == [("skeptic", "2")]
    assert len(first["rubrics"]) == 6
    assert {c["name"] for c in first["config"]} >= {"budgets", "verdict", "tools"}
    assert "kustomization" not in {c["name"] for c in first["config"]}
    # Windows line endings give the same hash, changed text does not
    (prompts / "skeptic.yaml").write_bytes(b"version: 2\r\ntext: hi\r\n")
    assert service(tmp_path).get("/registry").json()["prompts"] == first["prompts"]
    (prompts / "skeptic.yaml").write_bytes(b"version: 3\ntext: ho\n")
    changed = service(tmp_path).get("/registry").json()["prompts"][0]
    assert changed["sha256"] != first["prompts"][0]["sha256"]


def test_drift_is_stored_and_compared(tmp_path: Path) -> None:
    answers: dict[str, Any] = {"kb": stats(), "analyst": NICHES}
    client = service(tmp_path, answers)
    assert client.get("/drift").status_code == 404
    first = client.post("/drift").json()
    assert (first["shifts"], first["niches"]["coverage"]) == (None, 0.8)
    answers["kb"] = stats(cards=200, sources=[stats()["sources"][0] | {"cards": 200}])
    second = client.post("/drift").json()
    assert second["shifts"]["cards"] == 100
    assert second["shifts"]["source_shares"] == {"devto": -0.4, "hackernews": 0.4}
    assert second["shifts"]["coverage"] == -0.4
    assert "devto disappeared from the knowledge base" in second["warnings"]
    assert "niche coverage fell by 40%" in second["warnings"]
    assert client.get("/drift").json() == second


def test_drift_without_data_services(tmp_path: Path) -> None:
    assert service(tmp_path, {}).post("/drift").status_code == 502
    report = service(tmp_path, {"kb": stats()}).post("/drift").json()
    assert report["niches"] is None
    assert "the analyst did not answer: niche coverage unknown" in report["warnings"]


def test_verdict_shift_and_stale_data_are_flagged() -> None:
    def verdicts(name: str) -> list[VerdictRecord]:
        return [VerdictRecord.model_validate(verdict(f"run_{n}", name)) for n in range(6)]

    now = datetime(2026, 11, 29, tzinfo=UTC)
    before = build_report(stats(), NICHES, verdicts("PIVOT"), None, now)
    old = stats(stale_cards=50, chunks_without_embedding=3)
    old["sources"][1]["newest_published"] = date(2026, 9, 1).isoformat()
    after = build_report(old, NICHES, verdicts("GO"), before, now)
    assert after.shifts is not None
    assert after.shifts.verdict_shares == {"GO": 1.0, "PIVOT": -1.0}
    assert "share of GO verdicts moved by +100%" in after.warnings
    assert "50% of the cards are stale" in after.warnings
    assert "3 chunks have no embedding" in after.warnings
    assert "devto: nothing newer than 89 days" in after.warnings


def test_drift_job_asks_the_service(capsys: pytest.CaptureFixture[str]) -> None:
    def client(status: int) -> httpx2.Client:
        transport = httpx2.MockTransport(lambda _: httpx2.Response(status, json={"warnings": []}))
        return httpx2.Client(base_url="http://agentops", transport=transport)

    assert main(client(200)) == 0
    assert '"warnings"' in capsys.readouterr().out
    assert main(client(502)) == 1
