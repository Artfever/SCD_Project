"""Public request and response shapes. Unknown fields are refused, so a client cannot send
fields that only the gateway may set, such as `user_id`."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

ID_PATTERN = r"^[A-Za-z0-9_-]{1,80}$"

Dimension = Literal[
    "demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"
]
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
]
Id = Annotated[str, StringConstraints(pattern=ID_PATTERN)]
Tag = Annotated[str, StringConstraints(max_length=60)]
IdeaText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=4000)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Credentials(Request):
    email: Email
    password: str = Field(min_length=8, max_length=128)


class User(BaseModel):
    id: Id
    email: str


class Session(BaseModel):
    token: str
    user: User


class ProfileInput(Request):
    skills: list[Tag] = Field(max_length=30)
    hours_per_week: float = Field(ge=1, le=80)
    weeks_available: int = Field(ge=1, le=104)
    team_size: int = Field(ge=1, le=10)
    compute: Literal["laptop", "free_gpu", "paid"]
    goal: Literal["startup", "portfolio", "course_project"]
    interests: list[Tag] = Field(max_length=20)


class ValidateRequest(Request):
    text: IdeaText
    title: Title | None = None
    idea_id: Id | None = None


class DiscoverRequest(Request):
    niche: Title | None = None
    count: int | None = Field(default=None, ge=1, le=10)


class AnswerRequest(Request):
    answers: dict[
        Annotated[str, StringConstraints(min_length=1, max_length=60)],
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)],
    ] = Field(min_length=1, max_length=10)


class ApproveRequest(Request):
    approved: bool = Field(strict=True)


class ChallengeRequest(Request):
    dimension: Dimension
    version: int | None = Field(default=None, ge=1)


class Change(Request):
    dimension: Dimension | None = None
    score: float | None = Field(default=None, ge=0, le=5)
    available_hours: float | None = Field(default=None, ge=0, le=100_000)
    estimated_hours: float | None = Field(default=None, gt=0, le=100_000)
    clear_blockers: bool | None = None

    @model_validator(mode="after")
    def score_names_its_dimension(self) -> "Change":
        if (self.score is None) != (self.dimension is None):
            raise ValueError("dimension and score go together")
        return self


class WhatIfRequest(Request):
    change: Change = Change()
    apply: bool = False
    text: IdeaText | None = None
    version: int | None = Field(default=None, ge=1)
