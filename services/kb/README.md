# M6 Knowledge Base

Owner: `Artfever`. Work is tracked in #8, #15.

## API

| Endpoint | Purpose |
| --- | --- |
| `POST /search` | `{"query", "k", "sources", "niche", "published_after", "published_before", "mode"}` returns evidence items with ids |
| `POST /reindex` | Embed chunks that have no vector yet |
| `POST /cards` | Insert or update up to 200 cards with their chunks (used by ingestion) |
| `GET /cards/{id}` | One card |
| `POST /ingestion-runs` | Record the result of a run |
| `GET /export` | Cards with one vector each, for the analyst |
| `PUT /niches`, `GET /niches`, `GET /gaps` | Niches, monthly series and gaps |
| `GET /stats` | Cards per source, freshness, tag coverage, chunks without a vector |
| `GET /ready` | 503 until the database answers and is migrated |

Evidence ids are `<card id>#c<chunk number>`. Interactive docs are at `/docs`.

## Search

`mode` is `rerank` (default), `hybrid`, `vector` or `keyword`. `score` only orders the results of
one response: its scale differs between modes. Quality is measured in
[`eval/retrieval`](../../eval/retrieval/README.md), see decision record 0006.

| Variable | Meaning |
| --- | --- |
| `SEARCH_MODELS` | `off` gives keyword search only and loads no model |
| `MODEL_THREADS` | CPU threads per model (default 2) |

## Develop against it

```bash
docker compose --profile app up -d --build kb       # API on http://127.0.0.1:8001
docker compose exec kb python -m src.seed            # 8 invented example cards
curl -s http://127.0.0.1:8001/search -H 'content-type: application/json'   -d '{"query":"flashcards for students"}'
```

Database tests need `TEST_DATABASE_URL` (see `tests/conftest.py`).
