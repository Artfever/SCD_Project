# M3 Orchestrator

Owner: `TahaSohail-Goat`. Issues #10, #22 and the replay command of #28.

Runs the Validate and Discover workflows and reports their progress. It calls the other modules
and passes their answers on; **it never computes or edits a verdict** (that is M11).
Interfaces: [contracts/API.md](../../contracts/API.md), "M3 orchestrator".

## Validate

```mermaid
stateDiagram-v2
    [*] --> intake
    intake --> evidence : after any clarifying questions
    evidence --> store : cached verdict
    evidence --> scoring : four agents in parallel
    scoring --> deep_search : thin evidence
    scoring --> challenge
    deep_search --> challenge : approved or declined
    challenge --> verdict : skeptic, then critic
    verdict --> store : M11 decides
    store --> done
    done --> [*]
```

## Discover

```mermaid
stateDiagram-v2
    [*] --> niches
    niches --> ideate
    ideate --> gap_analysis
    ideate --> validate : no new ideas
    gap_analysis --> skeptic
    skeptic --> critic
    critic --> ideate : too few survivors, at most 3 rounds
    critic --> validate
    validate --> rank : each survivor runs the Validate workflow
    rank --> done
    done --> [*]
```

Ideas are dropped when the critic finds a fatal objection backed by evidence. Discover never stops
to ask questions or to offer a deeper search.

## Behaviour

| Topic | Rule |
| --- | --- |
| Pauses | `awaiting_answer` (questions) and `awaiting_approval` (deep search, over budget) |
| Retries | `retries` and `timeouts_seconds` in `budgets.yaml`; only unreachable or 5xx |
| Failed agent | Its dimensions abstain and the run continues. All four failing fails the run |
| Budgets | Steps, tokens, pages and cost, checked before each step; over budget asks first. M5 adds hard caps per run |
| Live progress | The scorer agents report each call as it finishes, so it is shown and charged at once; calls of other agents appear when their step ends |
| Injection | Evidence the critic blocks is removed; a score left without evidence abstains |
| Cache | Verdict cache in M2. Degraded or thin results are not cached |
| Re-runs | Agent answers are reused when their inputs did not change; only feasibility reads the profile |
| Traces | Every state, call, decision and inner agent call, sent to M13 and logged as JSON lines |

A step is one call to an agent service. Tokens come from the `calls` the agents report (estimated
as characters / 4 when a model reports none); cost is tokens times `price_per_1k_tokens_usd`.

## Replay

Re-runs a stored run from its trace with no other service running:

```bash
python -m src.replay <run_id> --agentops http://agentops:8000
python -m src.replay <run_id> --file trace.json --config-dir ../../config
```

Exit code 0: same verdicts and the verdict engine received the same requests. 1: something
differs. 2: the trace cannot be used. Validate and Discover runs can be replayed, challenges not.

## Settings

| Variable | Default |
| --- | --- |
| `PROFILE_URL`, `KB_URL`, `ANALYST_URL`, `SCOUTS_URL`, `VALIDATORS_URL`, `IDEATION_URL`, `VERDICT_URL`, `CRITIC_URL`, `AGENTOPS_URL` | `http://<name>:8000` |
| `CONFIG_DIR` (needs `budgets.yaml`) | `/app/config` |
| `MAX_ACTIVE_RUNS`, `MAX_RUNS_PER_USER` | 20, 3 |
| `PAUSE_TIMEOUT_SECONDS` | 1800 |
| `MEMO_TTL_SECONDS` | 3600 |

## Limits

- Run state is in memory: **run one replica**. Finished runs are reloaded from M2 after a restart;
  a run that was running or waiting is marked failed and has to be started again.
- Pages found by a deep search reach the knowledge base only at the next ingestion, so the
  immediate re-score uses the same cards.
- Token counts are estimates.
- Challenge and what-if need the run that produced the verdict to be stored in M2.
- A what-if of hours or build estimate is applied to the idea as it is. A score or blocker change
  needs the idea rewritten by the student: the scorers judge the new text, so the suggested score
  is not promised.

## Tests

```bash
python -m pytest tests
```

`tests_support.py` is an in-memory stand-in for every other module.
