"""The system as a student uses it: the public gateway API (contracts/API.md)."""

import secrets
import time
from collections.abc import Callable
from typing import Any

import httpx2

from src.labelled import LabelledIdea

RunView = dict[str, Any]

# The gateway limits how fast one user may start runs
MAX_RATE_LIMIT_WAITS = 30


class GatewayError(Exception):
    """The gateway could not be reached or gave an unusable answer."""


class RejectedInput(GatewayError):
    """The input rail or validation refused the idea."""


class Gateway:
    def __init__(
        self,
        http: httpx2.Client,
        run_timeout: float = 600,
        poll_seconds: float = 1.0,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.http = http
        self.run_timeout = run_timeout
        self.poll_seconds = poll_seconds
        self._sleep = sleep
        self._clock = clock

    def register(self) -> None:
        """A fresh account per evaluation, so no cached verdict of an earlier run is reused."""
        account = {
            "email": f"eval-{secrets.token_hex(6)}@example.com",
            "password": secrets.token_urlsafe(24),
        }
        token = self._call("POST", "/auth/register", json=account)["token"]
        self.http.headers["Authorization"] = f"Bearer {token}"

    def validate(self, idea: LabelledIdea, text: str) -> RunView:
        """Set the idea's profile, start a run and follow it to its end."""
        self._call("PUT", "/profile", json=idea.profile.model_dump())
        started = self._call("POST", "/validate", json={"title": idea.title, "text": text})
        return self._follow(str(started["run_id"]), idea.answers)

    def trace(self, run_id: str) -> list[dict[str, Any]]:
        records = self._call("GET", f"/runs/{run_id}/trace")["records"]
        return list(records)

    def _follow(self, run_id: str, answers: dict[str, str]) -> RunView:
        deadline = self._clock() + self.run_timeout
        while True:
            view: RunView = self._call("GET", f"/runs/{run_id}")
            status = view["status"]
            if status in ("done", "failed"):
                return view
            if status == "awaiting_answer":
                replies = {
                    q["id"]: answers.get(q["id"]) or answers.get("*") or "Not decided yet."
                    for q in view["questions"]
                }
                self._call("POST", f"/runs/{run_id}/answer", json={"answers": replies})
            elif status == "awaiting_approval":
                # Declining keeps every evaluation run inside the normal budget
                self._call("POST", f"/runs/{run_id}/approve", json={"approved": False})
            if self._clock() > deadline:
                raise GatewayError(f"run {run_id} did not finish in {self.run_timeout:.0f} s")
            self._sleep(self.poll_seconds)

    def _call(self, method: str, path: str, **options: Any) -> Any:
        for _ in range(MAX_RATE_LIMIT_WAITS):
            try:
                response = self.http.request(method, path, **options)
            except httpx2.HTTPError as error:
                raise GatewayError(f"{method} {path}: {type(error).__name__}") from error
            if response.status_code != 429:
                break
            retry_after = response.headers.get("retry-after", "")
            self._sleep(float(retry_after) if retry_after.isdigit() else 5.0)
        # 409: the run moved on between reading it and answering
        if response.status_code == 409:
            return {}
        if response.status_code == 422 and path == "/validate":
            raise RejectedInput(response.text[:300])
        if not response.is_success:
            raise GatewayError(f"{method} {path}: {response.status_code} {response.text[:300]}")
        try:
            return response.json()
        except ValueError as error:
            raise GatewayError(f"{method} {path}: not JSON") from error
