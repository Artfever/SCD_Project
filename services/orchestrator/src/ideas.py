"""Actions on a stored verdict: challenge a claim, and what-if.

Both start from the VerdictRequest kept with the run, so penalties are never applied twice and
the verdict still comes from M11.
"""

import asyncio
import math
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from pydantic import ValidationError

from src.api import (
    ChallengedObjection,
    ChallengeRequest,
    ChallengeResult,
    Change,
    RunView,
    WhatIfPreview,
    WhatIfRequest,
)
from src.config import Estimate
from src.errors import (
    ConflictError,
    NotFoundError,
    RejectedError,
    RunFailedError,
    UnavailableError,
)
from src.evidence import cited_ids, computed_values, refs, restrict, result_for, supported
from src.manager import JobSpec, RunManager, new_run_id
from src.records import (
    CheckResponse,
    Claim,
    DimensionScore,
    EvidenceItem,
    Objection,
    Profile,
    SkepticObjection,
    SkepticResponse,
    VerdictRecord,
)
from src.runs import Run, StoredVerdict, verdict_key
from src.services import ServiceError, path_for
from src.session import Session
from src.validate import ValidateJob

# Changes the engine and scorers can take as numbers; anything else has to be in the idea itself
RESOURCE_CHANGES = {"available_hours", "estimated_hours"}


@asynccontextmanager
async def idea_lock(manager: RunManager, idea_id: str) -> AsyncIterator[None]:
    """One change per idea at a time, so two challenges cannot overwrite each other."""
    lock = manager.locks.setdefault(idea_id, asyncio.Lock())
    try:
        async with lock:
            yield
    finally:
        if not lock.locked():
            manager.locks.pop(idea_id, None)


async def stored_verdict(
    manager: RunManager, user_id: str, idea_id: str, version: int | None
) -> tuple[int, StoredVerdict]:
    idea = await manager.idea(user_id, idea_id)
    judged = {v["version"]: v["verdict"] for v in idea["versions"] if v.get("verdict")}
    number = version if version is not None else max(judged, default=None)
    if number is None or number not in judged:
        raise ConflictError("this version has no verdict yet")
    try:
        run = await manager.get(str(judged[number]["run_id"]), user_id)
        return number, run.verdicts[verdict_key(idea_id, number)]
    except (KeyError, NotFoundError):
        raise ConflictError("the details of this verdict are gone, validate it again") from None


async def challenge(
    manager: RunManager, idea_id: str, request: ChallengeRequest
) -> ChallengeResult:
    user_id = request.user_id
    async with idea_lock(manager, idea_id):
        version, stored = await stored_verdict(manager, user_id, idea_id, request.version)
        score = next(s for s in stored.request.scores if s.dimension == request.dimension)
        if score.abstained:
            raise ConflictError("the scorer abstained here, so there is no claim to challenge")
        run = Run(
            RunView(run_id=new_run_id(), kind="validate", idea_id=idea_id, version=version),
            user_id,
        )
        session = manager.session(run)
        # Three bounded steps inside one request: nobody could answer an approval here
        session.budget.extend(Estimate(steps=3))
        session.enter("orchestrator", "challenge")
        try:
            result = await _challenge(session, stored, score, idea_id, version)
        except RunFailedError as error:
            await manager.finish(session, str(error))
            raise UnavailableError(str(error)) from None
        manager.remember(run)
        await manager.finish(session, None)
        return result


