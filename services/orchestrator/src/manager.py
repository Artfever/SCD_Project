"""Create, run, resume, find and persist runs."""

import asyncio
import logging
import time
import uuid
from collections import Counter, OrderedDict
from typing import Any, Literal

from pydantic import BaseModel, ValidationError

from src.api import RunView, StartRequest
from src.budget import Budget
from src.config import Budgets, Settings, load_budgets
from src.discover import DiscoverFlow, DiscoverJob
from src.errors import (
    BudgetExhaustedError,
    NotFoundError,
    ProfileRequiredError,
    RejectedError,
    RunFailedError,
    TooManyRunsError,
    UnavailableError,
)
from src.memo import Memo
from src.records import Profile
from src.runs import Run, verdict_key
from src.services import ServiceClient, ServiceError, encode, path_for
from src.session import Session
from src.tracing import Tracer
from src.validate import ValidateFlow, ValidateJob

log = logging.getLogger("orchestrator")

RESTARTED = "The service restarted before this run finished. Please start it again."


class JobSpec(BaseModel):
    """Everything a run starts from. It is traced, so a run can be replayed."""

    run_id: str
    kind: Literal["validate", "discover"]
    validate_job: ValidateJob | None = None
    discover_job: DiscoverJob | None = None

    @property
    def user_id(self) -> str:
        job = self.validate_job or self.discover_job
        assert job is not None
        return job.profile.user_id


def new_run_id() -> str:
    return f"run_{uuid.uuid4().hex[:20]}"


def verdict_summary(view: RunView) -> list[dict[str, Any]]:
    """The outcome of a run in a form two runs can be compared by."""
    verdicts = [view.verdict] if view.kind == "validate" else [i.verdict for i in view.ideas]
    keys = ("verdict", "stability", "score", "confidence", "gates")
    return [{key: v.get(key) for key in keys} for v in verdicts if v]


