# M5 Tool Layer

Owner: `Artfever`. Work is tracked in #9.

## API

`POST /fetch` with `{"url": "https://..."}` returns `url`, `final_url`, `status`, `content_type`,
`body` (sanitised text, or sanitised JSON as a string), `fetched_at`, `cached` and `removed` (number
of instruction-like segments taken out). Errors: 403 rule broken, 413 too large, 502 upstream
failure. `GET /metrics` gives counters.

## Hosted model

`POST /v1/chat/completions` forwards a chat request to one configured model, so that the
scorer can fall back to it without internet access of its own (decision record 0005). Only
`messages`, `temperature`, `max_tokens` and `response_format` are forwarded; the model name is
replaced by the configured one. Errors: 503 not configured, 413 prompt too long, 429 rate
limit, 502 any other failure.

## Budget per run

A request with the header `X-Run-Id` counts against that run: 429 once it has asked for
`RUN_MAX_PAGES` pages or used `RUN_MAX_MODEL_TOKENS` tokens of the hosted model. These are hard
caps above the orchestrator's budget, which asks the user first. The scouts (deep search), the
scorer and the Ideator send the header; scheduled collection has no run. The counters are in memory,
for the newest 1000 runs.

## Rules

- https on port 443 to hosts on the allow-list only; redirects are checked the same way.
- robots.txt is honoured (RFC 9309 matching). If it cannot be read, the site is not fetched.
- Minimum interval per host, retries with back-off, `Retry-After` respected.
- Responses cached in memory for an hour; at most 5 MB.
- The sanitiser is pattern based. It lowers risk but does not remove it: consumers must still treat
  fetched text as data.

## Settings

| Variable | Meaning |
| --- | --- |
| `ALLOWED_DOMAINS` | `host=seconds` pairs, comma separated (`config/tools.env`) |
| `CACHE_TTL_SECONDS` | Cache lifetime |
| `RUN_MAX_PAGES`, `RUN_MAX_MODEL_TOKENS` | Caps per run, default 10 and 100000 |
| `GITHUB_TOKEN` | Optional, sent to `api.github.com` only |
| `HOSTED_MODEL_URL`, `HOSTED_MODEL_NAME` | API root (https) and name of the hosted model |
| `HOSTED_MODEL_KEY` | Its API key (Kubernetes secret `hosted-model`) |
| `HOSTED_MODEL_INTERVAL_SECONDS` | Minimum seconds between two model calls, default 4 |