async def _challenge(
    session: Session, stored: StoredVerdict, score: DimensionScore, idea_id: str, version: int
) -> ChallengeResult:
    dimension = score.dimension
    claim = next(
        (c for c in stored.claims if c.dimension == dimension),
        Claim(dimension=dimension, claim=score.reason, evidence_ids=score.evidence_ids),
    )
    evidence = {}
    for item in stored.evidence:
        found = EvidenceItem.model_validate(item)
        evidence[found.evidence_id] = found
    objections = await _object(session, stored, score, evidence)
    objected = [
        Claim(dimension=o.dimension, claim=o.claim, evidence_ids=o.evidence_ids) for o in objections
    ]
    response = await session.check_claims(
        [claim, *objected],
        evidence,
        also=score.evidence_ids,
        computed={claim.claim: computed_values(claim, [score])},
    )
    if response is None:
        raise RunFailedError("The critic is unavailable, so the claim was not checked.")
    removed = not supported(claim, response)
    reason = _reason(claim, response, removed)
    blocked = set(response.blocked_evidence)
    allowed = set(evidence) - blocked
    scores = [
        s.abstain(f"The critic removed this claim: {reason}")
        if removed and s.dimension == dimension
        else restrict(s, allowed)
        for s in stored.request.scores
    ]
    known = {(o.dimension, o.claim) for o in stored.request.objections}
    # Objections accumulate, but the same one is never counted twice
    new_objections = [
        Objection(
            dimension=c.dimension,
            claim=c.claim,
            supported=True,
            evidence_ids=[i for i in c.evidence_ids if i in allowed],
        )
        for c in objected
        if supported(c, response) and (c.dimension, c.claim) not in known
    ]
    claims = [
        c.model_copy(update={"supported": not removed}) if c.dimension == dimension else c
        for c in stored.claims
    ]
    verdict_request = stored.request.model_copy(
        update={
            "run_id": session.run_id,
            "scores": scores,
            "evidence": refs(cited_ids(scores), evidence),
            "objections": [*stored.request.objections, *new_objections],
        }
    )
    verdict = await _judge(session, verdict_request.model_dump(mode="json"))
    updated = stored.model_copy(
        update={
            "request": verdict_request,
            "evidence": [evidence[r.evidence_id].model_dump() for r in verdict_request.evidence],
            "claims": claims,
        }
    )
    await _save(session, updated, verdict, idea_id, version)
    view = session.run.view
    view.verdict, view.evidence, view.claims = verdict, updated.evidence, claims
    session.run.verdicts[verdict_key(idea_id, version)] = updated
    return ChallengeResult(
        outcome="removed" if removed else "defended",
        reason=reason,
        objections=[
            ChallengedObjection(**o.model_dump(), supported=supported(c, response))
            for o, c in zip(objections, objected, strict=True)
        ],
        verdict=verdict,
    )


async def _object(
    session: Session,
    stored: StoredVerdict,
    score: DimensionScore,
    evidence: dict[str, EvidenceItem],
) -> list[SkepticObjection]:
    await session.resolve_evidence(score.evidence_ids, evidence)
    body = {
        "run_id": session.run_id,
        "idea": {"title": stored.title, "description": stored.text},
        "evidence": [evidence[i].model_dump() for i in score.evidence_ids if i in evidence],
        "scores": [score.model_dump()],
    }
    try:
        answer = await session.agent(
            "skeptic", f"Challenging {score.dimension}", "ideation", "/skeptic", body, slow=True
        )
        objections = SkepticResponse.model_validate(answer).objections
    except (ServiceError, ValidationError):
        # The claim itself can still be checked
        session.metrics["agent_failures"] += 1
        return []
    return [o for o in objections if o.dimension == score.dimension]


def _reason(claim: Claim, response: CheckResponse, removed: bool) -> str:
    result = result_for(claim, response)
    if result is not None and result.reason:
        return result.reason
    return "the evidence does not support it" if removed else "the evidence supports it"


async def _judge(session: Session, body: dict[str, Any]) -> VerdictRecord:
    try:
        verdict = await session.agent(
            "verdict_engine", "Applying the verdict rules", "verdict", "/verdict", body
        )
    except ServiceError:
        raise RunFailedError("The verdict engine is unavailable.") from None
    if not isinstance(verdict, dict) or "verdict" not in verdict:
        raise RunFailedError("The verdict engine gave no verdict.")
    return verdict


