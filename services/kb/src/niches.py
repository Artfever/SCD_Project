"""Storage of what the analyst (M7) computes, and the export it reads."""

from datetime import date
from typing import Any

from pydantic import BaseModel, Field

from src.database import Database


class ExportedCard(BaseModel):
    card_id: str
    name: str
    summary: str
    problem: str
    source: str
    published_at: date | None
    niche_tags: list[str]
    problem_evidence_id: str
    embedding: list[float]


class MonthStat(BaseModel):
    month: date
    launches: int = Field(ge=0)
    share: float = Field(ge=0, le=1)


class NicheSummary(BaseModel):
    id: str = Field(max_length=40)
    name: str = Field(max_length=200)
    terms: list[str]
    size: int = Field(ge=0)
    trend_slope: float
    status: str = Field(max_length=20)
    months: list[MonthStat]


class Niche(NicheSummary):
    card_ids: list[str]


class Gap(BaseModel):
    id: str = Field(max_length=60)
    niche_id: str
    description: str = Field(max_length=1000)
    evidence_ids: list[str]
    complaints: int
    sources: int
    score: float


class Analysis(BaseModel):
    niches: list[Niche] = Field(min_length=1, max_length=100)
    gaps: list[Gap] = Field(max_length=500)


# One vector per card: its first chunk, which holds the name and summary
EXPORT = """
SELECT c.id AS card_id, c.name, c.summary, c.problem, c.source, c.published_at, c.niche_tags,
       coalesce((SELECT p.chunk_id FROM chunks p
                 WHERE p.card_id = c.id AND c.problem <> '' AND strpos(p.text, c.problem) > 0
                 ORDER BY p.position LIMIT 1), k.chunk_id) AS problem_evidence_id,
       k.embedding::text AS embedding
FROM cards c JOIN chunks k ON k.card_id = c.id AND k.position = 0
WHERE k.embedding IS NOT NULL AND c.id > %(after)s
ORDER BY c.id
LIMIT %(limit)s
"""


class NicheRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def export(self, after: str, limit: int) -> list[ExportedCard]:
        with self.database.connect() as connection:
            rows = connection.execute(EXPORT, {"after": after, "limit": limit}).fetchall()
        cards = []
        for row in rows:
            row["embedding"] = [float(v) for v in row["embedding"].strip("[]").split(",")]
            cards.append(ExportedCard.model_validate(row))
        return cards

    def replace(self, analysis: Analysis) -> None:
        """Swap the stored niches for the new ones in one transaction."""
        with self.database.connect() as connection:
            connection.execute("DELETE FROM niches")
            cursor = connection.cursor()
            cursor.executemany(
                "INSERT INTO niches (id, name, terms, size, trend_slope, status) VALUES "
                "(%(id)s, %(name)s, %(terms)s, %(size)s, %(trend_slope)s, %(status)s)",
                [n.model_dump(exclude={"card_ids", "months"}) for n in analysis.niches],
            )
            cursor.executemany(
                # Cards deleted since the export are left out
                "INSERT INTO niche_cards (niche_id, card_id) "
                "SELECT %s, id FROM cards WHERE id = ANY(%s)",
                [(n.id, n.card_ids) for n in analysis.niches],
            )
            cursor.executemany(
                "INSERT INTO niche_stats (niche_id, month, launches, share) "
                "VALUES (%s, %s, %s, %s)",
                [(n.id, m.month, m.launches, m.share) for n in analysis.niches for m in n.months],
            )
            cursor.executemany(
                "INSERT INTO gaps "
                "(id, niche_id, description, evidence_ids, complaints, sources, score) VALUES "
                "(%(id)s, %(niche_id)s, %(description)s, %(evidence_ids)s, %(complaints)s, "
                "%(sources)s, %(score)s)",
                [gap.model_dump() for gap in analysis.gaps],
            )

    def niches(self) -> list[NicheSummary]:
        with self.database.connect() as connection:
            niches = connection.execute("SELECT * FROM niches ORDER BY id").fetchall()
            stats = connection.execute("SELECT * FROM niche_stats ORDER BY month").fetchall()
        months: dict[str, list[dict[str, Any]]] = {}
        for row in stats:
            months.setdefault(row["niche_id"], []).append(row)
        return [
            NicheSummary.model_validate(n | {"months": months.get(n["id"], [])}) for n in niches
        ]

    def gaps(self, niche_id: str | None) -> list[Gap]:
        query = (
            "SELECT * FROM gaps WHERE (%(niche)s::text IS NULL OR niche_id = %(niche)s) "
            "ORDER BY score DESC, id"
        )
        with self.database.connect() as connection:
            rows = connection.execute(query, {"niche": niche_id}).fetchall()
        return [Gap.model_validate(row) for row in rows]
