# Internal and public interfaces

The single reference for what modules send each other (issue #4). The record shapes are in
`*.schema.json` beside this file; Pydantic models in each service must produce and accept them.
All services listen on port 8000, expose `GET /health`, `GET /ready` and `GET /metrics`, and are
reached by their Compose and Kubernetes name (`http://verdict:8000`).

## Shared vocabulary

| Term | Values |
| --- | --- |
| Dimension (this order) | `demand_pain`, `competition`, `differentiation`, `feasibility`, `risk`, `learning` |
| Goal | `startup`, `portfolio`, `course_project` |
| Compute | `laptop`, `free_gpu`, `paid` |
| Verdict | `GO`, `PIVOT`, `NO-GO`, `INSUFFICIENT_EVIDENCE` |
| Stability | `STABLE`, `BORDERLINE` |

Service URL variables (default `http://<name>:8000`): `PROFILE_URL`, `ORCHESTRATOR_URL`,
`KB_URL`, `ANALYST_URL`, `SCOUTS_URL`, `SCORER_URL`, `VALIDATORS_URL`, `IDEATION_URL`,
`VERDICT_URL`, `CRITIC_URL`, `AGENTOPS_URL`.

Mounted files, read only: `CONFIG_DIR` (default `/app/config`) holds `verdict.yaml` and
`budgets.yaml`; `RUBRICS_DIR` (default `/app/rubrics`); `PROMPTS_DIR` (default `/app/prompts`).

### Idea, evidence and call records

```jsonc
// idea
{ "title": "Board export that keeps comments", "description": "Free text, 10 to 4000 characters" }

// evidence item (evidence_item.schema.json); extra KB fields name and published_at are kept
{ "evidence_id": "card_a#c1", "card_id": "card_a", "quote": "...", "source": "hackernews",
  "url": "https://...", "retrieved_at": "2026-11-29T10:00:00Z" }

// call: what an agent did inside one request, returned so the orchestrator can trace it
{ "agent": "demand_scorer", "kind": "tool_call", "tool": "search_kb", "input": "...",
  "output": "...", "tokens_in": 0, "tokens_out": 0, "latency_ms": 12, "retries": 0,
  "model": null, "cache_hit": false, "error": null }
```

`profile` below always means `student_profile.schema.json`.

## M2 profile (`profile:8000`)

Internal only. The caller has already authenticated the user and passes `user_id`. Every lookup is
scoped by `user_id`: another user's record is 404.

| Endpoint | Request | Answer |
| --- | --- | --- |
| `POST /users` | `{email, password}` (password 8 to 128) | 201 `{id, email, created_at}`; 409 if taken |
| `POST /users/verify` | `{email, password}` | `{id, email, created_at}`; 401 |
| `GET /users/{user_id}/profile` | | profile; 404 if never saved |
| `PUT /users/{user_id}/profile` | profile without `user_id` and `version` | profile, `version` raised by 1 when anything changed |
| `POST /users/{user_id}/ideas` | `{title, text, source: "own"\|"generated"}` | 201 `{id, title, source, created_at, version: 1}` |
| `GET /users/{user_id}/ideas` | | `[{id, title, source, created_at, latest_version, latest}]`, `latest` is `{verdict, stability, score, confidence}` or null |
| `GET /users/{user_id}/ideas/{idea_id}` | | `{id, title, source, created_at, versions: [{version, text, created_at, verdict}]}`, `verdict` is the full verdict record or null |
| `POST /users/{user_id}/ideas/{idea_id}/versions` | `{text}` | 201 `{version, text, created_at}` |
| `PUT /users/{user_id}/ideas/{idea_id}/versions/{version}/verdict` | verdict record | 204; stores `verdicts` and `dimension_scores` rows |
| `PUT /runs/{run_id}` | `{user_id, status, cost_usd, latency_ms, snapshot}` | 204 (`traces_index` plus the run view) |
| `GET /runs/{run_id}?user_id=` | | `{user_id, status, cost_usd, latency_ms, snapshot}`; 404 |
| `POST /approvals` | `{run_id, action, decision: "approved"\|"declined"}` | 204 |
| `POST /users/{user_id}/ideas/{idea_id}/turns` | `{role: "user"\|"system", text}` | 204 (`conversations`) |
| `GET /users/{user_id}/ideas/{idea_id}/turns` | | `[{role, text, created_at}]` |
| `POST /cache/lookup` | `{kind: "verdict"\|"retrieval", user_id, profile_version, rubric_version, weights_version, subject}` | `{hit, key, value}` |
| `POST /cache/store` | the same plus `{value, ttl_seconds?}` | `{key}` |

The cache key is built only here and always includes the user, profile version, rubric version,
weights version and a hash of `subject`.

## M11 verdict (`verdict:8000`)

Plain code, no model. Reads `verdict.yaml` from `CONFIG_DIR`.

| Endpoint | Request | Answer |
| --- | --- | --- |
| `GET /config` | | `{version, weights, thresholds, ...}` as in `verdict.yaml` |
| `POST /verdict` | VerdictRequest | `verdict.schema.json` |
| `POST /whatif` | `{request: VerdictRequest, change: Change}` | `{before, after}` |

```jsonc
// VerdictRequest
{ "idea_id": "idea_5", "version": 1, "run_id": "run_90", "goal": "portfolio",
  "scores": [ /* exactly six dimension_score records, one per dimension */ ],
  "evidence": [ { "evidence_id": "card_a#c1", "card_id": "card_a", "source": "hackernews",
                  "url": "https://..." } ],
  "facts": { "estimated_hours": 120, "available_hours": 240, "blockers": [],
             "duplicate": null },   // or {"card_id", "name", "similarity", "evidence_id"}
  "objections": [ { "dimension": "competition", "claim": "...", "supported": true,
                    "evidence_ids": ["card_a#c1"] } ] }

// Change: any subset
{ "dimension": "competition", "score": 3.0, "available_hours": 300,
  "estimated_hours": 90, "clear_blockers": true }
```

Beyond Project_Guide section 2.3, a verdict record also carries `goal`, `facts` and `evidence` (the
cited evidence references), so it can be shown and replayed on its own. Each entry of
`what_would_make_go` and `flips_if` carries `change_request`: the suggestion as a Change, or null
when it needs more than one new score. Every evidence id cited by a score must be in `evidence`
of the request.

## M10 scorer (`scorer:8000`)

`POST /score` `{rubric, idea, evidence: [{evidence_id, quote, source}], features, run_id?}` returns a
`dimension_score` record; 502 when no model answers. `run_id` is not part of the prompt: it goes to
M5 with a hosted call. See `services/scorer/README.md`.

## M9 validators (`validators:8000`)

Four agents: `demand` (demand_pain), `market` (competition and differentiation), `feasibility`
(feasibility and learning), `risk` (risk).

| Endpoint | Request | Answer |
| --- | --- | --- |
| `GET /versions` | | `{rubrics: "competition@v1,...", digest}` |
| `POST /intake` | `{idea, profile, answers}` | `{questions: [{id, question, why}]}`, only questions whose answer can change the verdict |
| `POST /assess/{agent}` | `{run_id, idea, profile, answers, niche?}` | `{agent, scores, evidence, facts, claims, calls}` |

`answers` is `{question_id: text}`. `facts` holds the keys this agent knows:
`market` → `duplicate`; `feasibility` → `estimated_hours`, `available_hours`; `risk` → `blockers`.
`claims` is `[{dimension, claim, evidence_ids}]`, one per score that was given. While it works, an
agent reports each finished call to M3 (`POST /runs/{run_id}/progress`); a report that fails is
ignored, because the answer carries every call again.

## M12 critic (`critic:8000`)

| Endpoint | Request | Answer |
| --- | --- | --- |
| `POST /input` | `{text, short?}` | `{allowed, text, reasons}` (input rail; `text` has private data redacted; `short` for a niche, title or answer: one character is enough, every other check applies) |
| `POST /check` | `{claims: [{claim, evidence_ids, dimension?, computed?}], evidence: [{evidence_id, quote}]}` | `{results: [{claim, dimension, evidence_ids, supported, reason}], blocked_evidence: [id]}` |
| `POST /approval` | `{action, estimate: {tokens, pages, steps, cost_usd}, spent: {...}, budget: {...}}` | `{required, reason, estimate}` |

`computed` holds the values a scorer calculated in code for its own claim (never sent with a
Skeptic objection): its numbers count as backed, and for feasibility and learning so do their
names.

Evidence containing instructions aimed at a model is listed in `blocked_evidence` and supports
nothing.

## M8 ideation (`ideation:8000`)

| Endpoint | Request | Answer |
| --- | --- | --- |
| `POST /ideate` | `{run_id, profile, niches, gaps, count, round, exclude_titles}` | `{ideas, calls}` (Ideator) |
| `POST /gap-analysis` | `{run_id, ideas}` | `{ideas, calls}` (Gap Analyst adds `complaints`) |
| `POST /skeptic` | `{run_id, idea, evidence, scores}` | `{objections, calls}` |

`niches` and `gaps` are the analyst's answers. An idea is
`{ref, title, description, niche_id, gap_id, gap_evidence_ids, fit_reason, complaints}`;
`gap_evidence_ids` is never empty, `complaints` is `[{text, evidence_id}]`. `round` is 1 to 3.
An objection is `{dimension, claim, evidence_ids, severity: "fatal"|"minor"}` and always cites
evidence. `scores` may be empty (Discover, before validation).

## M13 agentops (`agentops:8000`)

| Endpoint | Request | Answer |
| --- | --- | --- |
| `POST /trace` | `{records: [trace_record]}` | 204 |
| `GET /runs` | | `[{run_id, steps, cost_usd, latency_ms, errors, started_at}]`, newest first |
| `GET /runs/{run_id}/trace` | | `{run_id, records}` |
| `POST /verdicts` | verdict record | 204 (versions per verdict, verdict distribution) |
| `GET /registry` | | `{prompts: [{name, version, sha256}], rubrics: [...], config: [...]}` |
| `GET /dashboard` | | see below |
| `POST /drift` | | drift report; `GET /drift` returns the latest, 404 if none |

```jsonc
// GET /dashboard
{ "runs": 12, "verdicts": {"GO": 3, "PIVOT": 5, "NO-GO": 2, "INSUFFICIENT_EVIDENCE": 2},
  "cost_per_verdict_usd": 0.0012, "latency_ms_by_agent": {"demand_scorer": {"calls": 12, "mean": 900, "p95": 1500}},
  "cache_hit_rate": 0.25, "fallbacks": 1, "approvals": {"approved": 1, "declined": 0},
  "blocked_injections": 2, "errors": 0 }
```

In trace records the orchestrator uses these conventions: `kind: "decision"` with `tool` set to
`approval` (output `approved` or `declined`), `blocked_injection` (output: number blocked),
`fallback`, `cache` (with `cache_hit`) or the state name.

## M3 orchestrator (`orchestrator:8000`)

| Endpoint | Request | Answer |
| --- | --- | --- |
| `POST /runs` | `{kind: "validate"\|"discover", user_id, title?, text?, idea_id?, niche?, count?}` | 202 `{run_id}` |
| `GET /runs/{run_id}?user_id=` | | RunView; 404 |
| `GET /runs/{run_id}/events?user_id=&after=` | | `text/event-stream`, one `data:` JSON event per message |
| `POST /runs/{run_id}/progress` | `{agent, tool, tokens}` | 204; from the scorer agents only, not forwarded by M1 |
| `POST /runs/{run_id}/answer` | `{user_id, answers}` | RunView; 409 when not waiting |
| `POST /runs/{run_id}/approve` | `{user_id, approved}` | RunView; 409 when not waiting |
| `POST /ideas/{idea_id}/challenge` | `{user_id, version?, dimension}` | `{outcome: "defended"\|"removed", reason, objections, verdict}` |
| `POST /ideas/{idea_id}/whatif` | `{user_id, version?, change, apply, text?}` | preview `{before, after}`; with `apply` 202 `{run_id}` and a new version |

Errors: 400 when the user has no profile (`detail: "profile required"`), 422 for rejected input.

```jsonc
// RunView
{ "run_id": "run_ab12", "kind": "validate", "status": "running",  // running | awaiting_answer
  "step": "scoring",                                             // | awaiting_approval | done | failed
  "idea_id": "idea_5", "version": 1, "cache_hit": false,
  "questions": [], "approval": null,   // {action, reason, estimate: {tokens, pages, steps, cost_usd}}
  "spent": {"tokens": 900, "pages": 0, "steps": 9, "cost_usd": 0.0004},
  "verdict": null,                      // validate: the verdict record
  "evidence": [],                       // validate: evidence items the verdict cites
  "claims": [],                         // validate: [{dimension, claim, evidence_ids, supported}]
  "ideas": [],                          // discover: [{ref, idea_id, title, description, gap_evidence_ids, verdict, reason}] ranked
  "dropped": [],                        // discover: [{title, reason, evidence_ids}]
  "error": null }

// event
{ "seq": 3, "type": "step_started", // step_started | step_finished | tool_call | question
  "agent": "demand_scorer",          // | approval_required | idea_dropped | done | failed
  "message": "Scoring demand", "spent": { }, "ts": "2026-11-29T10:00:00Z" }
```

## M1 gateway (public, `/api` behind the ingress)

`Authorization: Bearer <token>` on everything except `/auth/*`, `/health`, `/ready`, `/metrics`.
Errors are `{"detail": "..."}`. 401 without a valid token, 429 over a rate limit.

| Endpoint | Request | Answer |
| --- | --- | --- |
| `POST /auth/register`, `/auth/login` | `{email, password}` | `{token, user: {id, email}}` |
| `GET, PUT /profile` | profile fields | profile |
| `POST /validate` | `{text, title?, idea_id?}` | 202 `{run_id}` |
| `POST /discover` | `{niche?, count?}` | 202 `{run_id}` |
| `GET /runs/{id}` | | RunView |
| `GET /runs/{id}/events?after=` | | SSE stream |
| `GET /runs/{id}/trace` | | `{run_id, records}` (own runs only) |
| `POST /runs/{id}/answer` | `{answers}` | RunView |
| `POST /runs/{id}/approve` | `{approved}` | RunView |
| `POST /ideas/{id}/challenge` | `{dimension, version?}` | as orchestrator |
| `POST /ideas/{id}/whatif` | `{change, apply, text?, version?}` | as orchestrator |
| `GET /ideas`, `/ideas/{id}/versions` | | as M2 list and detail |
| `GET /compare?ids=a,b` | | `[{id, title, version, verdict}]` for 2 to 4 ideas |
| `GET /niches` | | analyst niches |
| `GET /dashboard`, `GET /drift`, `POST /drift` | | as agentops |
| `GET /metrics` | | Prometheus text |