async def _save(
    session: Session, stored: StoredVerdict, verdict: VerdictRecord, idea_id: str, version: int
) -> None:
    user_id = stored.cache.user_id
    path = path_for("/users/{}/ideas/{}/versions/{}/verdict", user_id, idea_id, version)
    if not await session.quietly("profile", "PUT", path, body=verdict, retry=True):
        raise RunFailedError("The new verdict could not be saved.")
    # Replace the cached verdict, or the next validation would bring the old claim back
    value = {
        "verdict": verdict,
        "request": stored.request.model_dump(mode="json"),
        "evidence": stored.evidence,
        "claims": [c.model_dump() for c in stored.claims],
    }
    await session.quietly(
        "profile",
        "POST",
        "/cache/store",
        body={"kind": "verdict", **stored.cache.model_dump(), "value": value},
    )
    await session.quietly("agentops", "POST", "/verdicts", body=verdict)


def describe(change: Change) -> str:
    parts = []
    if change.dimension and change.score is not None:
        parts.append(f"aim for {change.dimension} {change.score:g}")
    if change.estimated_hours is not None:
        parts.append(f"scope cut to about {change.estimated_hours:g} build hours")
    if change.available_hours is not None:
        parts.append(f"{change.available_hours:g} hours available")
    if change.clear_blockers:
        parts.append("remove the blockers")
    return ", ".join(parts) or "no change"


def with_hours(profile: Profile, hours: float) -> Profile:
    """A profile whose available hours are `hours`, within the limits of the profile."""
    weeks, team = profile.weeks_available, profile.team_size
    if hours / (weeks * team) > 80:
        weeks = min(104, math.ceil(hours / (80 * team)))
    per_week = min(80.0, max(1.0, round(hours / (weeks * team), 4)))
    return profile.model_copy(update={"hours_per_week": per_week, "weeks_available": weeks})


async def preview(manager: RunManager, idea_id: str, request: WhatIfRequest) -> WhatIfPreview:
    _, stored = await stored_verdict(manager, request.user_id, idea_id, request.version)
    body = {
        "request": stored.request.model_dump(mode="json"),
        "change": request.change.model_dump(exclude_none=True),
    }
    try:
        answer = await manager.request("verdict", "POST", "/whatif", body=body)
        return WhatIfPreview.model_validate(answer)
    except ServiceError as error:
        if error.status == 422:
            raise RejectedError(f"this change cannot be applied: {error.detail}") from None
        raise UnavailableError("the verdict engine is unavailable") from None
    except ValidationError:
        raise UnavailableError("the verdict engine gave an unusable answer") from None


async def apply(manager: RunManager, idea_id: str, request: WhatIfRequest) -> Run:
    """Create a new version and validate it; the scorers decide what the change is worth."""
    user_id, change = request.user_id, request.change
    async with idea_lock(manager, idea_id):
        _, stored = await stored_verdict(manager, user_id, idea_id, request.version)
        profile = await manager.profile(user_id)
        if change.available_hours is not None:
            profile = with_hours(profile, change.available_hours)
        note = describe(change)
        # Nothing is ever appended to the idea: extra words change which cards count as evidence
        text = await manager.check_input(request.text) if request.text else stored.text
        asked = change.model_dump(exclude_none=True).keys()
        if not asked <= RESOURCE_CHANGES and text.strip() == stored.text.strip():
            raise RejectedError("revise the idea text to make this change, then apply it")
        manager.reserve(user_id)
        try:
            version = await manager.new_version(user_id, idea_id, text)
            path = path_for("/users/{}/ideas/{}/turns", user_id, idea_id)
            try:
                await manager.request(
                    "profile",
                    "POST",
                    path,
                    body={"role": "user", "text": f"What-if applied: {note}"},
                    retry=False,
                )
            except ServiceError:
                pass  # the conversation log is not needed to validate
            job = ValidateJob(
                idea_id=idea_id,
                version=version,
                title=stored.title,
                text=text,
                profile=profile,
                niche=stored.niche,
                estimated_hours=change.estimated_hours,
                answers=stored.answers,
                ask_questions=False,
            )
            return manager.launch(JobSpec(run_id=new_run_id(), kind="validate", validate_job=job))
        finally:
            manager.release(user_id)