class RunManager:
    def __init__(
        self,
        settings: Settings,
        services: ServiceClient,
        metrics: Counter[str],
        memo: Memo | None = None,
    ) -> None:
        self.settings = settings
        self.services = services
        self.metrics = metrics
        self.memo = memo or Memo(settings.memo_ttl)
        self.runs: OrderedDict[str, Run] = OrderedDict()
        self.locks: dict[str, asyncio.Lock] = {}
        self._budgets: Budgets | None = None
        # Counted from the check to the launch, so parallel requests cannot pass the limit
        self._starting: Counter[str] = Counter()

    @property
    def budgets(self) -> Budgets:
        if self._budgets is None:
            try:
                self._budgets = load_budgets(self.settings.config_dir)
            except (OSError, ValueError) as error:
                log.error("budgets cannot be loaded: %s", error)
                raise UnavailableError("budgets are not configured") from None
            self.services.backoff = self._budgets.retries.backoff_seconds
        return self._budgets

    def active(self) -> list[Run]:
        return [run for run in self.runs.values() if not run.finished]

    async def request(
        self, service: str, method: str, path: str, *, body: Any = None, retry: bool = True
    ) -> Any:
        """A call outside any run: not traced and not charged."""
        budgets = self.budgets
        reply = await self.services.request(
            service,
            method,
            path,
            body=body,
            timeout=budgets.timeouts_seconds.default,
            attempts=budgets.retries.attempts if retry else 1,
        )
        return reply.body

    async def check_input(self, text: str, short: bool = False) -> str:
        """The input rail: returns the text with private data redacted, or rejects it.

        `short` is for a niche, title or answer, which may be a word or two."""
        try:
            answer = await self.request(
                "critic", "POST", "/input", body={"text": text, "short": short}
            )
            allowed, cleaned = bool(answer["allowed"]), str(answer["text"])
            reasons = answer.get("reasons") or []
        except (ServiceError, KeyError, TypeError):
            raise UnavailableError("the input check is unavailable") from None
        if not allowed:
            raise RejectedError("; ".join(map(str, reasons)) or "this text is not accepted")
        return cleaned

    async def profile(self, user_id: str) -> Profile:
        try:
            answer = await self.request("profile", "GET", path_for("/users/{}/profile", user_id))
            return Profile.model_validate(answer)
        except ServiceError as error:
            if error.status == 404:
                raise ProfileRequiredError("profile required") from None
            raise UnavailableError("the profile service is unavailable") from None
        except ValidationError:
            raise ProfileRequiredError("profile required") from None

    async def idea(self, user_id: str, idea_id: str) -> dict[str, Any]:
        try:
            answer = await self.request(
                "profile", "GET", path_for("/users/{}/ideas/{}", user_id, idea_id)
            )
        except ServiceError as error:
            if error.status == 404:
                raise NotFoundError("unknown idea") from None
            raise UnavailableError("the profile service is unavailable") from None
        if not isinstance(answer, dict) or not answer.get("versions"):
            raise NotFoundError("unknown idea")
        return answer

    async def new_version(self, user_id: str, idea_id: str, text: str) -> int:
        path = path_for("/users/{}/ideas/{}/versions", user_id, idea_id)
        try:
            answer = await self.request("profile", "POST", path, body={"text": text}, retry=False)
            return int(answer["version"])
        except (ServiceError, KeyError, TypeError, ValueError):
            raise UnavailableError("the idea could not be saved") from None

    def reserve(self, user_id: str) -> None:
        """Refuse a run that would pass the limits; release() when it is launched or failed."""
        active = self.active()
        mine = sum(run.user_id == user_id for run in active) + self._starting[user_id]
        if mine >= self.settings.max_runs_per_user:
            raise TooManyRunsError("you already have the maximum number of runs in progress")
        if len(active) + self._starting.total() >= self.settings.max_active_runs:
            raise TooManyRunsError("the service is busy, please try again shortly")
        self._starting[user_id] += 1

    def release(self, user_id: str) -> None:
        self._starting[user_id] -= 1

    async def start(self, request: StartRequest) -> Run:
        budgets = self.budgets
        profile = await self.profile(request.user_id)
        self.reserve(request.user_id)
        try:
            if request.kind == "validate":
                spec = JobSpec(
                    run_id=new_run_id(),
                    kind="validate",
                    validate_job=await self._validate_job(request, profile),
                )
            else:
                niche = await self.check_input(request.niche, short=True) if request.niche else None
                limit = budgets.discover.max_ideas
                spec = JobSpec(
                    run_id=new_run_id(),
                    kind="discover",
                    discover_job=DiscoverJob(
                        profile=profile, niche=niche, count=min(request.count or limit, limit)
                    ),
                )
            return self.launch(spec)
        finally:
            self.release(request.user_id)

    async def _validate_job(self, request: StartRequest, profile: Profile) -> ValidateJob:
        user_id = request.user_id
        text = await self.check_input(request.text) if request.text else None
        if request.idea_id:
            idea = await self.idea(user_id, request.idea_id)
            latest = max(idea["versions"], key=lambda v: v["version"])
            version = int(latest["version"])
            if text and text != latest["text"]:
                version = await self.new_version(user_id, request.idea_id, text)
            return ValidateJob(
                idea_id=request.idea_id,
                version=version,
                title=str(idea["title"]),
                text=text or str(latest["text"]),
                profile=profile,
            )
        if text is None:
            raise RejectedError("text or idea_id is required")
        title = await self.check_input(request.title, short=True) if request.title else ""
        title = title.strip() or text.splitlines()[0][:80]
        try:
            created = await self.request(
                "profile",
                "POST",
                path_for("/users/{}/ideas", user_id),
                body={"title": title, "source": "own", "text": text},
                retry=False,
            )
            idea_id, version = str(created["id"]), int(created["version"])
        except (ServiceError, KeyError, TypeError, ValueError):
            raise UnavailableError("the idea could not be saved") from None
        return ValidateJob(
            idea_id=idea_id, version=version, title=title, text=text, profile=profile
        )

    def session(self, run: Run) -> Session:
        budgets = self.budgets
        return Session(
            run=run,
            tracer=Tracer(run.view.run_id, self._send_trace),
            budget=Budget(budgets.run, budgets.price_per_1k_tokens_usd),
            services=self.services,
            budgets=budgets,
            memo=self.memo,
            metrics=self.metrics,
            persist=self.persist,
            pause_timeout=self.settings.pause_timeout,
        )

    def launch(self, spec: JobSpec) -> Run:
        view = RunView(run_id=spec.run_id, kind=spec.kind)
        if spec.validate_job:
            view.idea_id, view.version = spec.validate_job.idea_id, spec.validate_job.version
        run = Run(view, spec.user_id)
        self.remember(run)
        self.metrics["runs"] += 1
        run.task = asyncio.create_task(self._execute(self.session(run), spec))
        return run

    async def _execute(self, session: Session, spec: JobSpec) -> None:
        session.tracer.add("orchestrator", "decision", "run_request", input=spec.model_dump_json())
        error: str | None = None
        try:
            await self._flow(session, spec)
        except RunFailedError as failure:
            error = str(failure)
        except BudgetExhaustedError:
            error = "Stopped: the run reached its budget and going over it was declined."
        except asyncio.CancelledError:
            await self.finish(session, "The run was interrupted. Please start it again.")
            raise
        except Exception:
            log.exception("run %s failed", spec.run_id)
            error = "The run failed because of an internal error."
        await self.finish(session, error)

    async def _flow(self, session: Session, spec: JobSpec) -> None:
        view = session.run.view
        if spec.validate_job:
            outcome = await ValidateFlow(session, spec.validate_job).run()
            view.verdict = outcome.verdict
            view.evidence = outcome.stored.evidence
            view.claims = outcome.stored.claims
            view.cache_hit = outcome.cache_hit
            view.error = outcome.save_error
            key = verdict_key(spec.validate_job.idea_id, spec.validate_job.version)
            session.run.verdicts[key] = outcome.stored
        else:
            assert spec.discover_job is not None
            await DiscoverFlow(session, spec.discover_job).run()

    async def finish(self, session: Session, error: str | None) -> None:
        run, view = session.run, session.run.view
        status: Literal["done", "failed"] = "failed" if error else "done"
        view.status, view.step = status, status
        view.questions, view.approval = [], None
        if error:
            view.error = error
            self.metrics["runs_failed"] += 1
        session.tracer.parent = None
        session.tracer.add(
            "orchestrator",
            "decision",
            status,
            output=encode(verdict_summary(view)),
            error=error,
        )
        run.emit(status, "orchestrator", error or "Finished")
        await self.persist(run)
        await session.tracer.flush()

    def remember(self, run: Run) -> None:
        self.runs[run.view.run_id] = run
        finished = [key for key, value in self.runs.items() if value.finished]
        for key in finished[: max(0, len(finished) - self.settings.max_finished_runs)]:
            del self.runs[key]

    async def persist(self, run: Run) -> None:
        """Save the run view to M2. A failure only costs history after a restart."""
        body = {
            "user_id": run.user_id,
            "status": run.view.status,
            "cost_usd": run.view.spent.cost_usd,
            "latency_ms": int((time.monotonic() - run.started) * 1000),
            "snapshot": run.snapshot(),
        }
        try:
            await self.request("profile", "PUT", path_for("/runs/{}", run.view.run_id), body=body)
        except (ServiceError, UnavailableError) as error:
            log.warning("run %s was not saved: %s", run.view.run_id, error)

    async def _send_trace(self, records: list[dict[str, object]]) -> None:
        await self.request("agentops", "POST", "/trace", body={"records": records}, retry=False)

    async def get(self, run_id: str, user_id: str) -> Run:
        """The run of this user, from memory or from M2. Anyone else's run does not exist."""
        run = self.runs.get(run_id)
        if run is None:
            run = await self._load(run_id, user_id)
        if run.user_id != user_id:
            raise NotFoundError("unknown run")
        return run

    async def _load(self, run_id: str, user_id: str) -> Run:
        path = path_for("/runs/{}", run_id)
        try:
            reply = await self.services.request(
                "profile",
                "GET",
                path,
                params={"user_id": user_id},
                timeout=self.budgets.timeouts_seconds.default,
            )
            if reply.body["user_id"] != user_id:
                raise NotFoundError("unknown run")
            run = Run.restore(user_id, reply.body["snapshot"])
        except ServiceError as error:
            if error.status == 404:
                raise NotFoundError("unknown run") from None
            raise UnavailableError("the profile service is unavailable") from None
        except (KeyError, TypeError, ValueError):
            raise NotFoundError("unknown run") from None
        # Another request may have loaded it while this one waited
        if run_id in self.runs:
            return self.runs[run_id]
        interrupted = run.view.status not in ("done", "failed")
        if interrupted:
            run.view.status, run.view.step, run.view.error = "failed", "failed", RESTARTED
            run.view.questions, run.view.approval = [], None
            run.emit("failed", "orchestrator", RESTARTED)
        run.close()
        self.remember(run)
        if interrupted:
            await self.persist(run)
        return run

    def progress(self, run_id: str, agent: str, tool: str, tokens: int) -> None:
        run = self.runs.get(run_id)
        if run and run.progress and not run.finished:
            run.progress(agent, tool, tokens)

    async def answer(self, run_id: str, user_id: str, answers: dict[str, str]) -> Run:
        run = await self.get(run_id, user_id)
        run.ensure_waiting("awaiting_answer")
        asked = {question.id for question in run.view.questions}
        if not answers.keys() <= asked:
            raise RejectedError("an answer does not match any question")
        cleaned = {
            key: await self.check_input(value, short=True) if value.strip() else ""
            for key, value in answers.items()
        }
        run.resume("awaiting_answer", cleaned)
        return run

    async def approve(self, run_id: str, user_id: str, approved: bool) -> Run:
        run = await self.get(run_id, user_id)
        run.resume("awaiting_approval", approved)
        return run

    async def shutdown(self) -> None:
        tasks = [run.task for run in self.runs.values() if run.task and not run.task.done()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
