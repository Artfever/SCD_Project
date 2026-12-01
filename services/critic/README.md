# M12 Critic and Guardrails

Owner: `TahaSohail-Goat`. Issue #20.

Stops unsupported claims and manipulation. Deterministic by default; no model is needed.

| Endpoint | Purpose |
| --- | --- |
| `POST /input` | Input rail: block injections and clearly harmful requests, redact emails and phones. Idea text needs 10 characters; with `short: true` (niche, title, answer) one is enough |
| `POST /check` | Mark each claim supported or not against its cited evidence |
| `POST /approval` | Approval is required when an action would go over any budget cap |
| `GET /ready` | 503 until the prompt files are readable |
| `GET /metrics` | Claims, unsupported claims, blocked injections and inputs, judge activity |

## How a claim is checked (`src/claims.py`)

1. It cites evidence, every id was given, and none of that evidence is blocked.
2. Every number in it appears in a cited quote, or equals the number of cited items, cards or
   platforms.
3. At least 40 % of its content words, and at least two, appear in the cited quotes. Framing words
   such as "users", "problem" or "evidence" do not count.

It is a word-overlap test: it cannot see negation or paraphrase, so claims should reuse the words of
their evidence.

## Fetched text is data

Evidence with instruction-like or hidden text is returned in `blocked_evidence` and supports
nothing. The optional judge receives evidence only in the user message and can only turn
"supported" into "unsupported".

## Limits of the input rail

Pattern based. A harmful term next to a defensive word ("phishing detector") is allowed, which a
determined user could abuse; it is a first filter, not moderation. Phone formats covered:
international, leading zero and 3-3-4.

| Variable | Meaning |
| --- | --- |
| `PROMPTS_DIR` | Default `/app/prompts` (mounted) |
| `MODEL_URL`, `MODEL_NAME` | Optional OpenAI compatible judge |
| `MODEL_TIMEOUT_SECONDS` | Default 60 |
