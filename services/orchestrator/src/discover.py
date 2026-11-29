"""The Discover workflow as a state machine.

niches -> (ideate -> gap_analysis -> skeptic -> critic) up to three rounds -> validate -> rank.
Ideas the Skeptic defeats with evidence the critic accepts are dropped.
"""

import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ValidationError

from src.api import DroppedIdea, RankedIdea
from src.config import MAX_DEBATE_ROUNDS
from src.errors import BudgetExhaustedError, RunFailedError
from src.evidence import supported
from src.machine import drive
from src.records import (
    Claim,
    EvidenceItem,
    Gap,
    Idea,
    IdeasResponse,
    Niche,
    Profile,
    SkepticObjection,
    SkepticResponse,
)
from src.services import ServiceError, path_for
from src.session import Session
from src.validate import ValidateFlow, ValidateJob

MAX_NICHES = 5
MAX_GAPS = 10
SEARCH_RESULTS = 8
STATUS_ORDER = {"rising": 0, "flat": 1, "declining": 2, "saturated": 3}
# A false GO is worse than a missed one, so the order is by certainty of the good news
VERDICT_ORDER = {"GO": 0, "PIVOT": 1, "INSUFFICIENT_EVIDENCE": 2, "NO-GO": 3}


class State(StrEnum):
    NICHES = "niches"
    IDEATE = "ideate"
    GAP_ANALYSIS = "gap_analysis"
    SKEPTIC = "skeptic"
    CRITIC = "critic"
    VALIDATE = "validate"
    RANK = "rank"
    DONE = "done"


TRANSITIONS: dict[State, frozenset[State]] = {
    State.NICHES: frozenset({State.IDEATE}),
    State.IDEATE: frozenset({State.GAP_ANALYSIS, State.VALIDATE}),
    State.GAP_ANALYSIS: frozenset({State.SKEPTIC}),
    State.SKEPTIC: frozenset({State.CRITIC}),
    State.CRITIC: frozenset({State.IDEATE, State.VALIDATE}),
    State.VALIDATE: frozenset({State.RANK}),
    State.RANK: frozenset({State.DONE}),
}


class DiscoverJob(BaseModel):
    profile: Profile
    niche: str | None = None
    count: int


def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9+#]+", text.lower()))


def pick_niches(
    niches: list[Niche], gaps: list[Gap], profile: Profile, wish: str | None
) -> tuple[list[Niche], list[Gap]]:
    """Niches that match the wish, else those closest to the profile, rising ones first."""
    if wish:
        needle = wish.strip().lower()
        niches = [
            n
            for n in niches
            if needle == n.id.lower()
            or needle in n.name.lower()
            or needle in (term.lower() for term in n.terms)
        ]
    wanted = words(" ".join([*profile.interests, *profile.skills]))
    with_gaps = {gap.niche_id for gap in gaps}

    def key(niche: Niche) -> tuple[int, int, float, str]:
        overlap = len(wanted & words(" ".join([niche.name, *niche.terms])))
        return (-overlap, STATUS_ORDER.get(niche.status, 4), -niche.trend_slope, niche.id)

    chosen = sorted((n for n in niches if n.id in with_gaps), key=key)[:MAX_NICHES]
    ids = {niche.id for niche in chosen}
    found = sorted((g for g in gaps if g.niche_id in ids), key=lambda g: (-g.score, g.id))
    return chosen, found[:MAX_GAPS]


def rank(ideas: list[RankedIdea]) -> list[RankedIdea]:
    def key(idea: RankedIdea) -> tuple[int, float]:
        verdict = idea.verdict or {}
        score = verdict.get("score")
        return (VERDICT_ORDER.get(str(verdict.get("verdict")), 4), -(score or 0.0))

    return sorted(ideas, key=key)


@dataclass
class Candidate:
    idea: Idea
    objections: list[SkepticObjection] = field(default_factory=list)
    evidence: dict[str, EvidenceItem] = field(default_factory=dict)


