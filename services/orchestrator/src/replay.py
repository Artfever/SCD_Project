"""Re-run a stored run from its recorded exchanges, without any live service.

    python -m src.replay <run_id> --agentops http://agentops:8000
    python -m src.replay <run_id> --file trace.json

Exit code 0 when the replay reaches the same verdicts, 1 when it does not, 2 when the trace
cannot be used.
"""

import argparse
import asyncio
import json
import os
import sys
from collections import Counter
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import httpx2
from pydantic import ValidationError

from src.config import Settings, load_settings
from src.manager import JobSpec, RunManager, verdict_summary
from src.memo import Memo
from src.records import AssessResponse
from src.services import ServiceClient, encode

# Writes whose answer changes nothing, so they are not recorded
UNRECORDED = (("PUT", "profile", "/runs/"), ("POST", "agentops", "/trace"))


class ReplayError(Exception):
    """The trace cannot be replayed."""


@dataclass
class Exchange:
    route: tuple[str, str, str]
    sent: str
    output: dict[str, Any]
    used: bool = False


@dataclass
class ReplayReport:
    expected: list[dict[str, Any]]
    actual: list[dict[str, Any]]
    # Requests that differ from the recorded ones
    diverged: list[str] = field(default_factory=list)

    @property
    def matches(self) -> bool:
        verdict_changed = any("verdict/verdict" in route for route in self.diverged)
        return self.expected == self.actual and not verdict_changed


class ReplayTransport(httpx2.AsyncBaseTransport):
    def __init__(self, records: list[dict[str, Any]], urls: dict[str, str]) -> None:
        self.services = {httpx2.URL(url).netloc: name for name, url in urls.items()}
        self.diverged: list[str] = []
        self.exchanges = []
        for record in records:
            tool = str(record.get("tool") or "")
            if not tool.startswith("http:"):
                continue
            method, target = tool.removeprefix("http:").split(" ", 1)
            service, _, path = target.partition("/")
            self.exchanges.append(
                Exchange(
                    (method, service, f"/{path}"),
                    encode(json.loads(record["input"])),
                    json.loads(record["output"]),
                )
            )

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        service = self.services.get(request.url.netloc, request.url.host)
        route = (request.method, service, request.url.raw_path.decode().split("?")[0])
        for method, name, prefix in UNRECORDED:
            if (method, name) == route[:2] and route[2].startswith(prefix):
                return httpx2.Response(204)
        content = await request.aread()
        sent = encode(
            {
                "params": dict(request.url.params) or None,
                "json": json.loads(content) if content else None,
            }
        )
        open_ones = [e for e in self.exchanges if e.route == route and not e.used]
        found = next((e for e in open_ones if e.sent == sent), None)
        if found is None:
            self.diverged.append(f"{route[0]} {route[1]}{route[2]}")
            if not open_ones:
                return httpx2.Response(503, json={"detail": "not recorded"})
            found = open_ones[0]
        found.used = True
        if "error" in found.output:
            error = found.output["error"]
            if error == "invalid JSON":
                return httpx2.Response(200, content=b"not json")
            raise httpx2.ReadTimeout(str(error), request=request)
        body = found.output.get("body")
        if body is None:
            return httpx2.Response(int(found.output["status"]))
        return httpx2.Response(int(found.output["status"]), json=body)


def decisions(records: list[dict[str, Any]], tool: str) -> list[dict[str, Any]]:
    return [r for r in records if r.get("kind") == "decision" and r.get("tool") == tool]


async def replay(records: list[dict[str, Any]], settings: Settings) -> ReplayReport:
    records = sorted(records, key=lambda r: r["step_id"])
    started = decisions(records, "run_request")
    finished = decisions(records, "done") + decisions(records, "failed")
    if not started or not finished:
        raise ReplayError("replay needs the trace of a finished validate or discover run")
    try:
        spec = JobSpec.model_validate_json(started[0]["input"])
        memo = Memo(ttl=3600)
        for record in decisions(records, "memo"):
            memo.put(record["input"], AssessResponse.model_validate_json(record["output"]))
    except ValidationError as error:
        raise ReplayError(f"the trace is incomplete: {error}") from None
    answers = [json.loads(r["output"]) for r in decisions(records, "answers")]
    approvals = [r["output"] == "approved" for r in decisions(records, "approval")]

    async def no_wait(_: float) -> None:
        return None

    transport = ReplayTransport(records, dict(settings.urls))
    async with httpx2.AsyncClient(transport=transport) as client:
        metrics: Counter[str] = Counter()
        services = ServiceClient(settings.urls, client, sleep=no_wait, metrics=metrics)
        manager = RunManager(replace(settings, pause_timeout=30), services, metrics, memo)
        run = manager.launch(spec)
        answered = approved = 0
        async for event in run.stream(0, heartbeat=1):
            if event is None:
                continue
            # The recorded replies of the user are given back in order
            if event.type == "question" and run.view.status == "awaiting_answer":
                run.resume("awaiting_answer", answers[answered] if answered < len(answers) else {})
                answered += 1
            elif event.type == "approval_required" and run.view.status == "awaiting_approval":
                run.resume(
                    "awaiting_approval", approvals[approved] if approved < len(approvals) else False
                )
                approved += 1
        if run.task:
            await run.task
    return ReplayReport(
        expected=json.loads(finished[0]["output"]),
        actual=verdict_summary(run.view),
        diverged=transport.diverged,
    )


def read_records(run_id: str, file: Path | None, agentops: str) -> list[dict[str, Any]]:
    try:
        if file is None:
            response = httpx2.get(f"{agentops.rstrip('/')}/runs/{run_id}/trace", timeout=30)
            response.raise_for_status()
            document: Any = response.json()
        else:
            text = file.read_text("utf-8")
            try:
                document = json.loads(text)
            except json.JSONDecodeError:
                document = [json.loads(line) for line in text.splitlines() if line.strip()]
        records = document["records"] if isinstance(document, dict) else document
        return [r for r in records if r["run_id"] == run_id]
    except (OSError, ValueError, KeyError, TypeError, httpx2.HTTPError) as error:
        raise ReplayError(f"cannot read the trace: {error}") from None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Replay a stored run from its trace")
    parser.add_argument("run_id")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--agentops", help="agentops URL (default AGENTOPS_URL)")
    source.add_argument("--file", type=Path, help="trace as JSON or JSON lines")
    parser.add_argument("--config-dir", type=Path, help="folder with budgets.yaml")
    args = parser.parse_args(argv)

    settings = load_settings(os.environ)
    if args.config_dir:
        settings = replace(settings, config_dir=args.config_dir)
    try:
        records = read_records(args.run_id, args.file, args.agentops or settings.urls["agentops"])
        report = asyncio.run(replay(records, settings))
    except ReplayError as error:
        print(error, file=sys.stderr)
        return 2
    print(
        json.dumps(
            {
                "run_id": args.run_id,
                "matches": report.matches,
                "recorded": report.expected,
                "replayed": report.actual,
                "diverged": report.diverged,
            },
            indent=2,
        )
    )
    return 0 if report.matches else 1


if __name__ == "__main__":
    sys.exit(main())
