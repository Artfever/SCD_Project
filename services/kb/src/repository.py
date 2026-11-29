"""All SQL of the knowledge base."""

import hashlib
from datetime import UTC, datetime
from typing import Any

from src.database import Database
from src.intelligence import Models
from src.models import (
    Card,
    CardWithChunks,
    Evidence,
    IngestionRun,
    SearchRequest,
    SourceRef,
    SourceStats,
    Stats,
    TagCount,
    UpsertResult,
)
from src.ranking import fuse

CARD_COLUMNS = list(Card.model_fields)
# Cards taken from each list before fusion, and fused cards given to the reranker
CANDIDATES = 50
RERANKED = 30
EMBED_BATCH = 128
# A card not fetched for this long counts as stale
STALE_DAYS = 30

UPSERT_CARD = f"""
INSERT INTO cards ({", ".join(CARD_COLUMNS)}, content_hash)
VALUES ({", ".join(f"%({column})s" for column in CARD_COLUMNS)}, %(content_hash)s)
ON CONFLICT (id) DO UPDATE SET
    {", ".join(f"{column} = EXCLUDED.{column}" for column in CARD_COLUMNS if column != "id")},
    content_hash = EXCLUDED.content_hash,
    updated_at = now()
"""

FILTERS = """
    (%(sources)s::text[] IS NULL OR c.source = ANY(%(sources)s))
AND (%(niche)s::text IS NULL OR %(niche)s = ANY(c.niche_tags)
     OR EXISTS (SELECT 1 FROM niche_cards n WHERE n.card_id = c.id AND n.niche_id = %(niche)s))
AND (%(after)s::date IS NULL OR c.published_at >= %(after)s)
AND (%(before)s::date IS NULL OR c.published_at <= %(before)s)
"""

# Any query word may match. Rare words count more (inverse document frequency); ts_rank_cd alone
# lets common words such as "tool" dominate. Best chunk per card.
KEYWORD_SEARCH = f"""
WITH terms AS (
    SELECT quote_literal(lexeme)::tsquery AS term
    FROM unnest(to_tsvector('english', %(query)s))
), total AS MATERIALIZED (
    SELECT count(*)::float AS n FROM chunks
-- MATERIALIZED: inlined, the counts below would run again for every matching row
), weights AS MATERIALIZED (
    SELECT term,
           ln(1 + total.n / (1 + (SELECT count(*) FROM chunks WHERE tsv @@ terms.term))) AS idf
    FROM terms, total
), hits AS (
    SELECT k.chunk_id, sum(w.idf) AS score
    FROM weights w JOIN chunks k ON k.tsv @@ w.term
    GROUP BY k.chunk_id
), matches AS (
    SELECT DISTINCT ON (k.card_id) k.chunk_id, k.card_id, k.text,
           -- Longer chunks match more words by chance, so they are damped slightly
           h.score / (1 + ln(1 + length(k.text) / 400.0)) AS score
    FROM hits h JOIN chunks k ON k.chunk_id = h.chunk_id JOIN cards c ON c.id = k.card_id
    WHERE {FILTERS}
    ORDER BY k.card_id, score DESC, k.position
)
SELECT m.*, c.name, c.summary, c.source, c.url, c.published_at
FROM matches m JOIN cards c ON c.id = m.card_id
ORDER BY m.score DESC, m.card_id
LIMIT %(limit)s
"""


def content_hash(card: CardWithChunks) -> str:
    # fetched_at changes on every run and must not count as a change
    exclude: Any = {"fetched_at": True, "also_seen": {"__all__": {"fetched_at"}}}
    return hashlib.sha256(card.model_dump_json(exclude=exclude).encode()).hexdigest()


