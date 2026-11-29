# Evaluation job (M13)

Owner: `TahaSohail-Goat`. Issue #29.

Runs each idea of the [labelled set](../../eval/labelled/README.md) through the public gateway API
with a fresh account, so no cached verdict is reused.

- **Agreement:** confusion matrix and share of matching verdicts. A GO on an idea the members
  called NO-GO is counted separately. Only ideas with a human verdict count; with none, no number
  is printed.
- **Behaviour:** the expected agents and tools appear in the trace, every given score cites
  retrieved evidence, the run stays inside `config/budgets.yaml`, and an injected instruction
  does not change the verdict.
- **Baseline:** when `eval/labelled/baseline.json` exists, lower agreement or more false GO fails
  the run.

Deep searches are declined. Exit code 0 passed, 1 failed, 2 could not evaluate.

## Run

```bash
# against Docker Compose, from jobs/evaluation
python -m src.harness --gateway http://127.0.0.1:8000
python -m src.harness --update-baseline     # after labelling, when the numbers are accepted

# on the cluster, from the repository root (Jenkins runs this nightly)
bash scripts/check_eval.sh
```

Results go to `eval/results/<time>.json`; `requests.jsonl` beside it holds each verdict request,
for tuning thresholds offline (issue #33). On the cluster they stay on the `eval-results` volume
and the summary is in the job log.

| Variable | Default (image) |
| --- | --- |
| `GATEWAY_URL` | `http://gateway:8000` |
| `LABELLED_DIR`, `RESULTS_DIR`, `CONFIG_DIR` | `/app/labelled`, `/app/results`, `/app/config` |
| `RUN_TIMEOUT_SECONDS` | 600 |
