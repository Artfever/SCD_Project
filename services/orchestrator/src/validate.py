"""The Validate workflow as a state machine.

intake -> evidence -> scoring -> (deep_search) -> challenge -> verdict -> store -> done,
and evidence -> store when the verdict is cached. The verdict always comes from M11.
"""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ValidationError

from src.errors import RunFailedError
from src.evidence import (
    cited_ids,
    computed_values,
    consistent,
    platforms_and_sources,
    refs,
    restrict,
    supported,
)
from src.machine import drive
from src.memo import assess_key
from src.records import (
    AGENTS,
    AssessResponse,
    Claim,
    DimensionScore,
    Duplicate,
    EvidenceItem,
    Facts,
    Objection,
    Profile,
    Question,
    SkepticObjection,
    SkepticResponse,
    VerdictRecord,
    VerdictRequest,
)
from src.runs import CacheIdentity, StoredVerdict
from src.services import ServiceError, encode, path_for
from src.session import Session, Versions

SCOUT_SOURCES = ("hackernews", "github", "devto")
SKEPTIC_EVIDENCE = 20


class State(StrEnum):
    INTAKE = "intake"
    EVIDENCE = "evidence"
    SCORING = "scoring"
    DEEP_SEARCH = "deep_search"
    CHALLENGE = "challenge"
    VERDICT = "verdict"
    STORE = "store"
    DONE = "done"


TRANSITIONS: dict[State, frozenset[State]] = {
    State.INTAKE: frozenset({State.EVIDENCE}),
    State.EVIDENCE: frozenset({State.SCORING, State.STORE}),
    State.SCORING: frozenset({State.DEEP_SEARCH, State.CHALLENGE}),
    State.DEEP_SEARCH: frozenset({State.CHALLENGE}),
    State.CHALLENGE: frozenset({State.VERDICT}),
    State.VERDICT: frozenset({State.STORE}),
    State.STORE: frozenset({State.DONE}),
}


class ValidateJob(BaseModel):
    idea_id: str
    version: int
    title: str
    text: str
    profile: Profile
    niche: str | None = None
    # A build estimate the user stated in a what-if, used instead of the computed one
    estimated_hours: float | None = None
    answers: dict[str, str] = {}
    ask_questions: bool = True
    allow_deep_search: bool = True


@dataclass
class Outcome:
    verdict: VerdictRecord
    stored: StoredVerdict
    cache_hit: bool
    save_error: str | None = None


