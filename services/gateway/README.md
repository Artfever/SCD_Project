# M1 API Gateway

Owner: `TahaSohail-Goat`. Issue #11.

The only public entrance. The endpoints are listed under "M1 gateway" in
[contracts/API.md](../../contracts/API.md); behind the ingress they live under `/api`.

| Concern | How |
| --- | --- |
| Login | Password checked by M2; token signed with HMAC-SHA256, valid for one day |
| Ownership | `user_id` comes only from the token. Unknown body fields are refused |
| Rate limits | Per address on `/auth/*`, per user for starting work and for all requests; shared through Redis, counted locally if Redis fails |
| Input | Sizes and formats validated, body limit, then the input rail of M12, which fails closed (503) |
| Live progress | The orchestrator's event stream is passed through unbuffered |
| Errors | 400, 404, 409 and 422 of a service are passed on; anything else becomes 502 without details |

| Variable | Default | Meaning |
| --- | --- | --- |
| `AUTH_SECRET` | random | At least 32 characters. Set it, or logins end at every restart and replicas disagree |
| `AUTH_TOKEN_TTL_SECONDS` | 86400 | How long a login lasts |
| `REDIS_URL` | none | Shared rate limit counters |
| `CORS_ORIGINS` | none | Comma separated origins, for a UI served from another address |
| `AUTH_RATE_LIMIT`, `RUN_RATE_LIMIT`, `API_RATE_LIMIT` | 10, 10, 240 | Requests per minute |
| `MAX_BODY_BYTES` | 32768 | Larger requests get 413 |
| `UPSTREAM_TIMEOUT_SECONDS`, `UPSTREAM_LONG_TIMEOUT_SECONDS` | 30, 300 | Long: challenge, what-if, drift |
| `PROFILE_URL`, `ORCHESTRATOR_URL`, `ANALYST_URL`, `CRITIC_URL`, `AGENTOPS_URL` | `http://<name>:8000` | Services behind the gateway |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1` | Read by uvicorn: the proxy addresses or networks whose `X-Forwarded-For` is believed. Behind the ingress, set it to the pod network, otherwise all users share one login limit |

`/ready` fails when the profile service is not ready or the orchestrator does not answer.
`/metrics` counts requests by route and status, rate limited requests, failed logins, rejected
input and upstream errors.