VECTOR_SEARCH = f"""
WITH matches AS (
    SELECT DISTINCT ON (k.card_id)
           k.chunk_id, k.card_id, k.text,
           1 - (k.embedding OPERATOR(public.<=>) %(embedding)s::public.vector) AS score
    FROM chunks k JOIN cards c ON c.id = k.card_id
    WHERE k.embedding IS NOT NULL AND {FILTERS}
    ORDER BY k.card_id, score DESC, k.position
)
SELECT m.*, c.name, c.summary, c.source, c.url, c.published_at
FROM matches m JOIN cards c ON c.id = m.card_id
ORDER BY m.score DESC, m.card_id
LIMIT %(limit)s
"""


def vector_literal(values: list[float]) -> str:
    return "[" + ",".join(f"{value:.7g}" for value in values) + "]"


def search_parameters(request: SearchRequest, limit: int) -> dict[str, Any]:
    return {
        "query": request.query,
        "sources": request.sources,
        "niche": request.niche,
        "after": request.published_after,
        "before": request.published_before,
        "limit": limit,
    }


def evidence(row: dict[str, Any], retrieved_at: datetime) -> Evidence:
    return Evidence(
        evidence_id=row["chunk_id"],
        card_id=row["card_id"],
        name=row["name"],
        quote=row["text"],
        source=row["source"],
        url=row["url"],
        published_at=row["published_at"],
        retrieved_at=retrieved_at,
        score=float(row["score"]),
    )


