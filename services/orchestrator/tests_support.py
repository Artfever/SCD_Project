"""An in-memory stand-in for every module the orchestrator calls, as one mock transport."""

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx2
import yaml
from fastapi import FastAPI

from src.config import Settings, load_settings
from src.main import create_app
from src.runs import Run

REPOSITORY = Path(__file__).resolve().parents[2]
USER = "user_1"
IDEA = "A board export tool that keeps every comment for small student teams"
AGENT_DIMENSIONS = {
    "demand": ["demand_pain"],
    "market": ["competition", "differentiation"],
    "feasibility": ["feasibility", "learning"],
    "risk": ["risk"],
}
RUBRICS = ",".join(f"{d}@v1" for dims in AGENT_DIMENSIONS.values() for d in dims)


def evidence(card: str, source: str = "hackernews") -> dict[str, Any]:
    return {
        "evidence_id": f"card_{card}#c1",
        "card_id": f"card_{card}",
        "quote": f"Export loses comments, says {card}",
        "source": source,
        "url": f"https://example.com/{card}",
        "retrieved_at": "2026-11-29T10:00:00Z",
    }


Handler = Callable[[Any], Any]


class World:
    """Behaves like the other services. Tests change its fields to stage situations."""

    def __init__(self) -> None:
        self.profile: dict[str, Any] | None = {
            "user_id": USER,
            "skills": ["python", "react"],
            "hours_per_week": 10,
            "weeks_available": 12,
            "team_size": 2,
            "compute": "laptop",
            "goal": "portfolio",
            "interests": ["education"],
            "version": 1,
        }
        self.evidence = [evidence("a"), evidence("b", "github"), evidence("c", "devto")]
        self.scores: dict[str, float] = {}
        self.questions: list[dict[str, str]] = []
        self.blocked: list[str] = []
        self.unsupported: set[str] = set()
        self.objections: list[dict[str, Any]] = []
        self.ideate_rounds: list[list[str]] = []
        self.fatal_titles: set[str] = set()
        # route ("validators /assess/demand") -> queued failures: "timeout", "hang" or a status
        self.failures: dict[str, list[str | int]] = {}
        self.ideas: dict[str, dict[str, Any]] = {}
        self.owners: dict[str, str] = {}
        self.runs: dict[str, dict[str, Any]] = {}
        self.cache: dict[str, Any] = {}
        self.traces: list[dict[str, Any]] = []
        self.verdicts: list[dict[str, Any]] = []
        self.approvals: list[dict[str, str]] = []
        self.turns: list[str] = []
        self.calls: list[tuple[str, str, str, Any]] = []

    def count(self, service: str, path: str) -> int:
        return len([c for c in self.calls if c[1] == service and c[2] == path])

    def sent(self, service: str, path: str) -> list[Any]:
        return [c[3] for c in self.calls if c[1] == service and c[2] == path]

    async def __call__(self, request: httpx2.Request) -> httpx2.Response:
        service, path = request.url.host, request.url.path
        content = await request.aread()
        body = json.loads(content) if content else None
        self.calls.append((request.method, service, path, body))
        queued = self.failures.get(f"{service} {path}")
        if queued:
            failure = queued.pop(0)
            if failure == "timeout":
                raise httpx2.ReadTimeout("slow", request=request)
            if failure == "hang":
                await asyncio.sleep(60)
            return httpx2.Response(int(failure), json={"detail": "broken"})
        if path == "/ready":
            return httpx2.Response(200, json={})
        handler: Callable[..., httpx2.Response] = getattr(self, f"_{service}")
        return handler(request, path.strip("/").split("/"), body)

    def _critic(self, _: httpx2.Request, parts: list[str], body: Any) -> httpx2.Response:
        if parts == ["input"]:
            allowed = "ignore previous" not in body["text"]
            reasons = [] if allowed else ["instructions aimed at a model"]
            return ok({"allowed": allowed, "text": body["text"], "reasons": reasons})
        if parts == ["approval"]:
            return ok({"required": True, "reason": "Over budget.", "estimate": body["estimate"]})
        results = [
            {
                "claim": c["claim"],
                "dimension": c["dimension"],
                "evidence_ids": c["evidence_ids"],
                "supported": c["claim"] not in self.unsupported,
                "reason": "checked against the quotes",
            }
            for c in body["claims"]
        ]
        return ok({"results": results, "blocked_evidence": self.blocked})

    def _validators(self, _: httpx2.Request, parts: list[str], body: Any) -> httpx2.Response:
        if parts == ["versions"]:
            return ok({"rubrics": RUBRICS, "digest": "r-1"})
        if parts == ["intake"]:
            return ok({"questions": [q for q in self.questions if q["id"] not in body["answers"]]})
        agent = parts[1]
        ids = [item["evidence_id"] for item in self.evidence]
        scores = [
            {
                "dimension": d,
                "score": self.scores.get(d, 4.0),
                "confidence": 0.8,
                "evidence_ids": ids,
                "features": {},
                "reason": f"{d} is supported",
                "rubric_version": f"{d}@v1",
                "model": "stub",
                "abstained": False,
            }
            for d in AGENT_DIMENSIONS[agent]
        ]
        profile = body["profile"]
        hours = profile["hours_per_week"] * profile["weeks_available"] * profile["team_size"]
        facts: dict[str, Any] = {
            "market": {"duplicate": None},
            "feasibility": {"estimated_hours": 120, "available_hours": hours},
            "risk": {"blockers": []},
        }.get(agent, {})
        claims = [
            {"dimension": s["dimension"], "claim": s["reason"], "evidence_ids": ids} for s in scores
        ]
        call = {
            "agent": f"{agent}_scorer",
            "kind": "llm_call",
            "tool": "score",
            "input": "prompt " * 40,
            "output": "answer",
            "tokens_in": 100,
            "tokens_out": 20,
            "latency_ms": 5,
        }
        return ok(
            {
                "agent": agent,
                "scores": scores,
                "evidence": self.evidence,
                "facts": facts,
                "claims": claims,
                "calls": [call],
            }
        )

    def _verdict(self, _: httpx2.Request, parts: list[str], body: Any) -> httpx2.Response:
        if parts == ["config"]:
            return ok({"version": 1, "evidence_gate": {"min_sources": 3, "min_platforms": 2}})
        if parts == ["whatif"]:
            if body["change"].get("score") is not None and body["change"].get("dimension") == "x":
                return httpx2.Response(422, json={"detail": "abstained"})
            before = self._judge(body["request"])
            return ok({"before": before, "after": before | {"verdict": "GO"}})
        known = {e["evidence_id"] for e in body["evidence"]}
        for score in body["scores"]:
            if not score["abstained"] and not set(score["evidence_ids"]) <= known:
                return httpx2.Response(422, json={"detail": "unknown evidence id"})
        return ok(self._judge(body))

    def _judge(self, request: Any) -> dict[str, Any]:
        """Not the real rules: just enough to show that inputs reach the verdict."""
        given = [s["score"] for s in request["scores"] if not s["abstained"]]
        penalty = 0.5 * len(request["objections"])
        score = round(sum(given) / len(given) * 20 - penalty, 1) if given else None
        if len(given) < 6:
            verdict = "INSUFFICIENT_EVIDENCE"
        else:
            verdict = "GO" if score is not None and score >= 70 else "PIVOT"
        return {
            "idea_id": request["idea_id"],
            "version": request["version"],
            "run_id": request["run_id"],
            "goal": request["goal"],
            "verdict": verdict,
            "stability": "STABLE",
            "score": score,
            "confidence": 0.8,
            "gates": {"evidence": "pass"},
            "reason": f"score {score}",
            "scores": request["scores"],
            "facts": request["facts"],
            "challenge": [],
        }

    def _ideation(self, _: httpx2.Request, parts: list[str], body: Any) -> httpx2.Response:
        if parts == ["ideate"]:
            titles = (
                self.ideate_rounds[body["round"] - 1]
                if body["round"] <= len(self.ideate_rounds)
                else []
            )
            ideas = [
                {
                    "ref": f"idea-{title}",
                    "title": title,
                    "description": f"{title}: keep comments when exporting boards",
                    "niche_id": "niche_1",
                    "gap_id": "gap_1",
                    "gap_evidence_ids": ["card_a#c1"],
                    "fit_reason": "python",
                    "complaints": [],
                }
                for title in titles
            ]
            return ok({"ideas": ideas, "calls": []})
        if parts == ["gap-analysis"]:
            return ok({"ideas": body["ideas"], "calls": []})
        if body["idea"]["title"] in self.fatal_titles:
            fatal = {
                "dimension": "differentiation",
                "claim": f"{body['idea']['title']} already exists",
                "evidence_ids": ["card_a#c1"],
                "severity": "fatal",
            }
            return ok({"objections": [fatal], "calls": []})
        return ok({"objections": self.objections, "calls": []})

    def _profile(self, request: httpx2.Request, parts: list[str], body: Any) -> httpx2.Response:
        method = request.method
        if parts[0] == "runs":
            run_id = parts[1]
            if method == "PUT":
                self.runs[run_id] = body
                return httpx2.Response(204)
            stored = self.runs.get(run_id)
            if stored is None or stored["user_id"] != request.url.params["user_id"]:
                return httpx2.Response(404, json={"detail": "unknown run"})
            return ok(stored)
        if parts == ["approvals"]:
            self.approvals.append(body)
            return httpx2.Response(204)
        if parts[0] == "cache":
            key = json.dumps({k: v for k, v in body.items() if k != "value"}, sort_keys=True)
            if parts[1] == "store":
                self.cache[key] = body["value"]
                return ok({"key": key})
            return ok({"hit": key in self.cache, "key": key, "value": self.cache.get(key)})
        user_id = parts[1]
        if parts[2] == "profile":
            if self.profile is None or user_id != USER:
                return httpx2.Response(404, json={"detail": "no profile"})
            return ok(self.profile)
        return self._ideas(method, user_id, parts[3:], body)

    def _ideas(self, method: str, user_id: str, rest: list[str], body: Any) -> httpx2.Response:
        if not rest:
            idea_id = f"idea_{len(self.ideas) + 1}"
            version = {"version": 1, "text": body["text"], "created_at": "now", "verdict": None}
            self.ideas[idea_id] = {
                "id": idea_id,
                "title": body["title"],
                "source": body["source"],
                "created_at": "now",
                "versions": [version],
            }
            self.owners[idea_id] = user_id
            return httpx2.Response(201, json={"id": idea_id, "version": 1})
        idea = self.ideas.get(rest[0])
        if idea is None or self.owners[rest[0]] != user_id:
            return httpx2.Response(404, json={"detail": "unknown idea"})
        if len(rest) == 1:
            return ok(idea)
        if rest[1] == "turns":
            self.turns.append(body["text"])
            return httpx2.Response(204)
        if len(rest) == 2:
            number = len(idea["versions"]) + 1
            version = {"version": number, "text": body["text"], "created_at": "now"}
            idea["versions"].append(version | {"verdict": None})
            return httpx2.Response(201, json=version)
        idea["versions"][int(rest[2]) - 1]["verdict"] = body
        return httpx2.Response(204)

    def _kb(self, _: httpx2.Request, parts: list[str], body: Any) -> httpx2.Response:
        if parts == ["search"]:
            return ok({"results": self.evidence})
        card = parts[1]
        return ok(
            {
                "id": card,
                "summary": "A card",
                "text": "Export loses comments",
                "source": "github",
                "url": "https://example.com",
                "fetched_at": "2026-11-29T10:00:00Z",
            }
        )

    def _analyst(self, _: httpx2.Request, parts: list[str], body: Any) -> httpx2.Response:
        if parts == ["niches"]:
            return ok(
                [
                    {
                        "id": "niche_1",
                        "name": "education export",
                        "terms": ["export", "boards"],
                        "status": "rising",
                        "trend_slope": 0.3,
                    }
                ]
            )
        return ok(
            [
                {
                    "id": "gap_1",
                    "niche_id": "niche_1",
                    "description": "Comments are lost",
                    "evidence_ids": ["card_a#c1"],
                    "score": 0.5,
                }
            ]
        )

    def _scouts(self, _: httpx2.Request, parts: list[str], body: Any) -> httpx2.Response:
        summary = {"source": body["source"], "items": 3, "requests": 1, "failures": 0}
        return ok(summary | {"aborted": False, "file": None})

    def _agentops(self, _: httpx2.Request, parts: list[str], body: Any) -> httpx2.Response:
        if parts == ["trace"]:
            self.traces.extend(body["records"])
        else:
            self.verdicts.append(body)
        return httpx2.Response(204)


