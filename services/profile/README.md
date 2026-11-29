# M2 Profile, Session and Cache

Owner: `TahaSohail-Goat`. Issue #6.

Stores users, profiles, ideas, versions, verdicts, runs, approvals and conversations in Postgres,
and caches results in Redis. The endpoints are in [contracts/API.md](../../contracts/API.md). The
service is internal: the gateway authenticates the user and passes `user_id`, and every read or
write is scoped by it (another user's record is 404).

| Layer | File |
| --- | --- |
| HTTP | `src/routes.py` |
| Rules (accounts, versions, cache keys) | `src/services.py`, `src/passwords.py` |
| SQL | `src/repositories.py`, `src/migrations/` |

- Tables live in their own Postgres schema `app`, with their own migration table, because the
  knowledge base uses the same database.
- Passwords are hashed with scrypt and a salt per user. An unknown email takes as long as a wrong
  password. Validation errors never echo the input.
- A profile's `version` rises only when a field changes.
- Cache keys are built only here and include the user, profile version, rubric version, weights
  version and a hash of the subject. If Redis fails, a lookup is a miss.

| Variable | Meaning |
| --- | --- |
| `DATABASE_URL` or `PG*` | Postgres connection |
| `REDIS_URL` | For example `redis://redis:6379/0`. Unset: an in-memory cache |
| `CACHE_TTL_SECONDS` | Default 3600 |

`/ready` fails when the database does not answer. `/metrics` counts cache hits and misses.

## Tests

Database and Redis tests need real servers and are skipped without them:

```bash
TEST_DATABASE_URL=postgresql://postgres:<password>@127.0.0.1:5433/scd \
TEST_REDIS_URL=redis://127.0.0.1:6379/0 python -m pytest tests
```
