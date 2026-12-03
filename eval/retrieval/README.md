# Retrieval evaluation

| File | Content |
| --- | --- |
| `queries.jsonl` | 22 queries with the ids of the relevant cards |
| `corpus.jsonl.gz` | Frozen set of 1,607 cards: every pooled candidate plus 1,200 others |
| `baseline.json` | Metrics the CI gate compares against |
| `evaluate.py` | Runs every search mode in a throwaway database schema |

**Origin:** The queries were drafted by an AI and then reworded by the members (q01 to q11 by Muhammad
Shaheer, q12 to q22 by Taha Sohail, as reported by Muhammad Shaheer on 2026-12-04). They keep
the draft's topics, and the relevant cards are those picked for the draft, so they are **not
hand-written** and that course requirement is not met.
To meet it, the members would have to write at least 20 queries of their own and pick the cards.

Judging: the top 8 results of keyword, vector and reranked search were pooled per query. A card is
relevant if the product itself does what the query asks. Cards nobody pooled count as not relevant.

```bash
export TEST_DATABASE_URL=postgresql://postgres:<password>@127.0.0.1:5433/scd
python eval/retrieval/evaluate.py                    # print metrics
python eval/retrieval/evaluate.py --write-baseline   # after a deliberate change
python -m pytest eval/retrieval                      # what CI runs
```

The gate fails when hybrid or reranked search falls more than 0.02 below the baseline.
