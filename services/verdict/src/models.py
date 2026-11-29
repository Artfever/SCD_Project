"""Request and response shapes of M11 (contracts/API.md and verdict.schema.json)."""

from typing import Any, Literal, Self, get_args

from pydantic import BaseModel, Field, model_validator

Dimension = Literal[
    "demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"
]
DIMENSIONS: tuple[Dimension, ...] = get_args(Dimension)
Goal = Literal["startup", "portfolio", "course_project"]
VerdictName = Literal["GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"]
Stability = Literal["STABLE", "BORDERLINE"]
GateState = Literal["pass", "fail", "not_checked"]


class DimensionScore(BaseModel):
    dimension: Dimension
    score: float | None = Field(ge=0, le=5)
    confidence: float = Field(ge=0, le=1)
    evidence_ids: list[str]
    features: dict[str, Any] = {}
    reason: str = ""
    rubric_version: str = Field(min_length=1)
    model: str
    abstained: bool = False

    @model_validator(mode="after")
    def scores_cite_evidence(self) -> Self:
        if self.abstained and self.score is not None:
            raise ValueError("an abstention carries no score")
        if not self.abstained and (self.score is None or not self.evidence_ids):
            raise ValueError("a score needs a value and at least one evidence id")
        return self


class EvidenceRef(BaseModel):
    evidence_id: str = Field(min_length=1)
    card_id: str = Field(min_length=1)
    source: str = Field(min_length=1)
    url: str = ""


class Duplicate(BaseModel):
    card_id: str
    name: str
    similarity: float = Field(ge=0, le=1)
    evidence_id: str | None = None


class Facts(BaseModel):
    """Numbers and findings computed in code by M9. None of them is a verdict."""

    estimated_hours: float | None = Field(default=None, ge=0)
    available_hours: float = Field(ge=0)
    blockers: list[str] = []
    duplicate: Duplicate | None = None


class Objection(BaseModel):
    dimension: Dimension
    claim: str = Field(max_length=1000)
    supported: bool
    evidence_ids: list[str] = []


class VerdictRequest(BaseModel):
    idea_id: str = Field(min_length=1, max_length=100)
    version: int = Field(ge=1)
    run_id: str = Field(min_length=1, max_length=100)
    goal: Goal
    scores: list[DimensionScore]
    evidence: list[EvidenceRef] = Field(default=[], max_length=500)
    facts: Facts
    objections: list[Objection] = Field(default=[], max_length=100)

    @model_validator(mode="after")
    def complete_and_cited(self) -> Self:
        if sorted(score.dimension for score in self.scores) != sorted(DIMENSIONS):
            raise ValueError("exactly one score is needed for each of the six dimensions")
        known = {item.evidence_id for item in self.evidence}
        unknown = sorted({i for score in self.scores for i in score.evidence_ids} - known)
        if unknown:
            raise ValueError(f"scores cite unknown evidence ids: {', '.join(unknown[:5])}")
        return self


class Change(BaseModel):
    """A hypothetical change for /whatif. Any subset of the fields may be set."""

    dimension: Dimension | None = None
    score: float | None = Field(default=None, ge=0, le=5)
    available_hours: float | None = Field(default=None, ge=0)
    estimated_hours: float | None = Field(default=None, ge=0)
    clear_blockers: bool | None = None

    @model_validator(mode="after")
    def dimension_and_score_go_together(self) -> Self:
        if (self.dimension is None) != (self.score is None):
            raise ValueError("dimension and score must be set together")
        return self


class WhatIfRequest(BaseModel):
    request: VerdictRequest
    change: Change


class Gates(BaseModel):
    evidence: GateState = "not_checked"
    feasibility: GateState = "not_checked"
    risk: GateState = "not_checked"
    duplicate: GateState = "not_checked"


class Thresholds(BaseModel):
    T_go: float
    T_no: float
    floor: float


class Option(BaseModel):
    """A concrete change and what the engine would decide after it."""

    change: str
    dimension: Dimension | None
    new_value: float | None
    new_score: float | None
    new_verdict: VerdictName
    stability: Stability
    # The same change as data, for /whatif. Null when one change cannot express it
    change_request: Change | None


class Flip(BaseModel):
    change: str
    verdict: VerdictName
    score: float | None


class Sensitivity(BaseModel):
    runs: int
    flipped: int
    flips: list[Flip]


class Penalty(BaseModel):
    dimension: Dimension
    score_penalty: float
    confidence_penalty: float
    claims: list[str]


class Versions(BaseModel):
    engine: str
    rubrics: str
    profile_weights: str


class Verdict(BaseModel):
    idea_id: str
    version: int
    run_id: str
    goal: Goal
    verdict: VerdictName
    stability: Stability
    score: float | None
    confidence: float
    gates: Gates
    reason: str
    missing: list[str]
    weights: dict[Dimension, float]
    thresholds: Thresholds
    scores: list[DimensionScore]
    # The evidence the scores cite, so a stored verdict can still link to its sources
    evidence: list[EvidenceRef]
    facts: Facts
    weakest_dimension: Dimension | None
    what_would_make_go: list[Option]
    flips_if: list[Option]
    sensitivity: Sensitivity
    challenge: list[Penalty]
    versions: Versions


class WhatIfResponse(BaseModel):
    before: Verdict
    after: Verdict
