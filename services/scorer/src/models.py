"""POST /score (Guide sections 2.2 and 3). To be aligned with contracts/ (issue #4)."""

from typing import Any

from pydantic import BaseModel, Field, field_validator


class Rubric(BaseModel):
    dimension: str = Field(pattern=r"^[a-z_]{1,40}$")
    version: int = Field(ge=1)
    question: str = ""
    anchors: dict[int, str]
    rules: list[str] = []

    @field_validator("anchors")
    @classmethod
    def all_levels(cls, anchors: dict[int, str]) -> dict[int, str]:
        if sorted(anchors) != [0, 1, 2, 3, 4, 5]:
            raise ValueError("a rubric needs an anchor for every score from 0 to 5")
        return anchors

    @property
    def label(self) -> str:
        return f"{self.dimension}@v{self.version}"


class EvidenceInput(BaseModel):
    evidence_id: str = Field(min_length=1, max_length=100)
    quote: str = Field(max_length=4000)
    source: str = ""


class ScoreRequest(BaseModel):
    rubric: Rubric
    idea: str = Field(min_length=1, max_length=4000)
    evidence: list[EvidenceInput] = Field(default=[], max_length=20)
    features: dict[str, Any] = {}
    # Passed to M5 with a hosted call, which caps the tokens of a run. Not part of the prompt
    run_id: str | None = Field(default=None, max_length=100)


class DimensionScore(BaseModel):
    dimension: str
    # No score when the scorer abstains
    score: float | None
    confidence: float = Field(ge=0, le=1)
    evidence_ids: list[str]
    features: dict[str, Any]
    reason: str
    rubric_version: str
    model: str
    abstained: bool = False
