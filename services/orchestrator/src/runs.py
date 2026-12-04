"""One run: its view, its event log for live progress, and the pauses that wait for the user."""

import asyncio
import time
from collections.abc import AsyncIterator, Callable
from typing import Any

from pydantic import BaseModel

from src.api import Event, EventType, RunStatus, RunView
from src.errors import ConflictError, RunFailedError
from src.records import Claim, VerdictRequest
from src.tracing import now

MAX_EVENTS = 500


class CacheIdentity(BaseModel):
    """What M2 needs to build the verdict cache key."""

    user_id: str
    profile_version: int
    rubric_version: str
    weights_version: str
    subject: str


class StoredVerdict(BaseModel):
    """Everything needed to challenge or change a verdict later, even after a restart."""

    request: VerdictRequest
    evidence: list[dict[str, Any]] = []
    claims: list[Claim] = []
    cache: CacheIdentity
    title: str
    text: str
    answers: dict[str, str] = {}
    niche: str | None = None


def verdict_key(idea_id: str, version: int) -> str:
    return f"{idea_id}:{version}"


class Run:
    def __init__(self, view: RunView, user_id: str) -> None:
        self.view = view
        self.user_id = user_id
        self.events: list[Event] = []
        self.verdicts: dict[str, StoredVerdict] = {}
        self.task: asyncio.Task[None] | None = None
        # Set by the session that executes this run
        self.progress: Callable[[str, str, int], None] | None = None
        self.started = time.monotonic()
        self._changed = asyncio.Event()
        self._waiting: tuple[RunStatus, asyncio.Future[Any]] | None = None
        self._closed = False

    @property
    def finished(self) -> bool:
        return self._closed

    def emit(self, type: EventType, agent: str, message: str) -> None:
        seq = self.events[-1].seq + 1 if self.events else 1
        spent = self.view.spent.model_copy()
        self.events.append(
            Event(seq=seq, type=type, agent=agent, message=message, spent=spent, ts=now())
        )
        del self.events[:-MAX_EVENTS]
        if type in ("done", "failed"):
            self._closed = True
        self._wake()

    def close(self) -> None:
        self._closed = True
        self._wake()

    def _wake(self) -> None:
        changed, self._changed = self._changed, asyncio.Event()
        changed.set()

    async def stream(self, after: int, heartbeat: float) -> AsyncIterator[Event | None]:
        """Events after `after` as they happen; None when it is time for a heartbeat."""
        last = after
        while True:
            changed, closed = self._changed, self._closed
            for event in [event for event in self.events if event.seq > last]:
                last = event.seq
                yield event
            if closed:
                return
            try:
                async with asyncio.timeout(heartbeat):
                    await changed.wait()
            except TimeoutError:
                yield None

    def begin_pause(self, status: RunStatus) -> asyncio.Future[Any]:
        future: asyncio.Future[Any] = asyncio.get_running_loop().create_future()
        self._waiting = (status, future)
        self.view.status = status
        return future

    async def wait(self, future: asyncio.Future[Any], timeout: float) -> Any:
        try:
            async with asyncio.timeout(timeout):
                return await future
        except TimeoutError:
            raise RunFailedError("The run waited too long for a reply and was stopped.") from None
        finally:
            self._waiting = None

    def ensure_waiting(self, status: RunStatus) -> None:
        if self._waiting is None or self._waiting[0] != status or self._waiting[1].done():
            raise ConflictError("the run is not waiting for this")

    def resume(self, status: RunStatus, value: Any) -> None:
        self.ensure_waiting(status)
        assert self._waiting is not None
        self.view.status = "running"
        self.view.questions = []
        self.view.approval = None
        self._waiting[1].set_result(value)

    def snapshot(self) -> dict[str, Any]:
        return {
            "view": self.view.model_dump(mode="json"),
            "events": [event.model_dump(mode="json") for event in self.events],
            "verdicts": {k: v.model_dump(mode="json") for k, v in self.verdicts.items()},
        }

    @classmethod
    def restore(cls, user_id: str, snapshot: dict[str, Any]) -> "Run":
        run = cls(RunView.model_validate(snapshot["view"]), user_id)
        run.events = [Event.model_validate(event) for event in snapshot.get("events", [])]
        run.verdicts = {
            key: StoredVerdict.model_validate(value)
            for key, value in snapshot.get("verdicts", {}).items()
        }
        return run
