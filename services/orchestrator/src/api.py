"""Requests and answers of the orchestrator itself (contracts/API.md, "M3 orchestrator")."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StringConstraints

from src.config import Estimate
from src.records import Claim, Dimension, Question, VerdictRecord

# Ids end up in URL paths of other services, so nothing but plain characters is accepted
Identifier = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,80}$")]
IdeaText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=4000)]

RunStatus = Literal["running", "awaiting_answer", "awaiting_approval", "done", "failed"]
EventType = Literal[
    "step_started",
    "step_finished",
    "tool_call",
    "question",
    "approval_required",
    "idea_dropped",
    "done",
    "failed",
]


class Spent(BaseModel):
    tokens: int = 0
    pages: int = 0
    steps: int = 0
    cost_usd: float = 0.0


class Approval(BaseModel):
    action: str
    reason: str
    estimate: Estimate


class RankedIdea(BaseModel):
    ref: str
    idea_id: str
    title: str
    description: str
    gap_evidence_ids: list[str]
    verdict: VerdictRecord | None
    reason: str


class DroppedIdea(BaseModel):
    title: str
    reason: str
    evidence_ids: list[str]


class RunView(BaseModel):
    run_id: str
    kind: Literal["validate", "discover"]
    status: RunStatus = "running"
    step: str = "queued"
    idea_id: str | None = None
    version: int | None = None
    cache_hit: bool = False
    questions: list[Question] = []
    approval: Approval | None = None
    spent: Spent = Field(default_factory=Spent)
    verdict: VerdictRecord | None = None
    evidence: list[dict[str, Any]] = []
    claims: list[Claim] = []
    ideas: list[RankedIdea] = []
    dropped: list[DroppedIdea] = []
    error: str | None = None


class Event(BaseModel):
    seq: int
    type: EventType
    agent: str
    message: str
    spent: Spent
    ts: str


class StartRequest(BaseModel):
    kind: Literal["validate", "discover"]
    user_id: Identifier
    title: str | None = Field(default=None, max_length=200)
    text: IdeaText | None = None
    idea_id: Identifier | None = None
    niche: str | None = Field(default=None, max_length=100)
    count: int | None = Field(default=None, ge=1, le=10)


class Started(BaseModel):
    run_id: str


class AnswerRequest(BaseModel):
    user_id: Identifier
    answers: dict[str, Annotated[str, StringConstraints(max_length=1000)]] = Field(max_length=10)


class ProgressRequest(BaseModel):
    """A call an agent has just finished, sent while its step is still running."""

    agent: str = Field(max_length=64)
    tool: str = Field(max_length=64)
    tokens: int = Field(default=0, ge=0, le=1_000_000)


class ApproveRequest(BaseModel):
    user_id: Identifier
    approved: bool


class ChallengeRequest(BaseModel):
    user_id: Identifier
    version: int | None = Field(default=None, ge=1)
    dimension: Dimension


class Change(BaseModel):
    dimension: Dimension | None = None
    score: float | None = Field(default=None, ge=0, le=5)
    available_hours: float | None = Field(default=None, gt=0, le=80 * 104 * 10)
    estimated_hours: float | None = Field(default=None, gt=0, le=100_000)
    clear_blockers: bool | None = None


class WhatIfRequest(BaseModel):
    user_id: Identifier
    version: int | None = Field(default=None, ge=1)
    change: Change
    apply: bool = False
    text: IdeaText | None = None


class ChallengedObjection(BaseModel):
    dimension: str
    claim: str
    evidence_ids: list[str]
    severity: str
    supported: bool


class ChallengeResult(BaseModel):
    outcome: Literal["defended", "removed"]
    reason: str
    objections: list[ChallengedObjection]
    verdict: VerdictRecord


class WhatIfPreview(BaseModel):
    before: VerdictRecord
    after: VerdictRecord