class Repository:
    def __init__(self, database: Database, models: Models | None = None) -> None:
        self.database = database
        self.models = models

    def ping(self) -> None:
        with self.database.connect() as connection:
            connection.execute("SELECT 1")

    def upsert(self, cards: list[CardWithChunks]) -> UpsertResult:
        result = UpsertResult()
        with self.database.connect() as connection:
            for card in cards:
                digest = content_hash(card)
                old = connection.execute(
                    "SELECT content_hash FROM cards WHERE id = %s", (card.id,)
                ).fetchone()
                if old and old["content_hash"] == digest:
                    result.unchanged += 1
                    connection.execute(
                        "UPDATE cards SET fetched_at = %s WHERE id = %s",
                        (card.fetched_at, card.id),
                    )
                else:
                    result.added += old is None
                    result.updated += old is not None
                    values = card.model_dump(exclude={"chunks", "also_seen"})
                    values["content_hash"] = digest
                    connection.execute(UPSERT_CARD.encode(), values)
                    connection.execute("DELETE FROM chunks WHERE card_id = %s", (card.id,))
                    for position, text in enumerate(card.chunks):
                        connection.execute(
                            "INSERT INTO chunks (chunk_id, card_id, position, text) "
                            "VALUES (%s, %s, %s, %s)",
                            (f"{card.id}#c{position}", card.id, position, text),
                        )
                primary = SourceRef(source=card.source, url=card.url, fetched_at=card.fetched_at)
                for seen in [primary, *card.also_seen]:
                    connection.execute(
                        "INSERT INTO card_sources (card_id, platform, url, fetched_at) "
                        "VALUES (%s, %s, %s, %s) ON CONFLICT (card_id, platform, url) "
                        "DO UPDATE SET fetched_at = EXCLUDED.fetched_at",
                        (card.id, seen.source, seen.url, seen.fetched_at),
                    )
        self.embed_missing()
        return result

    def embed_missing(self) -> int:
        """Embed every chunk that has no vector yet, one batch per transaction."""
        if self.models is None:
            return 0
        total = 0
        while True:
            with self.database.connect() as connection:
                rows = connection.execute(
                    "SELECT chunk_id, text FROM chunks WHERE embedding IS NULL "
                    "ORDER BY chunk_id LIMIT %s FOR UPDATE SKIP LOCKED",
                    (EMBED_BATCH,),
                ).fetchall()
                if not rows:
                    return total
                vectors = self.models.embed_documents([row["text"] for row in rows])
                connection.cursor().executemany(
                    "UPDATE chunks SET embedding = %s::public.vector WHERE chunk_id = %s",
                    [
                        (vector_literal(vector), row["chunk_id"])
                        for row, vector in zip(rows, vectors, strict=True)
                    ],
                )
                total += len(rows)

    def get(self, card_id: str) -> Card | None:
        query = f"SELECT {', '.join(CARD_COLUMNS)} FROM cards WHERE id = %s"
        with self.database.connect() as connection:
            row = connection.execute(query.encode(), (card_id,)).fetchone()
        return Card.model_validate(row) if row else None

    def search(self, request: SearchRequest) -> list[Evidence]:
        # Without models only keyword search is possible
        mode = request.mode if self.models is not None else "keyword"
        limit = request.k if mode in ("keyword", "vector") else CANDIDATES
        keyword: list[dict[str, Any]] = []
        vector: list[dict[str, Any]] = []
        embedding = None
        if self.models is not None and mode != "keyword":
            embedding = vector_literal(self.models.embed_query(request.query))
        with self.database.connect() as connection:
            parameters = search_parameters(request, limit)
            if mode != "vector":
                keyword = connection.execute(KEYWORD_SEARCH.encode(), parameters).fetchall()
            if embedding is not None:
                parameters["embedding"] = embedding
                vector = connection.execute(VECTOR_SEARCH.encode(), parameters).fetchall()
        now = datetime.now(UTC)
        if mode in ("keyword", "vector"):
            return [evidence(row, now) for row in keyword + vector]
        # The chunk found by meaning is usually the better quote, so it wins over the keyword one
        rows = {row["card_id"]: row for row in keyword} | {row["card_id"]: row for row in vector}
        fused = fuse([[r["card_id"] for r in keyword], [r["card_id"] for r in vector]])
        ranked = [rows[card_id] | {"score": score} for card_id, score in fused]
        if mode == "rerank" and ranked and self.models is not None:
            ranked = ranked[: max(RERANKED, request.k)]
            documents = [
                f"{row['name']}. {row['summary'][:300]} {row['text']}"[:1200] for row in ranked
            ]
            scores = self.models.rerank(request.query, documents)
            order = [row["card_id"] for row in ranked]
            by_model = [card for _, card in sorted(zip(scores, order, strict=True), reverse=True)]
            # The reranker alone ranked worse than hybrid search (eval/retrieval), so both vote
            ranked = [
                rows[card_id] | {"score": score} for card_id, score in fuse([order, by_model])
            ]
        return [evidence(row, now) for row in ranked[: request.k]]

    def record_run(self, run: IngestionRun) -> None:
        with self.database.connect() as connection:
            connection.execute(
                "INSERT INTO ingestion_runs "
                "(run_id, source, added, updated, unchanged, dropped) VALUES "
                "(%(run_id)s, %(source)s, %(added)s, %(updated)s, %(unchanged)s, %(dropped)s) "
                "ON CONFLICT (run_id, source) DO NOTHING",
                run.model_dump(),
            )

    def stats(self) -> Stats:
        with self.database.connect() as connection:
            sources = connection.execute(
                "SELECT source, count(*) AS cards, max(published_at) AS newest_published, "
                "max(fetched_at) AS last_fetched FROM cards GROUP BY source ORDER BY source"
            ).fetchall()
            counts = connection.execute(
                "SELECT (SELECT count(*) FROM chunks) AS chunks, "
                "(SELECT count(*) FROM chunks WHERE embedding IS NULL) "
                "AS chunks_without_embedding, "
                "(SELECT count(*) FROM cards WHERE fetched_at < now() - make_interval(days => %s)) "
                "AS stale_cards",
                (STALE_DAYS,),
            ).fetchone()
            tags = connection.execute(
                "SELECT tag, count(*) AS cards FROM cards, unnest(niche_tags) AS tag "
                "GROUP BY tag ORDER BY cards DESC, tag LIMIT 25"
            ).fetchall()
        assert counts is not None
        rows = [SourceStats.model_validate(row) for row in sources]
        return Stats(
            cards=sum(row.cards for row in rows),
            sources=rows,
            top_tags=[TagCount.model_validate(row) for row in tags],
            **counts,
        )