class ValidateFlow:
    def __init__(self, session: Session, job: ValidateJob, label: str = "") -> None:
        self.session = session
        self.job = job.model_copy(deep=True)
        self.label = label
        self.visited: list[State] = []
        self.assessed: dict[str, AssessResponse] = {}
        self.evidence: dict[str, EvidenceItem] = {}
        self.identity: CacheIdentity | None = None
        self.request: VerdictRequest | None = None
        self.claims: list[Claim] = []
        self.record: VerdictRecord | None = None
        self.cache_hit = False
        self.cacheable = True
        self.save_error: str | None = None

    async def run(self) -> Outcome:
        handlers: dict[State, Callable[[], Awaitable[State]]] = {
            State.INTAKE: self._intake,
            State.EVIDENCE: self._evidence,
            State.SCORING: self._scoring,
            State.DEEP_SEARCH: self._deep_search,
            State.CHALLENGE: self._challenge,
            State.VERDICT: self._verdict,
            State.STORE: self._store,
        }
        self.visited = await drive(State.INTAKE, State.DONE, handlers, TRANSITIONS, self._on_enter)
        assert self.record is not None
        return Outcome(self.record, self._stored(), self.cache_hit, self.save_error)

    def _on_enter(self, state: State) -> None:
        label = f"{self.label}: {state}" if self.label else str(state)
        self.session.enter("orchestrator", str(state), label)

    def _idea(self) -> dict[str, str]:
        return {"title": self.job.title, "description": self.job.text}

    def _stored(self) -> StoredVerdict:
        assert self.request is not None and self.identity is not None
        ids = {ref.evidence_id for ref in self.request.evidence}
        return StoredVerdict(
            request=self.request,
            evidence=[e.model_dump() for i, e in self.evidence.items() if i in ids],
            claims=self.claims,
            cache=self.identity,
            title=self.job.title,
            text=self.job.text,
            answers=self.job.answers,
            niche=self.job.niche,
        )

    async def _intake(self) -> State:
        if not self.job.ask_questions:
            return State.EVIDENCE
        session, job = self.session, self.job
        await session.guard()
        body = {
            "idea": self._idea(),
            "profile": job.profile.model_dump(),
            "answers": job.answers,
        }
        try:
            answer = await session.agent(
                "intake", "Reading the idea", "validators", "/intake", body
            )
            questions = [Question.model_validate(q) for q in answer["questions"]]
        except (ServiceError, ValidationError, KeyError, TypeError):
            # Questions only refine a verdict; scoring reports a validator outage itself
            session.metrics["agent_failures"] += 1
            return State.EVIDENCE
        open_questions = [q for q in questions if q.id not in job.answers]
        if open_questions:
            answers = await session.ask(open_questions)
            job.answers = job.answers | answers
            for question in open_questions:
                if question.id in answers:
                    await self._turn("system", question.question)
                    await self._turn("user", answers[question.id])
        return State.EVIDENCE

    async def _turn(self, role: str, text: str) -> None:
        path = path_for("/users/{}/ideas/{}/turns", self.job.profile.user_id, self.job.idea_id)
        await self.session.quietly("profile", "POST", path, body={"role": role, "text": text})

    async def _evidence(self) -> State:
        """Evidence is only gathered when no verdict for these inputs and rules is cached."""
        session, job = self.session, self.job
        versions = await session.versions()
        subject = encode(
            {
                "title": job.title,
                "text": job.text,
                "answers": job.answers,
                "niche": job.niche,
                "estimated_hours": job.estimated_hours,
                # What-ifs override hours without raising the profile version
                "profile": job.profile.model_dump(exclude={"user_id", "version"}),
            }
        )
        self.identity = CacheIdentity(
            user_id=job.profile.user_id,
            profile_version=job.profile.version,
            rubric_version=versions.rubric_digest,
            weights_version=versions.weights,
            subject=subject,
        )
        try:
            reply = await session.call(
                "profile",
                "POST",
                "/cache/lookup",
                body={"kind": "verdict", **self.identity.model_dump()},
            )
            if reply.body["hit"]:
                self._use_cached(reply.body["value"])
                return State.STORE
            # A lookup that finds nothing is traced too: the dashboard divides hits by lookups
            session.tracer.add("orchestrator", "decision", "cache", cache_hit=False)
        except (ServiceError, ValidationError, KeyError, TypeError):
            pass  # the cache only saves work
        return State.SCORING

    def _use_cached(self, value: dict[str, Any]) -> None:
        job, session = self.job, self.session
        identity = {"idea_id": job.idea_id, "version": job.version, "run_id": session.run_id}
        request = VerdictRequest.model_validate(value["request"]).model_copy(update=identity)
        claims = [Claim.model_validate(c) for c in value["claims"]]
        evidence = [EvidenceItem.model_validate(e) for e in value["evidence"]]
        # Only the identity fields change; the judgement is the stored one
        self.record = dict(value["verdict"]) | identity
        self.request, self.claims = request, claims
        self.evidence = {item.evidence_id: item for item in evidence}
        self.cache_hit = True
        session.metrics["cache_hits"] += 1
        session.tracer.add("orchestrator", "decision", "cache", cache_hit=True)
        session.emit("step_finished", "cache", "This verdict was already computed")

    async def _scoring(self) -> State:
        await self._assess_all(fresh=False)
        if not self.assessed:
            raise RunFailedError("The scoring agents are unavailable. Please try again.")
        versions = await self.session.versions()
        if self.job.allow_deep_search and self._thin(versions):
            return State.DEEP_SEARCH
        return State.CHALLENGE

    async def _assess_all(self, fresh: bool) -> None:
        await self.session.guard(steps=len(AGENTS))
        versions = await self.session.versions()
        answers = await asyncio.gather(*(self._assess(agent, versions, fresh) for agent in AGENTS))
        for agent, answer in zip(AGENTS, answers, strict=True):
            # A failed second pass keeps what the first one found
            if answer is not None:
                self.assessed[agent] = answer
        for answer in self.assessed.values():
            self.evidence |= {item.evidence_id: item for item in answer.evidence}

    async def _assess(self, agent: str, versions: Versions, fresh: bool) -> AssessResponse | None:
        session, job = self.session, self.job
        name = f"{agent}_scorer"
        body: dict[str, Any] = {
            "run_id": session.run_id,
            "idea": self._idea(),
            "profile": job.profile.model_dump(),
            "answers": job.answers,
        }
        if job.niche:
            body["niche"] = job.niche
        key = assess_key(agent, body, job.profile, versions.rubric_digest)
        if not fresh and (remembered := session.memo.get(key)) is not None:
            session.metrics["memo_hits"] += 1
            session.tracer.add(
                name,
                "decision",
                "memo",
                input=key,
                output=remembered.model_dump_json(),
                cache_hit=True,
            )
            session.emit("step_finished", name, "Unchanged inputs, earlier score reused")
            return remembered
        try:
            answer = await session.agent(
                name, f"Scoring {agent}", "validators", f"/assess/{agent}", body, slow=True
            )
            response = AssessResponse.model_validate(answer)
        except (ServiceError, ValidationError):
            session.metrics["agent_failures"] += 1
            self.cacheable = False
            session.tracer.add(name, "decision", "fallback", output="abstained")
            return None
        for score in response.scores:
            if "fallback" in score.model:
                session.tracer.add(name, "decision", "fallback", output=score.model)
        session.memo.put(key, response)
        return response

    def _scores(self, versions: Versions) -> list[DimensionScore]:
        scores = []
        for agent, dimensions in AGENTS.items():
            response = self.assessed.get(agent)
            answered = {s.dimension: s for s in response.scores} if response else {}
            for dimension in dimensions:
                missing = DimensionScore(
                    dimension=dimension,
                    reason=f"The {agent} scorer was unavailable.",
                    rubric_version=versions.label(dimension),
                    abstained=True,
                )
                scores.append(consistent(answered.get(dimension, missing)))
        return scores

    def _thin(self, versions: Versions) -> bool:
        ids = cited_ids(self._scores(versions))
        sources, platforms = platforms_and_sources(ids, self.evidence)
        return sources < versions.min_sources or platforms < versions.min_platforms

    async def _deep_search(self) -> State:
        """Offer the wider search; declining continues with the evidence already found."""
        session = self.session
        versions = await session.versions()
        estimate = session.budgets.deep_search
        sources, platforms = platforms_and_sources(cited_ids(self._scores(versions)), self.evidence)
        reason = (
            f"The evidence is thin ({sources} sources on {platforms} platforms). A deeper search "
            f"costs about {estimate.tokens} tokens, {estimate.pages} pages and "
            f"${estimate.cost_usd:.3f}."
        )
        if not await session.approve("deep_search", estimate, reason):
            self.cacheable = False
            return State.CHALLENGE
        session.budget.extend(estimate)
        for source in SCOUT_SOURCES[: estimate.pages]:
            await self._scout(source)
        await self._assess_all(fresh=True)
        if self._thin(versions):
            self.cacheable = False
        return State.CHALLENGE

    async def _scout(self, source: str) -> None:
        session = self.session
        await session.guard(pages=1)
        body = {"source": source, "months": 1, "pages": 1, "run_id": session.run_id}
        try:
            summary = await session.agent(
                "scout",
                f"Searching {source}",
                "scouts",
                "/run",
                body,
                slow=True,
                retry=False,
            )
            session.budget.spend(pages=int(summary["requests"]))
        except (ServiceError, KeyError, TypeError, ValueError):
            session.metrics["agent_failures"] += 1

    async def _challenge(self) -> State:
        """The Skeptic objects, the critic keeps only what the evidence backs."""
        versions = await self.session.versions()
        scores = self._scores(versions)
        claims = [claim for answer in self.assessed.values() for claim in answer.claims]
        scored = {s.dimension for s in scores if not s.abstained}
        claims = [claim for claim in claims if claim.dimension in scored]
        objections = await self._skeptic(scores)
        objected = [
            Claim(dimension=o.dimension, claim=o.claim, evidence_ids=o.evidence_ids)
            for o in objections
        ]
        response = await self.session.check_claims(
            claims + objected,
            self.evidence,
            also=cited_ids(scores),
            computed={claim.claim: computed_values(claim, scores) for claim in claims},
        )
        if response is None:
            self.cacheable = False
        blocked = set(response.blocked_evidence) if response else set()
        allowed = set(self.evidence) - blocked
        scores = [restrict(score, allowed) for score in scores]
        self.claims = [
            c.model_copy(update={"supported": supported(c, response) if response else None})
            for c in claims
        ]
        accepted = [
            Objection(
                dimension=claim.dimension,
                claim=claim.claim,
                supported=True,
                evidence_ids=[i for i in claim.evidence_ids if i in allowed],
            )
            for claim in objected
            if supported(claim, response)
        ]
        self.request = self._verdict_request(scores, accepted, allowed)
        return State.VERDICT

    async def _skeptic(self, scores: list[DimensionScore]) -> list[SkepticObjection]:
        session = self.session
        cited = cited_ids(scores)
        await session.resolve_evidence(cited, self.evidence)
        order = list(dict.fromkeys([*cited, *self.evidence]))
        body = {
            "run_id": session.run_id,
            "idea": self._idea(),
            "evidence": [self.evidence[i].model_dump() for i in order if i in self.evidence][
                :SKEPTIC_EVIDENCE
            ],
            "scores": [score.model_dump() for score in scores],
        }
        await session.guard()
        try:
            answer = await session.agent(
                "skeptic", "Arguing against the idea", "ideation", "/skeptic", body, slow=True
            )
            return SkepticResponse.model_validate(answer).objections
        except (ServiceError, ValidationError):
            session.metrics["agent_failures"] += 1
            self.cacheable = False
            return []

    def _verdict_request(
        self, scores: list[DimensionScore], objections: list[Objection], allowed: set[str]
    ) -> VerdictRequest:
        job = self.job
        facts = {k: v for answer in self.assessed.values() for k, v in answer.facts.items()}
        duplicate = None
        if facts.get("duplicate"):
            try:
                duplicate = Duplicate.model_validate(facts["duplicate"])
            except ValidationError:
                self.cacheable = False
        available = facts.get("available_hours")
        estimated = job.estimated_hours or facts.get("estimated_hours")
        ids = [i for i in cited_ids(scores) if i in allowed]
        return VerdictRequest(
            idea_id=job.idea_id,
            version=job.version,
            run_id=self.session.run_id,
            goal=job.profile.goal,
            scores=scores,
            evidence=refs(ids, self.evidence),
            facts=Facts(
                estimated_hours=estimated,
                available_hours=job.profile.available_hours if available is None else available,
                blockers=facts.get("blockers") or [],
                duplicate=duplicate,
            ),
            objections=objections,
        )

    async def _verdict(self) -> State:
        assert self.request is not None
        session = self.session
        await session.guard()
        try:
            answer = await session.agent(
                "verdict_engine",
                "Applying the verdict rules",
                "verdict",
                "/verdict",
                self.request.model_dump(mode="json"),
            )
        except ServiceError as error:
            problem = "rejected the scores" if error.status == 422 else "is unavailable"
            raise RunFailedError(f"The verdict engine {problem}.") from None
        if not isinstance(answer, dict) or "verdict" not in answer:
            raise RunFailedError("The verdict engine gave no verdict.")
        self.record = answer
        return State.STORE

    async def _store(self) -> State:
        assert self.record is not None and self.request is not None
        session, job = self.session, self.job
        path = path_for(
            "/users/{}/ideas/{}/versions/{}/verdict",
            job.profile.user_id,
            job.idea_id,
            job.version,
        )
        if not await session.quietly("profile", "PUT", path, body=self.record, retry=True):
            self.save_error = "The verdict was computed but could not be saved to your history."
        if not self.cache_hit and self.cacheable and self.identity is not None:
            stored = self._stored()
            value = {
                "verdict": self.record,
                "request": stored.request.model_dump(mode="json"),
                "evidence": stored.evidence,
                "claims": [claim.model_dump() for claim in stored.claims],
            }
            await session.quietly(
                "profile",
                "POST",
                "/cache/store",
                body={"kind": "verdict", **self.identity.model_dump(), "value": value},
            )
        await session.quietly("agentops", "POST", "/verdicts", body=self.record)
        return State.DONE
