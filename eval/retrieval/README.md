# Retrieval evaluation

| File | Content |
| --- | --- |
| `queries.jsonl` | 22 queries with the ids of the relevant cards |
| `corpus.jsonl.gz` | Frozen set of 1,607 cards: every pooled candidate plus 1,200 others |
| `baseline.json` | Metrics the CI gate compares against |
| `evaluate.py` | Runs every search mode in a throwaway database schema |

**Review needed:** the queries and judgements are an AI draft. For the course they must be
hand-written: check each one, rewrite where needed, add your own, then update the baseline.

Judging: the top 8 results of keyword, vector and reranked search were pooled per query. A card is
relevant if the product itself does what the query asks. Cards nobody pooled count as not relevant.

```bash
export TEST_DATABASE_URL=postgresql://postgres:<password>@127.0.0.1:5433/scd
python eval/retrieval/evaluate.py                    # print metrics
python eval/retrieval/evaluate.py --write-baseline   # after a deliberate change
python -m pytest eval/retrieval                      # what CI runs
```

The gate fails when hybrid or reranked search falls more than 0.02 below the baseline.
