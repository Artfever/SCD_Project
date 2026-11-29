"""Request and response shapes (contracts/API.md, "M8 ideation")."""

from typing import Any, Literal

from pydantic import BaseModel, Field

Dimension = Literal[
    "demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"
]


class Call(BaseModel):
    """What an agent did, returned so the orchestrator can trace it."""

    agent: str
    kind: Literal["tool_call", "llm_call", "decision"]
    tool: str
    input: str = ""
    output: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: int = 0
    retries: int = 0
    model: str | None = None
    cache_hit: bool = False
    error: str | None = None


class Profile(BaseModel):
    """The parts of student_profile.schema.json an idea must fit."""

    user_id: str = ""
    skills: list[str] = Field(default=[], max_length=30)
    hours_per_week: float = Field(gt=0, le=80)
    weeks_available: int = Field(ge=1, le=104)
    team_size: int = Field(default=1, ge=1, le=10)
    compute: Literal["laptop", "free_gpu", "paid"] = "laptop"
    goal: Literal["startup", "portfolio", "course_project"] = "portfolio"
    interests: list[str] = Field(default=[], max_length=20)

    @property
    def available_hours(self) -> int:
        return round(self.hours_per_week * self.weeks_available * self.team_size)


class Niche(BaseModel):
    id: str
    name: str = ""
    terms: list[str] = []
    size: int = 0
    trend_slope: float = 0.0
    status: str = "flat"


class Gap(BaseModel):
    id: str
    niche_id: str = ""
    description: str = Field(max_length=2000)
    evidence_ids: list[str] = []
    complaints: int = 0
    sources: int = 0
    score: float = 0.0


class Complaint(BaseModel):
    text: str = Field(max_length=1000)
    evidence_id: str = Field(min_length=1, max_length=100)


class Idea(BaseModel):
    ref: str = Field(min_length=1, max_length=40)
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=4000)
    niche_id: str
    gap_id: str
    # An idea without gap evidence must not exist
    gap_evidence_ids: list[str] = Field(min_length=1, max_length=50)
    fit_reason: str = ""
    complaints: list[Complaint] = Field(default=[], max_length=10)


class IdeateRequest(BaseModel):
    run_id: str = Field(min_length=1, max_length=64)
    profile: Profile
    niches: list[Niche] = Field(default=[], max_length=100)
    gaps: list[Gap] = Field(default=[], max_length=500)
    count: int = Field(default=5, ge=1, le=10)
    # The debate has at most three rounds
    round: int = Field(default=1, ge=1, le=3)
    exclude_titles: list[str] = Field(default=[], max_length=100)


class IdeasResponse(BaseModel):
    ideas: list[Idea]
    calls: list[Call]


class GapAnalysisRequest(BaseModel):
    run_id: str = Field(min_length=1, max_length=64)
    ideas: list[Idea] = Field(max_length=10)


class IdeaText(BaseModel):
    title: str = Field(default="", max_length=300)
    description: str = Field(min_length=1, max_length=4000)
    # Present for generated ideas: these cards are the problem, not a competitor
    gap_evidence_ids: list[str] = []


class Evidence(BaseModel):
    """evidence_item.schema.json; tolerant of missing optional fields."""

    evidence_id: str = Field(min_length=1, max_length=100)
    card_id: str = ""
    quote: str = Field(default="", max_length=4000)
    source: str = ""
    url: str = ""
    name: str = ""
    retrieved_at: str | None = None
    published_at: str | None = None

    @property
    def card(self) -> str:
        return self.card_id or self.evidence_id.split("#")[0]


class Score(BaseModel):
    dimension: str
    score: float | None = None


class SkepticRequest(BaseModel):
    run_id: str = Field(min_length=1, max_length=64)
    idea: IdeaText
    evidence: list[Evidence] = Field(default=[], max_length=100)
    scores: list[Score] = Field(default=[], max_length=12)


class Objection(BaseModel):
    dimension: Dimension
    claim: str
    evidence_ids: list[str] = Field(min_length=1)
    severity: Literal["fatal", "minor"]


class SkepticResponse(BaseModel):
    objections: list[Objection]
    # The cited items, so the critic can check objections found by the skeptic's own search
    evidence: list[dict[str, Any]]
    calls: list[Call]
