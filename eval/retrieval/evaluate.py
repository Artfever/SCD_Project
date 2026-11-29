"""Measure retrieval quality of the knowledge base on a frozen corpus.

python eval/retrieval/evaluate.py                 # print the metrics of every search mode
python eval/retrieval/evaluate.py --write-baseline

Needs TEST_DATABASE_URL (a PostgreSQL with pgvector). Everything happens in a throwaway schema.
"""

import argparse
import gzip
import json
import math
import os
import sys
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "services" / "kb"))

import psycopg  # noqa: E402

from src.database import Database  # noqa: E402
from src.intelligence import Models, load_models  # noqa: E402
from src.models import CardWithChunks, SearchRequest  # noqa: E402
from src.repository import Repository  # noqa: E402

MODES = ("keyword", "vector", "hybrid", "rerank")
CORPUS = HERE / "corpus.jsonl.gz"
QUERIES = HERE / "queries.jsonl"
BASELINE = HERE / "baseline.json"


def read_corpus() -> list[CardWithChunks]:
    text = gzip.decompress(CORPUS.read_bytes()).decode()
    return [CardWithChunks.model_validate_json(line) for line in text.split("\n") if line]


def read_queries() -> list[dict[str, object]]:
    return [json.loads(line) for line in QUERIES.read_text("utf-8").splitlines() if line]


def score(ranked: list[str], relevant: set[str]) -> dict[str, float]:
    """recall@k is the share of the relevant cards found, capped at what k places can hold."""
    result = {
        f"recall@{k}": len(set(ranked[:k]) & relevant) / min(k, len(relevant)) for k in (5, 10)
    }
    result["mrr@10"] = next(
        (1 / rank for rank, card in enumerate(ranked[:10], start=1) if card in relevant), 0.0
    )
    gain = sum(1 / math.log2(r + 1) for r, c in enumerate(ranked[:10], start=1) if c in relevant)
    ideal = sum(1 / math.log2(r + 1) for r in range(1, min(10, len(relevant)) + 1))
    result["ndcg@10"] = gain / ideal
    return result


@contextmanager
def throwaway_repository(url: str, models: Models | None) -> Iterator[Repository]:
    schema = f"eval_{uuid.uuid4().hex}"
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(f"CREATE SCHEMA {schema}".encode())
    separator = "&" if "?" in url else "?"
    try:
        dsn = f"{url}{separator}options=-csearch_path%3D{schema}%2Cpublic"
        yield Repository(Database(dsn), models)
    finally:
        with psycopg.connect(url, autocommit=True) as admin:
            admin.execute(f"DROP SCHEMA {schema} CASCADE".encode())


def evaluate(url: str) -> dict[str, dict[str, float]]:
    cards, queries = read_corpus(), read_queries()
    with throwaway_repository(url, load_models()) as repository:
        for start in range(0, len(cards), 200):
            repository.upsert(cards[start : start + 200])
        report = {}
        for mode in MODES:
            totals: dict[str, float] = {}
            for query in queries:
                request = SearchRequest(query=str(query["query"]), k=10, mode=mode)
                ranked = [hit.card_id for hit in repository.search(request)]
                relevant = {str(card) for card in list(query["relevant"])}  # type: ignore[call-overload]
                for name, value in score(ranked, relevant).items():
                    totals[name] = totals.get(name, 0.0) + value
            report[mode] = {name: round(total / len(queries), 4) for name, total in totals.items()}
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write-baseline", action="store_true")
    args = parser.parse_args()
    report = evaluate(os.environ["TEST_DATABASE_URL"])
    print(f"{len(read_queries())} queries, {len(read_corpus())} cards")
    for mode, metrics in report.items():
        print(f"{mode:8s}", "  ".join(f"{k}={v:.3f}" for k, v in metrics.items()))
    if args.write_baseline:
        BASELINE.write_text(json.dumps(report, indent=2) + "\n", "utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
