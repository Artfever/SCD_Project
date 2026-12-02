"""Request and response shapes (contracts/API.md, "M12 critic")."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

EvidenceId = Annotated[str, Field(min_length=1, max_length=100)]


class InputRequest(BaseModel):
    # The rail itself rejects long text with a reason; this bound only protects the service
    text: str = Field(max_length=20_000)
    # A niche, title or answer may be a word or two; idea text needs MIN_CHARS
    short: bool = False


class InputResponse(BaseModel):
    allowed: bool
    text: str
    reasons: list[str]


class Claim(BaseModel):
    claim: str = Field(min_length=1, max_length=2000)
    evidence_ids: list[EvidenceId] = Field(default=[], max_length=40)
    dimension: str | None = None
    # Values the scorer computed in code, never by a model. Skeptic objections send none
    computed: dict[str, float | int | str | bool | None] = Field(default={}, max_length=40)


class Evidence(BaseModel):
    """Only the id and quote are required; the source is used when present."""

    evidence_id: EvidenceId
    quote: str = Field(max_length=4000)
    source: str = ""


class CheckRequest(BaseModel):
    claims: list[Claim] = Field(max_length=100)
    evidence: list[Evidence] = Field(default=[], max_length=300)


class ClaimResult(BaseModel):
    claim: str
    dimension: str | None
    evidence_ids: list[str]
    supported: bool
    reason: str


class CheckResponse(BaseModel):
    results: list[ClaimResult]
    blocked_evidence: list[str]


class Usage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tokens: int = Field(default=0, ge=0)
    pages: int = Field(default=0, ge=0)
    steps: int = Field(default=0, ge=0)
    cost_usd: float = Field(default=0.0, ge=0)


class Budget(BaseModel):
    """Every cap must be given: a missing one must not silently mean zero or unlimited."""

    model_config = ConfigDict(extra="forbid")

    tokens: int = Field(ge=0)
    pages: int = Field(ge=0)
    steps: int = Field(ge=0)
    cost_usd: float = Field(ge=0)


class ApprovalRequest(BaseModel):
    action: str = Field(min_length=1, max_length=100)
    estimate: Usage
    spent: Usage = Usage()
    budget: Budget


class ApprovalResponse(BaseModel):
    required: bool
    reason: str
    estimate: Usage
