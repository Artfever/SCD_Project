"""Shapes of contracts/API.md "M9 validators" and contracts/*.schema.json."""

from typing import Any, Literal

from pydantic import BaseModel, Field

Dimension = Literal[
    "demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"
]
Agent = Literal["demand", "market", "feasibility", "risk"]
Compute = Literal["laptop", "free_gpu", "paid"]


class Idea(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=10, max_length=4000)


class Profile(BaseModel):
    user_id: str = Field(min_length=1)
    skills: list[str] = Field(max_length=30)
    hours_per_week: float = Field(ge=1, le=80)
    weeks_available: int = Field(ge=1, le=104)
    team_size: int = Field(ge=1, le=10)
    compute: Compute
    goal: Literal["startup", "portfolio", "course_project"]
    interests: list[str] = Field(max_length=20)
    version: int = Field(ge=1)

    @property
    def available_hours(self) -> float:
        return self.hours_per_week * self.weeks_available * self.team_size


class IntakeRequest(BaseModel):
    idea: Idea
    profile: Profile
    answers: dict[str, str] = Field(default={}, max_length=20)


class Question(BaseModel):
    id: str
    question: str
    why: str


class IntakeResponse(BaseModel):
    questions: list[Question]


class AssessRequest(IntakeRequest):
    run_id: str = Field(min_length=1, max_length=100)
    niche: str | None = None


class EvidenceItem(BaseModel):
    evidence_id: str = Field(min_length=1, max_length=100)
    card_id: str = Field(min_length=1)
    quote: str
    source: str
    url: str = Field(pattern=r"^https?://")
    retrieved_at: str
    name: str = ""
    published_at: str | None = None
    score: float = 0.0


class DimensionScore(BaseModel):
    dimension: Dimension
    score: float | None = Field(ge=0, le=5)
    confidence: float = Field(ge=0, le=1)
    evidence_ids: list[str]
    features: dict[str, Any]
    reason: str
    rubric_version: str
    model: str
    abstained: bool


class Claim(BaseModel):
    dimension: Dimension
    claim: str
    evidence_ids: list[str]


class Call(BaseModel):
    """One search or model call, returned so the orchestrator can trace it."""

    agent: str
    kind: Literal["tool_call", "llm_call"]
    tool: str
    input: str
    output: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: int = 0
    retries: int = 0
    model: str | None = None
    cache_hit: bool = False
    error: str | None = None


class AssessResponse(BaseModel):
    agent: Agent
    scores: list[DimensionScore]
    evidence: list[EvidenceItem]
    facts: dict[str, Any]
    claims: list[Claim]
    calls: list[Call]


class Versions(BaseModel):
    rubrics: str
    digest: str
