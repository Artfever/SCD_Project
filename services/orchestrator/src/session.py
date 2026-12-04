"""Everything one run needs: calls that are traced and charged, budget checks and pauses."""

import asyncio
from collections import Counter
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, ValidationError

from src.api import Approval, EventType
from src.budget import Budget
from src.config import Budgets, Estimate
from src.errors import BudgetExhaustedError, RunFailedError
from src.memo import Memo
from src.records import Call, CheckResponse, Claim, EvidenceItem, Question
from src.runs import Run
from src.services import Reply, ServiceClient, ServiceError, encode, path_for
from src.tracing import Tracer


class Versions(BaseModel):
    """What the verdict depends on besides the idea and the profile."""

    rubric_digest: str
    rubric_labels: dict[str, str]
    weights: str
    min_sources: int = 3
    min_platforms: int = 2

    def label(self, dimension: str) -> str:
        return self.rubric_labels.get(dimension, f"{dimension}@unknown")


def parse_calls(body: Any) -> list[Call]:
    raw = body.get("calls") if isinstance(body, dict) else None
    calls = []
    for item in raw or []:
        try:
            calls.append(Call.model_validate(item))
        except ValidationError:
            continue
    return calls


@dataclass
class Session:
    run: Run
    tracer: Tracer
    budget: Budget
    services: ServiceClient
    budgets: Budgets
    memo: Memo
    metrics: Counter[str]
    persist: Callable[[Run], Awaitable[None]]
    pause_timeout: float
    _versions: Versions | None = None
    _gate: asyncio.Lock = field(default_factory=asyncio.Lock)
    _blocked: set[str] = field(default_factory=set)
    _reported: Counter[tuple[str, str, int]] = field(default_factory=Counter)

    def __post_init__(self) -> None:
        # The view shows the live counters of the budget
        self.run.view.spent = self.budget.spent
        self.run.progress = self.progress

    def progress(self, agent: str, tool: str, tokens: int) -> None:
        """A call reported while its step is still running: charged and announced now."""
        self._reported[(agent, tool, tokens)] += 1
        self.budget.spend(tokens=tokens)
        self.emit("tool_call", agent, tool)

    @property
    def run_id(self) -> str:
        return self.run.view.run_id

    def emit(self, type: EventType, agent: str, message: str) -> None:
        self.run.emit(type, agent, message)

    def note_blocked(self, agent: str, evidence_ids: Iterable[str]) -> None:
        """Count each poisoned item once per run, whichever module caught it."""
        new = set(evidence_ids) - self._blocked
        if new:
            self._blocked |= new
            self.metrics["blocked_injections"] += len(new)
            self.tracer.add(agent, "decision", "blocked_injection", output=str(len(new)))

    def enter(self, agent: str, state: str, label: str | None = None) -> None:
        self.run.view.step = label or state
        self.tracer.enter(agent, state)

    async def call(
        self,
        service: str,
        method: str,
        path: str,
        *,
        body: Any = None,
        params: Mapping[str, str | int] | None = None,
        agent: str = "orchestrator",
        slow: bool = False,
        retry: bool = True,
    ) -> Reply:
        timeouts = self.budgets.timeouts_seconds
        return await self.services.request(
            service,
            method,
            path,
            body=body,
            params=params,
            timeout=timeouts.scoring if slow else timeouts.default,
            attempts=self.budgets.retries.attempts if retry else 1,
            tracer=self.tracer,
            agent=agent,
        )

    async def agent(
        self,
        name: str,
        message: str,
        service: str,
        path: str,
        body: Any = None,
        *,
        method: str = "POST",
        slow: bool = False,
        retry: bool = True,
    ) -> Any:
        """One agent step: announced, counted against the budget, its inner calls traced."""
        self.emit("step_started", name, message)
        tokens = 0
        try:
            reply = await self.call(
                service, method, path, body=body, agent=name, slow=slow, retry=retry
            )
            tokens = self._record_calls(name, parse_calls(reply.body), reply.step_id)
        except ServiceError:
            self.emit("step_finished", name, f"{message}: failed")
            raise
        finally:
            self.budget.spend(steps=1, tokens=tokens)
        self.emit("step_finished", name, f"{message}: done")
        return reply.body

    def _record_calls(self, agent: str, calls: list[Call], parent: int | None) -> int:
        total = 0
        for call in calls:
            tokens_in, tokens_out = call.tokens_in, call.tokens_out
            if call.kind == "llm_call" and not tokens_in and not tokens_out:
                # About four characters per token when the model does not report usage
                tokens_in, tokens_out = len(call.input) // 4, len(call.output) // 4
            seen = (call.agent or agent, call.tool or "", tokens_in + tokens_out)
            announced = self._reported[seen] > 0
            if announced:
                self._reported[seen] -= 1  # already charged and shown by progress()
            else:
                total += tokens_in + tokens_out
            # The validators clean a quote before the critic sees it, so their report counts too
            if call.tool == "sanitise":
                self.note_blocked(call.agent or agent, [call.input])
            self.tracer.add(
                call.agent or agent,
                call.kind,
                call.tool,
                input=call.input,
                output=call.output,
                parent=parent,
                tokens_in=tokens_in,
                tokens_out=tokens_out,
                cost_usd=round((tokens_in + tokens_out) / 1000 * self.budget.price, 6),
                latency_ms=call.latency_ms,
                retries=call.retries,
                model=call.model,
                cache_hit=call.cache_hit,
                error=call.error,
            )
            if call.tool and not announced:
                self.emit("tool_call", call.agent or agent, call.tool)
        return total

    async def guard(self, steps: int = 1, pages: int = 0) -> None:
        """Before spending: going over the budget needs the user's approval."""
        async with self._gate:
            reason = self.budget.exceeded_by(steps, pages)
            if reason is None:
                return
            estimate = self.budget.extension(steps, pages)
            message = f"The next step would go over the budget: {reason}."
            if not await self.approve("exceed_budget", estimate, message):
                self.metrics["budget_stops"] += 1
                raise BudgetExhaustedError(reason)
            self.budget.extend(estimate)

    async def approve(self, action: str, estimate: Estimate, reason: str) -> bool:
        """State the cost and wait for the user's decision."""
        self.metrics["approvals_requested"] += 1
        reason = await self._approval_reason(action, estimate, reason)
        self.run.view.approval = Approval(action=action, reason=reason, estimate=estimate)
        future = self.run.begin_pause("awaiting_approval")
        self.emit("approval_required", "orchestrator", reason)
        await self.persist(self.run)
        await self.tracer.flush()
        approved = bool(await self.run.wait(future, self.pause_timeout))
        decision = "approved" if approved else "declined"
        self.tracer.add("orchestrator", "decision", "approval", input=action, output=decision)
        await self.quietly(
            "profile",
            "POST",
            "/approvals",
            body={"run_id": self.run_id, "action": action, "decision": decision},
        )
        return approved

    async def _approval_reason(self, action: str, estimate: Estimate, fallback: str) -> str:
        limits = self.budget.limits
        body = {
            "action": action,
            "estimate": estimate.model_dump(),
            "spent": self.budget.spent.model_dump(),
            "budget": {
                "tokens": limits.max_tokens,
                "pages": limits.max_pages,
                "steps": limits.max_steps,
                "cost_usd": limits.max_cost_usd,
            },
        }
        try:
            reply = await self.call("critic", "POST", "/approval", body=body, agent="critic")
        except ServiceError:
            # Without the critic the approval is still required
            return fallback
        detail = reply.body.get("reason") if isinstance(reply.body, dict) else None
        return f"{fallback} {detail}" if detail else fallback

    async def ask(self, questions: list[Question]) -> dict[str, str]:
        """Pause until the user answers the clarifying questions."""
        self.run.view.questions = questions
        future = self.run.begin_pause("awaiting_answer")
        for question in questions:
            self.emit("question", "intake", question.question)
        await self.persist(self.run)
        await self.tracer.flush()
        answers: dict[str, str] = await self.run.wait(future, self.pause_timeout)
        self.tracer.add("intake", "decision", "answers", output=encode(answers))
        return answers

    async def quietly(
        self, service: str, method: str, path: str, *, body: Any = None, retry: bool = False
    ) -> bool:
        """A write whose failure must not end the run."""
        try:
            await self.call(service, method, path, body=body, retry=retry)
        except ServiceError:
            return False
        return True

    async def versions(self) -> Versions:
        if self._versions is None:
            try:
                rubrics = (await self.call("validators", "GET", "/versions")).body
                config = (await self.call("verdict", "GET", "/config")).body
                labels = {
                    label.split("@")[0].strip(): label.strip()
                    for label in str(rubrics["rubrics"]).split(",")
                    if label.strip()
                }
                gate = config.get("evidence_gate", {})
                self._versions = Versions(
                    rubric_digest=str(rubrics["digest"]),
                    rubric_labels=labels,
                    weights=str(config["version"]),
                    min_sources=gate.get("min_sources", 3),
                    min_platforms=gate.get("min_platforms", 2),
                )
            except (ServiceError, KeyError, TypeError, AttributeError, ValidationError):
                raise RunFailedError(
                    "The scoring rules could not be read. Please try again."
                ) from None
        return self._versions

    async def resolve_evidence(self, ids: Iterable[str], evidence: dict[str, EvidenceItem]) -> None:
        """Add evidence items the knowledge base holds but no agent returned."""
        missing: dict[str, list[str]] = {}
        for evidence_id in ids:
            if evidence_id not in evidence:
                missing.setdefault(evidence_id.split("#")[0], []).append(evidence_id)
        for card_id, wanted in sorted(missing.items()):
            try:
                card = (await self.call("kb", "GET", path_for("/cards/{}", card_id))).body
                for evidence_id in wanted:
                    evidence[evidence_id] = EvidenceItem(
                        evidence_id=evidence_id,
                        card_id=card_id,
                        quote=f"{card.get('summary', '')} {card.get('text', '')}".strip()[:2000],
                        source=card.get("source", ""),
                        url=card.get("url", ""),
                        retrieved_at=card.get("fetched_at", ""),
                    )
            except (ServiceError, AttributeError, ValidationError):
                continue

    async def check_claims(
        self,
        claims: list[Claim],
        evidence: dict[str, EvidenceItem],
        also: Iterable[str] = (),
        computed: Mapping[str, Mapping[str, object]] | None = None,
    ) -> CheckResponse | None:
        """Ask the critic. None when it cannot be asked, so nothing counts as supported.

        `computed` maps the text of a scorer's own claim to the values behind it.
        """
        computed = computed or {}
        ids = {i for claim in claims for i in claim.evidence_ids} | set(also)
        await self.resolve_evidence(sorted(ids), evidence)
        if not claims:
            return CheckResponse()
        await self.guard()
        body = {
            "claims": [
                claim.model_dump(exclude={"supported"})
                | ({"computed": computed[claim.claim]} if claim.claim in computed else {})
                for claim in claims
            ],
            "evidence": [
                {"evidence_id": i, "quote": evidence[i].quote} for i in sorted(ids) if i in evidence
            ],
        }
        try:
            answer = await self.agent("critic", "Checking claims", "critic", "/check", body)
            response = CheckResponse.model_validate(answer)
        except (ServiceError, ValidationError):
            self.metrics["agent_failures"] += 1
            return None
        self.note_blocked("critic", response.blocked_evidence)
        return response
