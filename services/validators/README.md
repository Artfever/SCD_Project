# M9 Validation agents

Owner: `TahaSohail-Goat`. Issue #18.

Four agents score an idea under the rubrics in `rubrics/`. Each cites evidence ids or abstains.
Shapes are in [contracts/API.md](../../contracts/API.md). Each search and model call is reported to
the orchestrator as it finishes, so the run shows it live.

| Agent | Dimensions | Own tools | Computed features | Facts for the verdict gates |
| --- | --- | --- | --- | --- |
| `demand` | demand_pain | searches for the pain, niche trend | sources, platforms, complaints, trend | |
| `market` | competition, differentiation | searches, card details, gap list | direct competitors, niche size, overlap, gap complaints | `duplicate` |
| `feasibility` | feasibility, learning | searches for comparable projects | estimated and available hours, skills, compute | `estimated_hours`, `available_hours` |
| `risk` | risk | searches, keyword rules | personal data, regulated domain, platform, terms | `blockers` |

| Endpoint | Purpose |
| --- | --- |
| `POST /assess/{agent}` | Scores, evidence, gate facts, claims and a record of every call |
| `POST /intake` | Questions whose answer can change the result |
| `GET /versions` | Rubric labels and a digest of the files, for cache keys |
| `GET /ready` | 503 when the rubrics do not load or the knowledge base is down |
| `GET /metrics` | Assessments, scores, abstentions, fallbacks, invalid outputs, tool errors, blocked injections |

## How a score is made

Search results are cached in Redis through M2 for 15 minutes, keyed by user, profile version,
rubric version and query. A hit is marked in the trace; if the cache fails, the knowledge base is
asked.

1. **Evidence.** Search results count only when their name and quote share at least 2 content words
   with the idea (3 for ideas with 14 or more), one item per card, 10 at most. Sentences that read
   like instructions to a model are removed first. No evidence means abstention and no model call.
2. **Features** are computed in code and sent to the scorer with the rubric.
3. **Blend.** `0.7 * model score + 0.3 * feature score` (`MODEL_WEIGHT`). When the model abstains,
   the agent abstains.
4. **Fallback.** An invalid answer is retried once. After that, or on a 502 or timeout, the score
   comes from the features alone (`features-fallback@v1`) with confidence at most 0.4.

A duplicate is a product card (not a `devto` article) that shares at least 3 words and 60 percent of
the idea's words with the same audience. A direct competitor needs 2 words and 40 percent.

The effort estimate is 40 hours plus a fixed cost per component the text asks for (`src/effort.py`),
times 0.85 when at least half of the needed skills are known, times 1.25 when none are. Risk blockers
come from the rules in `src/risk_rules.py`, applied to the student's text only.

## Settings

| Variable | Default |
| --- | --- |
| `KB_URL`, `ANALYST_URL`, `SCORER_URL`, `PROFILE_URL`, `ORCHESTRATOR_URL` | `http://<name>:8000` |
| `RUBRICS_DIR` | `/app/rubrics` (mounted read only, not in the image) |
| `MODEL_WEIGHT` | `0.7` |
| `SCORER_TIMEOUT_SECONDS` | `150` |

## Limits

- Relevance, competitor and duplicate checks compare words, not meaning. Synonyms are missed, and
  two generic shared words can let an unrelated card through.
- Effort hours and risk patterns are our own starting values and are not calibrated.
- `competitor_points` is always null: the knowledge base does not serve popularity.
- The rules only read English.

## Tests

```bash
cd services/validators && python -m pytest tests
```

The tests replay knowledge base, analyst and scorer answers; no model is needed.