class DiscoverFlow:
    def __init__(self, session: Session, job: DiscoverJob) -> None:
        self.session = session
        self.job = job
        self.max_rounds = min(session.budgets.discover.max_rounds, MAX_DEBATE_ROUNDS)
        self.round = 0
        self.visited: list[State] = []
        self.niches: list[Niche] = []
        self.gaps: list[Gap] = []
        self.seen: set[str] = set()
        self.refs: set[str] = set()
        self.candidates: list[Candidate] = []
        self.survivors: list[Candidate] = []
        self.results: list[RankedIdea] = []
        self.evidence: dict[str, dict[str, Any]] = {}

    async def run(self) -> None:
        handlers: dict[State, Callable[[], Awaitable[State]]] = {
            State.NICHES: self._niches,
            State.IDEATE: self._ideate,
            State.GAP_ANALYSIS: self._gap_analysis,
            State.SKEPTIC: self._skeptic,
            State.CRITIC: self._critic,
            State.VALIDATE: self._validate,
            State.RANK: self._rank,
        }
        self.visited = await drive(
            State.NICHES,
            State.DONE,
            handlers,
            TRANSITIONS,
            lambda state: self.session.enter("orchestrator", str(state)),
        )

    async def _niches(self) -> State:
        session = self.session
        await session.guard(steps=2)
        try:
            niches = await session.agent(
                "niche_analyst", "Reading niches", "analyst", "/niches", method="GET"
            )
            gaps = await session.agent(
                "niche_analyst", "Reading gaps", "analyst", "/gaps", method="GET"
            )
            self.niches, self.gaps = pick_niches(
                [Niche.model_validate(n) for n in niches],
                [Gap.model_validate(g) for g in gaps],
                self.job.profile,
                self.job.niche,
            )
        except (ServiceError, ValidationError, TypeError):
            raise RunFailedError("The niche analyst is unavailable.") from None
        if not self.gaps:
            wish = f" matching '{self.job.niche}'" if self.job.niche else ""
            raise RunFailedError(f"No niche with a known gap{wish} was found.")
        return State.IDEATE

    async def _ideate(self) -> State:
        session = self.session
        self.round += 1
        self.candidates = []
        await session.guard()
        body = {
            "run_id": session.run_id,
            "profile": self.job.profile.model_dump(),
            "niches": [n.model_dump() for n in self.niches],
            "gaps": [g.model_dump() for g in self.gaps],
            "count": self.job.count - len(self.survivors),
            "round": self.round,
            "exclude_titles": sorted(self.seen),
        }
        try:
            answer = await session.agent(
                "ideator",
                f"Proposing ideas, round {self.round}",
                "ideation",
                "/ideate",
                body,
                slow=True,
            )
            ideas = IdeasResponse.model_validate(answer).ideas
        except (ServiceError, ValidationError):
            if not self.survivors:
                raise RunFailedError("The idea generator is unavailable.") from None
            return State.VALIDATE
        for idea in ideas:
            title = idea.title.strip().lower()
            # Every idea cites its gap evidence, and no title is argued twice
            if not idea.gap_evidence_ids or title in self.seen:
                continue
            self.seen.add(title)
            ref = idea.ref if idea.ref not in self.refs else f"{idea.ref}-r{self.round}"
            self.refs.add(ref)
            self.candidates.append(Candidate(idea.model_copy(update={"ref": ref})))
        return State.GAP_ANALYSIS if self.candidates else State.VALIDATE

    async def _gap_analysis(self) -> State:
        session = self.session
        await session.guard()
        body = {
            "run_id": session.run_id,
            "ideas": [c.idea.model_dump() for c in self.candidates],
        }
        try:
            answer = await session.agent(
                "gap_analyst",
                "Adding complaints and missing features",
                "ideation",
                "/gap-analysis",
                body,
                slow=True,
            )
            improved = {i.ref: i for i in IdeasResponse.model_validate(answer).ideas}
        except (ServiceError, ValidationError):
            session.metrics["agent_failures"] += 1
            return State.SKEPTIC
        for candidate in self.candidates:
            new = improved.get(candidate.idea.ref)
            if new is not None and new.gap_evidence_ids:
                candidate.idea = new
        return State.SKEPTIC

    async def _skeptic(self) -> State:
        for candidate in self.candidates:
            await self._argue(candidate)
        return State.CRITIC

    async def _argue(self, candidate: Candidate) -> None:
        session, idea = self.session, candidate.idea
        await session.guard(steps=2)
        query = f"{idea.title}. {idea.description}"[:500]
        try:
            answer = await session.agent(
                "skeptic",
                f"Searching counter-evidence for {idea.title}",
                "kb",
                "/search",
                {"query": query, "k": SEARCH_RESULTS},
            )
            for item in answer["results"]:
                found = EvidenceItem.model_validate(item)
                candidate.evidence[found.evidence_id] = found
        except (ServiceError, ValidationError, KeyError, TypeError):
            session.metrics["agent_failures"] += 1
        cited = [
            *idea.gap_evidence_ids,
            *(str(c["evidence_id"]) for c in idea.complaints if "evidence_id" in c),
        ]
        await session.resolve_evidence(cited, candidate.evidence)
        body = {
            "run_id": session.run_id,
            "idea": {"title": idea.title, "description": idea.description},
            "evidence": [e.model_dump() for e in candidate.evidence.values()],
            "scores": [],
        }
        try:
            answer = await session.agent(
                "skeptic",
                f"Arguing against {idea.title}",
                "ideation",
                "/skeptic",
                body,
                slow=True,
            )
            candidate.objections = SkepticResponse.model_validate(answer).objections
        except (ServiceError, ValidationError):
            session.metrics["agent_failures"] += 1

    async def _critic(self) -> State:
        for candidate in self.candidates:
            defeat = await self._defeat(candidate)
            if defeat is None:
                self.survivors.append(candidate)
                continue
            self._remember(candidate.evidence, defeat.evidence_ids)
            self.session.run.view.dropped = [
                *self.session.run.view.dropped,
                DroppedIdea(
                    title=candidate.idea.title,
                    reason=defeat.claim,
                    evidence_ids=defeat.evidence_ids,
                ),
            ]
            self.session.metrics["ideas_dropped"] += 1
            self.session.emit("idea_dropped", "critic", f"{candidate.idea.title}: {defeat.claim}")
        enough = len(self.survivors) >= self.job.count
        return State.VALIDATE if enough or self.round >= self.max_rounds else State.IDEATE

    async def _defeat(self, candidate: Candidate) -> Claim | None:
        """The first fatal objection that the evidence backs, if any."""
        fatal = [
            Claim(dimension=o.dimension, claim=o.claim, evidence_ids=o.evidence_ids)
            for o in candidate.objections
            if o.severity == "fatal"
        ]
        if not fatal:
            return None
        response = await self.session.check_claims(fatal, candidate.evidence)
        return next((claim for claim in fatal if supported(claim, response)), None)

    def _remember(self, evidence: dict[str, EvidenceItem], ids: list[str]) -> None:
        for evidence_id in ids:
            if evidence_id in evidence:
                self.evidence[evidence_id] = evidence[evidence_id].model_dump()
        self.session.run.view.evidence = list(self.evidence.values())

    async def _validate(self) -> State:
        for candidate in self.survivors[: self.job.count]:
            try:
                result = await self._validate_one(candidate)
            except BudgetExhaustedError:
                if not self.results:
                    raise
                done, total = len(self.results), len(self.survivors[: self.job.count])
                self.session.run.view.error = (
                    f"Stopped at the budget: {done} of {total} ideas were validated."
                )
                break
            if result is not None:
                self.results.append(result)
                self.session.run.view.ideas = rank(self.results)
        return State.RANK

    async def _validate_one(self, candidate: Candidate) -> RankedIdea | None:
        session, idea, profile = self.session, candidate.idea, self.job.profile
        title, text = idea.title[:200], idea.description[:4000]
        try:
            reply = await session.call(
                "profile",
                "POST",
                path_for("/users/{}/ideas", profile.user_id),
                body={"title": title, "source": "generated", "text": text},
                retry=False,
            )
            idea_id, version = str(reply.body["id"]), int(reply.body["version"])
        except (ServiceError, KeyError, TypeError, ValueError):
            session.metrics["agent_failures"] += 1
            session.run.view.error = "Some ideas could not be saved and were left out."
            return None
        ranked = RankedIdea(
            ref=idea.ref,
            idea_id=idea_id,
            title=title,
            description=text,
            gap_evidence_ids=idea.gap_evidence_ids,
            verdict=None,
            reason="This idea could not be validated.",
        )
        job = ValidateJob(
            idea_id=idea_id,
            version=version,
            title=title,
            text=text,
            profile=profile,
            niche=self.job.niche,
            # One prompt per idea would bury the user; Discover runs on defaults
            ask_questions=False,
            allow_deep_search=False,
        )
        self._remember(candidate.evidence, idea.gap_evidence_ids)
        try:
            outcome = await ValidateFlow(session, job, label="validate").run()
        except RunFailedError as error:
            ranked.reason = str(error)
            return ranked
        session.run.verdicts[f"{idea_id}:{version}"] = outcome.stored
        for item in outcome.stored.evidence:
            self.evidence[item["evidence_id"]] = item
        session.run.view.evidence = list(self.evidence.values())
        if outcome.save_error:
            session.run.view.error = outcome.save_error
        ranked.verdict = outcome.verdict
        ranked.reason = str(outcome.verdict.get("reason", ""))
        return ranked

    async def _rank(self) -> State:
        self.session.run.view.ideas = rank(self.results)
        return State.DONE
