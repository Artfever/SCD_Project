# M13 AgenticOps

Owner: `TahaSohail-Goat`. Issues #28, #29.

Shows and records what the agents did. The orchestrator sends the records; interfaces are in
[contracts/API.md](../../contracts/API.md).

| Endpoint | Purpose |
| --- | --- |
| `POST /trace` | Store trace records (at most 500 per call) |
| `GET /runs`, `GET /runs/{run_id}/trace` | Run summaries and one full trace |
| `POST /verdicts` | Keep each verdict with the engine, rubric and weight versions it used |
| `GET /registry` | Prompt, rubric and config files with version and SHA-256 |
| `GET /dashboard` | Cost per verdict, latency per agent, cache hits, fallbacks, approvals, blocked injections |
| `POST /drift`, `GET /drift` | Compute a drift report, or return the latest one |
| `GET /metrics` | Counters for stored and rejected records |

## Storage

Append-only files under `TRACE_DIR`: `traces/<run_id>.jsonl`, `verdicts.jsonl`, `drift/*.json`.
Run ids are checked against a strict pattern before they become file names. Each record is also
written to stdout, with long input and output cut. One run may hold at most 20 MB. Nothing is
deleted automatically.

Budgets are enforced by the orchestrator; the caps it uses are listed under `config` in
`/registry`. Replaying a run is done by the orchestrator from the stored trace.

## Drift report

Compares with the previous report: stale cards, age of the newest item per source, missing
embeddings, niche coverage and the share of each verdict. `python -m src.drift` asks the running
service for a new report (CronJob `k8s/drift-cronjob.yaml`).

| Variable | Default |
| --- | --- |
| `TRACE_DIR` | `/app/traces` (needs a volume to survive restarts) |
| `PROMPTS_DIR`, `RUBRICS_DIR`, `CONFIG_DIR` | `/app/prompts`, `/app/rubrics`, `/app/config` |
| `KB_URL`, `ANALYST_URL` | `http://kb:8000`, `http://analyst:8000` |
| `AGENTOPS_URL` | Used by `python -m src.drift` only |