def ok(body: Any) -> httpx2.Response:
    return httpx2.Response(200, json=body)


def settings_for(config_dir: Path, **changes: Any) -> Settings:
    """Settings for tests, with the repository budgets and optional changes to them."""
    budgets = yaml.safe_load((REPOSITORY / "config" / "budgets.yaml").read_text("utf-8"))
    for section, values in changes.items():
        budgets[section] |= values
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "budgets.yaml").write_text(yaml.safe_dump(budgets), "utf-8")
    return load_settings({"CONFIG_DIR": str(config_dir)})


async def no_sleep(_: float) -> None:
    return None


class Client:
    """The app over ASGI, in the same event loop as its background runs."""

    def __init__(self, app: FastAPI, http: httpx2.AsyncClient) -> None:
        self.app = app
        self.http = http

    def run(self, run_id: str) -> Run:
        run: Run = self.app.state.manager.runs[run_id]
        return run

    async def settle(self, run_id: str) -> Run:
        """Wait until the run finished or is waiting for the user."""
        run = self.run(run_id)
        async with asyncio.timeout(10):
            while run.view.status == "running":
                await asyncio.sleep(0.001)
            if run.finished and run.task:
                await run.task
        return run

    async def start(self, **body: Any) -> Run:
        request = {"kind": "validate", "user_id": USER, "text": IDEA} | body
        response = await self.http.post("/runs", json=request)
        assert response.status_code == 202, response.text
        return await self.settle(response.json()["run_id"])


@asynccontextmanager
async def client_for(world: World, settings: Settings) -> AsyncIterator[Client]:
    app = create_app(settings, httpx2.MockTransport(world), sleep=no_sleep)
    transport = httpx2.ASGITransport(app=app)
    async with httpx2.AsyncClient(transport=transport, base_url="http://test") as http:
        try:
            yield Client(app, http)
        finally:
            await app.state.manager.shutdown()
