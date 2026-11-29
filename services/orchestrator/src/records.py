"""Records exchanged with the other modules (contracts/API.md).

Answers are parsed leniently (extra fields are kept or ignored); what the orchestrator sends is
exactly these models. The verdict record stays a plain dict: only M11 may write it.
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Dimension = Literal[
    "demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"
]
DIMENSIONS: tuple[Dimension, ...] = (
    "demand_pain",
    "competition",
    "differentiation",
    "feasibility",
    "risk",
    "learning",
)
# The four validation agents and the dimensions each one scores
AGENTS: dict[str, tuple[Dimension, ...]] = {
    "demand": ("demand_pain",),
    "market": ("competition", "differentiation"),
    "feasibility": ("feasibility", "learning"),
    "risk": ("risk",),
}

VerdictRecord = dict[str, Any]


class Profile(BaseModel):
    user_id: str
    skills: list[str] = []
    hours_per_week: float
    weeks_available: int
    team_size: int
    compute: Literal["laptop", "free_gpu", "paid"]
    goal: Literal["startup", "portfolio", "course_project"]
    interests: list[str] = []
    version: int = 1

    @property
    def available_hours(self) -> float:
        return self.hours_per_week * self.weeks_available * self.team_size


class EvidenceItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    evidence_id: str
    card_id: str
    quote: str = ""
    source: str = ""
    url: str = ""
    retrieved_at: str = ""


class DimensionScore(BaseModel):
    dimension: Dimension
    score: float | None = None
    confidence: float = Field(default=0.0, ge=0, le=1)
    evidence_ids: list[str] = []
    features: dict[str, Any] = {}
    reason: str = ""
    rubric_version: str = ""
    model: str = "none"
    abstained: bool = False

    def abstain(self, reason: str) -> "DimensionScore":
        update: dict[str, Any] = {
            "score": None,
            "confidence": 0.0,
            "evidence_ids": [],
            "reason": reason,
            "abstained": True,
        }
        return self.model_copy(update=update)


class Call(BaseModel):
    """What an agent did inside one request."""

    agent: str = ""
    kind: Literal["tool_call", "llm_call", "decision"] = "tool_call"
    tool: str | None = None
    input: str = ""
    output: str = ""
    tokens_in: int = Field(default=0, ge=0)
    tokens_out: int = Field(default=0, ge=0)
    latency_ms: int = Field(default=0, ge=0)
    retries: int = Field(default=0, ge=0)
    model: str | None = None
    cache_hit: bool = False
    error: str | None = None


class Claim(BaseModel):
    dimension: str
    claim: str
    evidence_ids: list[str] = []
    # None until the critic has checked it
    supported: bool | None = None


class AssessResponse(BaseModel):
    agent: str
    scores: list[DimensionScore]
    evidence: list[EvidenceItem] = []
    facts: dict[str, Any] = {}
    claims: list[Claim] = []
    calls: list[Call] = []


class Duplicate(BaseModel):
    model_config = ConfigDict(extra="allow")

    card_id: str
    name: str
    similarity: float
    evidence_id: str | None = None


class Facts(BaseModel):
    estimated_hours: float | None = None
    available_hours: float
    blockers: list[str] = []
    duplicate: Duplicate | None = None


class EvidenceRef(BaseModel):
    evidence_id: str
    card_id: str
    source: str
    url: str


class Objection(BaseModel):
    dimension: str
    claim: str
    supported: bool
    evidence_ids: list[str]


class VerdictRequest(BaseModel):
    idea_id: str
    version: int
    run_id: str
    goal: str
    scores: list[DimensionScore]
    evidence: list[EvidenceRef]
    facts: Facts
    objections: list[Objection] = []


class SkepticObjection(BaseModel):
    dimension: str
    claim: str
    evidence_ids: list[str]
    severity: Literal["fatal", "minor"] = "minor"


class SkepticResponse(BaseModel):
    objections: list[SkepticObjection] = []
    calls: list[Call] = []


class CheckResult(BaseModel):
    claim: str
    dimension: str | None = None
    evidence_ids: list[str] = []
    supported: bool
    reason: str = ""


class CheckResponse(BaseModel):
    results: list[CheckResult] = []
    blocked_evidence: list[str] = []


class Question(BaseModel):
    id: str
    question: str
    why: str = ""


class Idea(BaseModel):
    model_config = ConfigDict(extra="allow")

    ref: str
    title: str
    description: str
    niche_id: str | None = None
    gap_id: str | None = None
    gap_evidence_ids: list[str] = []
    fit_reason: str = ""
    complaints: list[dict[str, Any]] = []


class IdeasResponse(BaseModel):
    ideas: list[Idea] = []
    calls: list[Call] = []


class Niche(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    name: str = ""
    terms: list[str] = []
    status: str = ""
    trend_slope: float = 0.0


class Gap(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    niche_id: str
    description: str = ""
    evidence_ids: list[str] = []
    score: float = 0.0
