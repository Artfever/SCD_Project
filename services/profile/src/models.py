"""Request and response shapes of M2 (contracts/API.md and contracts/*.schema.json)."""

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
]
Password = Annotated[str, StringConstraints(min_length=8, max_length=128)]
Dimension = Literal[
    "demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"
]
Goal = Literal["startup", "portfolio", "course_project"]
Compute = Literal["laptop", "free_gpu", "paid"]
VerdictLabel = Literal["GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"]
Stability = Literal["STABLE", "BORDERLINE"]
Source = Literal["own", "generated"]
Tag = Annotated[str, StringConstraints(max_length=60)]
IdeaTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
IdeaText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class Credentials(BaseModel):
    email: Email
    password: Password


class User(BaseModel):
    id: str
    email: str
    created_at: datetime


class ProfileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    skills: list[Tag] = Field(max_length=30)
    hours_per_week: float = Field(ge=1, le=80)
    weeks_available: int = Field(ge=1, le=104)
    team_size: int = Field(ge=1, le=10)
    compute: Compute
    goal: Goal
    interests: list[Tag] = Field(max_length=20)


class Profile(ProfileInput):
    user_id: str
    version: int = Field(ge=1)


class NewIdea(BaseModel):
    title: IdeaTitle
    text: IdeaText
    source: Source


class Idea(BaseModel):
    id: str
    title: str
    source: Source
    created_at: datetime


class CreatedIdea(Idea):
    version: int


class LatestVerdict(BaseModel):
    verdict: VerdictLabel
    stability: Stability
    score: float | None
    confidence: float


class IdeaSummary(Idea):
    latest_version: int
    latest: LatestVerdict | None


class NewVersion(BaseModel):
    text: IdeaText


class Version(BaseModel):
    version: int
    text: str
    created_at: datetime


class VersionDetail(Version):
    verdict: dict[str, Any] | None


class IdeaDetail(Idea):
    versions: list[VersionDetail]


class DimensionScore(BaseModel):
    model_config = ConfigDict(extra="allow")

    dimension: Dimension
    score: float | None = Field(ge=0, le=5)
    confidence: float = Field(ge=0, le=1)
    evidence_ids: list[str]


class VerdictRecord(BaseModel):
    """The verdict of M11. The listed fields are indexed; the whole record is kept as it is."""

    model_config = ConfigDict(extra="allow")

    idea_id: str
    version: int = Field(ge=1)
    verdict: VerdictLabel
    stability: Stability
    score: float | None = Field(ge=0, le=100)
    confidence: float = Field(ge=0, le=1)
    scores: list[DimensionScore] = Field(max_length=6)

    @model_validator(mode="after")
    def one_score_per_dimension(self) -> "VerdictRecord":
        if len({s.dimension for s in self.scores}) != len(self.scores):
            raise ValueError("a dimension appears twice")
        return self


class RunState(BaseModel):
    """The orchestrator's view of a run, kept so that it survives a restart."""

    user_id: str = Field(min_length=1, max_length=80)
    status: str = Field(min_length=1, max_length=40)
    cost_usd: float = Field(ge=0)
    latency_ms: int = Field(ge=0)
    snapshot: dict[str, Any]


class Approval(BaseModel):
    run_id: str = Field(min_length=1, max_length=80)
    action: str = Field(min_length=1, max_length=200)
    decision: Literal["approved", "declined"]


class NewTurn(BaseModel):
    role: Literal["user", "system"]
    text: str = Field(min_length=1, max_length=4000)


class Turn(NewTurn):
    created_at: datetime


class CacheKey(BaseModel):
    kind: Literal["verdict", "retrieval"]
    user_id: str = Field(min_length=1, max_length=80)
    profile_version: int = Field(ge=1)
    rubric_version: str = Field(min_length=1, max_length=500)
    weights_version: str = Field(min_length=1, max_length=80)
    subject: str = Field(min_length=1, max_length=20_000)


class CacheEntry(CacheKey):
    value: Any
    ttl_seconds: int | None = Field(default=None, ge=1, le=604_800)


class CacheLookup(BaseModel):
    hit: bool
    key: str
    value: Any = None


class CacheStored(BaseModel):
    key: str
