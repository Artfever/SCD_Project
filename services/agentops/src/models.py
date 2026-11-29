"""Shapes agentops accepts and returns (contracts/trace_record and verdict schemas)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Run ids become file names, so nothing that could leave the trace folder is allowed
RUN_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$"
# Replay needs inputs and outputs in full, so the limit only stops runaway payloads
MAX_PAYLOAD = 1_000_000
MAX_ERROR = 2000

VerdictName = Literal["GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"]


class TraceRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(pattern=RUN_ID_PATTERN)
    step_id: int = Field(ge=0)
    parent_step: int | None
    agent: str = Field(max_length=100)
    kind: Literal["tool_call", "llm_call", "decision"]
    tool: str | None = Field(max_length=200)
    input: str = Field(max_length=MAX_PAYLOAD)
    output: str = Field(max_length=MAX_PAYLOAD)
    tokens_in: int = Field(ge=0)
    tokens_out: int = Field(ge=0)
    cost_usd: float = Field(ge=0)
    latency_ms: int = Field(ge=0)
    retries: int = Field(ge=0)
    model: str | None = Field(max_length=200)
    cache_hit: bool
    error: str | None
    ts: str = Field(max_length=40)

    @field_validator("error")
    @classmethod
    def short_error(cls, error: str | None) -> str | None:
        # Cut, not refused: a long error must not lose the whole batch
        return None if error is None else error[:MAX_ERROR]


class TraceBatch(BaseModel):
    records: list[TraceRecord] = Field(min_length=1, max_length=500)


class Trace(BaseModel):
    run_id: str
    records: list[TraceRecord]


class RunSummary(BaseModel):
    run_id: str
    steps: int
    cost_usd: float
    latency_ms: int
    errors: int
    started_at: str


class Versions(BaseModel):
    engine: str
    rubrics: str
    profile_weights: str


class VerdictRecord(BaseModel):
    """The parts of a verdict agentops reports on. The rest is kept as sent."""

    model_config = ConfigDict(extra="allow")

    run_id: str = Field(pattern=RUN_ID_PATTERN)
    idea_id: str = Field(min_length=1, max_length=100)
    version: int = Field(ge=1)
    verdict: VerdictName
    stability: Literal["STABLE", "BORDERLINE"]
    score: float | None = Field(ge=0, le=100)
    confidence: float = Field(ge=0, le=1)
    versions: Versions


class AgentLatency(BaseModel):
    calls: int
    mean: int
    p95: int


class Approvals(BaseModel):
    approved: int = 0
    declined: int = 0


class Dashboard(BaseModel):
    runs: int
    verdicts: dict[str, int]
    cost_per_verdict_usd: float
    latency_ms_by_agent: dict[str, AgentLatency]
    cache_hit_rate: float
    fallbacks: int
    approvals: Approvals
    blocked_injections: int
    errors: int


class RegistryEntry(BaseModel):
    name: str
    version: str | None
    sha256: str


class Registry(BaseModel):
    prompts: list[RegistryEntry]
    rubrics: list[RegistryEntry]
    config: list[RegistryEntry]
