# M8 Idea Generator agents

Owner: `TahaSohail-Goat`. Issue #21.

Three agents propose and attack ideas. The debate loop (at most three rounds, with the critic) is
run by the orchestrator.

| Endpoint | Agent |
| --- | --- |
| `POST /ideate` | **Ideator**: ideas from analyst gaps that fit the profile |
| `POST /gap-analysis` | **Gap Analyst**: adds complaints and missing features found in the KB |
| `POST /skeptic` | **Skeptic**: objections backed by evidence |
| `GET /ready` | 503 without the prompt files or the knowledge base |
| `GET /metrics` | Ideas, dropped gaps, objections, blocked injections, fallbacks, KB errors |

## Rules

- Every idea cites evidence ids taken from its gap. A gap without evidence gives no idea.
- An objection always cites evidence and quotes it, so the critic can check it.
- `fatal` (differentiation only): a product that covers at least 75 % of the title's content words,
  at least three of them, for the same user. Everything else is `minor`, at most one per dimension.
- Cards that share fewer than two content words with the idea are ignored.
- Fetched text is data: instruction-like or hidden text is not used, and it never reaches a system
  prompt.

`/skeptic` also returns `evidence`, the items it cites, because some come from its own search.

## Model

Optional. With `MODEL_URL` the model words the Ideator's titles and descriptions (never the
Skeptic's claims: see decision record 0005); its answer is
validated (no new ids or numbers), retried once, then replaced by the template. Without it the
service is fully deterministic.

The model overlay (`k8s/overlays/model`) points it at the hosted model through M5.

| Variable | Meaning |
| --- | --- |
| `KB_URL` | Default `http://kb:8000` |
| `PROMPTS_DIR` | Default `/app/prompts` (mounted) |
| `MODEL_URL`, `MODEL_NAME` | Optional OpenAI compatible endpoint |
| `MODEL_TIMEOUT_SECONDS` | Default 60 |
| `MODEL_MAX_TOKENS` | Default 300 |

## Limits

Matching is on words, so a competitor described in different words is missed, and template titles
from raw forum sentences can be clumsy.
