"""CI retrieval quality gate: fail when search gets worse than the stored baseline."""

import json
import os

import pytest
from evaluate import BASELINE, evaluate, read_corpus, read_queries, score

# Allowed drop below the baseline before the gate fails (absorbs small differences between CPUs)
TOLERANCE = 0.02


def test_at_least_twenty_queries_with_known_cards() -> None:
    queries = read_queries()
    ids = {card.id for card in read_corpus()}
    assert len(queries) >= 20
    for query in queries:
        assert query["relevant"], query["id"]
        assert set(query["relevant"]) <= ids, query["id"]  # type: ignore[arg-type]


def test_metrics() -> None:
    result = score(["a", "x", "b"], {"a", "b", "c"})
    assert result["recall@5"] == pytest.approx(2 / 3)
    assert result["mrr@10"] == 1.0
    assert score(["x"], {"a"})["ndcg@10"] == 0.0


@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="needs a database")
def test_quality_is_not_below_the_baseline() -> None:
    baseline = json.loads(BASELINE.read_text("utf-8"))
    report = evaluate(os.environ["TEST_DATABASE_URL"])
    print(json.dumps(report, indent=2))
    for mode in ("hybrid", "rerank"):
        for name, expected in baseline[mode].items():
            assert report[mode][name] >= expected - TOLERANCE, f"{mode} {name} dropped"
