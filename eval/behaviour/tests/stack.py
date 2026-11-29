"""Start the real services as processes and talk to them through the gateway."""

import os
import socket
import subprocess
import sys
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx2
import psycopg

ROOT = Path(__file__).resolve().parents[3]
SUPPORT = ROOT / "eval" / "behaviour" / "support"
SERVICES = (
    "profile",
    "verdict",
    "scorer",
    "validators",
    "critic",
    "ideation",
    "agentops",
    "orchestrator",
    "gateway",
)
PROFILE = {
    "skills": ["python", "react", "web"],
    "hours_per_week": 15,
    "weeks_available": 12,
    "team_size": 2,
    "compute": "laptop",
    "goal": "portfolio",
    "interests": ["export", "reports"],
}


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


@contextmanager
def throwaway_database() -> Iterator[str | None]:
    """A database of its own on the CI Postgres; None where there is no server."""
    server = os.environ.get("TEST_DATABASE_URL", "")
    if not server:
        yield None
        return
    name = f"e2e_{uuid.uuid4().hex}"
    with psycopg.connect(server, autocommit=True) as admin:
        admin.execute(f"CREATE DATABASE {name}".encode())
    try:
        base, _, query = server.partition("?")
        url = f"{base.rsplit('/', 1)[0]}/{name}"
        yield f"{url}?{query}" if query else url
    finally:
        with psycopg.connect(server, autocommit=True) as admin:
            admin.execute(f"DROP DATABASE {name} WITH (FORCE)".encode())


@dataclass
class Stack:
    urls: dict[str, str]
    logs: Path

    def log(self, service: str) -> str:
        return (self.logs / f"{service}.log").read_text("utf-8", "replace")


@contextmanager
def running_stack(world_url: str, work: Path, database_url: str | None) -> Iterator[Stack]:
    ports = {name: free_port() for name in SERVICES}
    urls = {name: f"http://127.0.0.1:{port}" for name, port in ports.items()}
    env = os.environ | {f"{name.upper()}_URL": url for name, url in urls.items()}
    env |= {
        "KB_URL": world_url,
        "ANALYST_URL": world_url,
        "SCOUTS_URL": world_url,
        "MODEL_URL": "",
        "FALLBACK_URL": "",
        "REDIS_URL": "",
        "CONFIG_DIR": str(ROOT / "config"),
        "RUBRICS_DIR": str(ROOT / "rubrics"),
        "PROMPTS_DIR": str(ROOT / "prompts"),
        "TRACE_DIR": str(work / "traces"),
        "AUTH_SECRET": uuid.uuid4().hex * 2,
        "AUTH_RATE_LIMIT": "1000",
        "RUN_RATE_LIMIT": "1000",
        "API_RATE_LIMIT": "100000",
        "PYTHONUNBUFFERED": "1",
    }
    # Only the scorer talks to a model; the others work without one
    extra = {"scorer": {"MODEL_URL": world_url, "MODEL_TIMEOUT_SECONDS": "2"}}
    if database_url:
        env["DATABASE_URL"] = database_url

    processes: list[subprocess.Popen[bytes]] = []
    stack = Stack(urls, work)
    try:
        for name in SERVICES:
            command = [sys.executable, "-m", "uvicorn", "src.main:app", "--port", str(ports[name])]
            service_env = env | extra.get(name, {})
            if name == "profile" and not database_url:
                command = [sys.executable, str(SUPPORT / "memory_profile.py"), str(ports[name])]
                service_env["PYTHONPATH"] = str(ROOT / "services" / "profile")
            with (work / f"{name}.log").open("wb") as output:
                processes.append(
                    subprocess.Popen(
                        command,
                        cwd=ROOT / "services" / name,
                        env=service_env,
                        stdout=output,
                        stderr=subprocess.STDOUT,
                    )
                )
        _wait_until_ready(stack, processes)
        yield stack
    finally:
        for process in processes:
            process.terminate()
        for process in processes:
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()


def _wait_until_ready(stack: Stack, processes: list[subprocess.Popen[bytes]]) -> None:
    waiting = dict(zip(SERVICES, processes, strict=True))
    deadline = time.monotonic() + 90
    problems: dict[str, str] = {}
    while waiting and time.monotonic() < deadline:
        for name, process in list(waiting.items()):
            if process.poll() is not None:
                raise RuntimeError(f"{name} stopped:\n{stack.log(name)[-3000:]}")
            try:
                response = httpx2.get(f"{stack.urls[name]}/ready", timeout=3)
            except httpx2.HTTPError as error:
                problems[name] = type(error).__name__
                continue
            if response.status_code == 200:
                del waiting[name]
            else:
                problems[name] = response.text
        time.sleep(0.3)
    if waiting:
        details = {name: problems.get(name) for name in waiting}
        raise RuntimeError(f"not ready in time: {details}")


class Student:
    """One signed up user of the public API."""

    def __init__(self, stack: Stack, profile: dict[str, Any] | None = None) -> None:
        self.http = httpx2.Client(base_url=stack.urls["gateway"], timeout=60)
        email = f"student-{uuid.uuid4().hex[:12]}@example.org"
        answer = self.post("/auth/register", {"email": email, "password": "correct horse battery"})
        self.http.headers["authorization"] = f"Bearer {answer['token']}"
        self.put("/profile", PROFILE | (profile or {}))

    def get(self, path: str, status: int = 200) -> Any:
        return self._checked(self.http.get(path), status)

    def post(self, path: str, body: dict[str, Any], status: int | None = None) -> Any:
        return self._checked(self.http.post(path, json=body), status)

    def put(self, path: str, body: dict[str, Any]) -> Any:
        return self._checked(self.http.put(path, json=body), 200)

    def _checked(self, response: httpx2.Response, status: int | None) -> Any:
        expected = response.status_code == status if status else response.status_code < 300
        assert expected, f"{response.request.url}: {response.status_code} {response.text}"
        return response.json() if response.content else None

    def finish(
        self,
        run_id: str,
        approve: bool = False,
        on_pause: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        """Follow a run to its end, answering questions and deciding approvals."""
        deadline = time.monotonic() + 150
        while time.monotonic() < deadline:
            view: dict[str, Any] = self.get(f"/runs/{run_id}")
            status = view["status"]
            if status in ("done", "failed"):
                return view
            if status.startswith("awaiting") and on_pause:
                on_pause(view)
            if status == "awaiting_answer":
                answers = {q["id"]: "Students who hand in project work" for q in view["questions"]}
                self.post(f"/runs/{run_id}/answer", {"answers": answers})
            elif status == "awaiting_approval":
                self.post(f"/runs/{run_id}/approve", {"approved": approve})
            time.sleep(0.2)
        raise AssertionError(f"run {run_id} did not finish")

    def validate(self, title: str, text: str, **options: Any) -> dict[str, Any]:
        started = self.post("/validate", {"title": title, "text": text})
        return self.finish(started["run_id"], **options)
