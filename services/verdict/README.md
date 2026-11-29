# M11 Verdict Engine

Owner: `TahaSohail-Goat`. Issues #7, #19 and #33.

Turns six evidence-backed scores into `GO`, `PIVOT`, `NO-GO` or `INSUFFICIENT_EVIDENCE`. Plain code:
no model, no network, no database. The same request always gives the same answer.

| Endpoint | Purpose |
| --- | --- |
| `POST /verdict` | The verdict record (`contracts/verdict.schema.json`) |
| `POST /whatif` | The verdict before and after a hypothetical change |
| `GET /config` | The rules in force |
| `GET /ready` | 503 until `verdict.yaml` is loaded and valid |
| `GET /metrics` | Decisions by verdict |

Request shapes are in [contracts/API.md](../../contracts/API.md). Rules come from `verdict.yaml`
in `CONFIG_DIR` (default `/app/config`; a ConfigMap on Kubernetes).

## Order of decisions

1. **Evidence gate**: at least 3 independent cards on 2 platforms, counting only evidence that a
   score cites. Otherwise `INSUFFICIENT_EVIDENCE`.
2. **Feasibility gate**: estimated hours fit the available hours, else `NO-GO` with the gap. With no
   estimate at all the answer is `INSUFFICIENT_EVIDENCE`.
3. **Risk gate**: no named blocker and a risk score above 0, else `NO-GO` naming it.
4. **Duplicate gate**: an existing product with the same core features needs a differentiation of at
   least 3, else `NO-GO` naming the product.
5. **Abstentions**: if any of the first five dimensions has no score, `INSUFFICIENT_EVIDENCE`. A
   missing learning score only rescales the other weights.
6. **Confidence**: `0.7 * mean dimension confidence + 0.3 * min(1, sources / 5)`, below 0.5 abstains.
7. **Score**: at or above `T_go` with nothing under the floor is `GO`; else at or above `T_no` is
   `PIVOT` naming the weakest dimension; else `NO-GO`.

Challenge objections the critic accepted are applied before these steps: 0.5 off the score (at most
1.0) and 0.1 off the confidence each.

**Stability**: 14 more runs (each weight moved 20 percent both ways, the least confident score moved
one point both ways). Any different result marks the verdict `BORDERLINE` and lists what flipped it.

**What would make this GO**: failed gates first, then the smallest rise of one score (or two) in
half points that gives a stable GO, or failing that any GO. A verdict held back by missing evidence
gets no suggested change, only the list of what is missing.

## Tuning

```bash
cd services/verdict
python -m src.tune --requests ../../eval/results/requests.jsonl \
  --config ../../config/verdict.yaml --report ../../eval/results/tuning.md
```

Prints the confusion matrix before and after, with false GO on its own, and proposes values. It
never edits `verdict.yaml`: copy the values in, raise `version`, and run the evaluation again.
