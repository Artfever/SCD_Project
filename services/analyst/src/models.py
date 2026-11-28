"""Data exchanged with the knowledge base."""

from datetime import date
from typing import Literal

from pydantic import BaseModel

NicheStatus = Literal["rising", "flat", "saturated", "declining"]


class SourceCard(BaseModel):
    """One entry of the knowledge base `GET /export`."""

    card_id: str
    name: str
    summary: str
    problem: str = ""
    source: str
    published_at: date | None = None
    niche_tags: list[str] = []
    points: int = 0
    problem_evidence_id: str
    embedding: list[float]


class MonthStat(BaseModel):
    month: date
    launches: int
    share: float


class Niche(BaseModel):
    id: str
    name: str
    terms: list[str]
    size: int
    trend_slope: float
    status: NicheStatus
    card_ids: list[str]
    months: list[MonthStat]


class Gap(BaseModel):
    id: str
    niche_id: str
    description: str
    evidence_ids: list[str]
    complaints: int
    sources: int
    score: float


class Analysis(BaseModel):
    niches: list[Niche]
    gaps: list[Gap]


class Summary(BaseModel):
    cards: int
    niches: int
    gaps: int
    rising: int
    saturated: int
