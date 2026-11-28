# Handoff to TahaSohail-Goat (2026-11-28)

`Artfever`'s data and platform work is written and waiting for your review. This page says what to do,
in order, and what is ready for your modules. You do not need a GPU or a cluster.

## 1. Set up (about an hour, issue #2)

```bash
git clone https://github.com/Artfever/SCD_Project.git
cd SCD_Project
git switch docs/handoff            # the top of the stack: everything is on this branch
git config user.name "<your name>"
git config user.email "<an email linked to your GitHub account>"
git config core.hooksPath .githooks
python -m venv .venv               # Python 3.12
source .venv/Scripts/activate      # Linux or macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
bash scripts/check.sh
```

## 2. Review and merge, from the bottom up

Each pull request builds on the one before it. `main` only accepts them in this order.

| Order | Pull request | Content | Look at in particular |
| --- | --- | --- | --- |
| 1 | #36 | Repository, CI, Kubernetes base | Module ownership in `docs/plan.md` |
| 2 | #37 | Tool layer | The sanitiser patterns: what would get past them? |
| 3 | #38 | Scouts | Sources; leaving out the YC directory |
| 4 | #39 | Knowledge base | Response shapes your modules will use |
| 5 | #40 | Ingestion and card snapshot | Deduplication rules |
| 6 | #41 | Hybrid search and retrieval gate | **The 22 queries and judgements are an AI draft** |
| 7 | #42 | Niche analyst | Are the niche names and gaps usable for M8? |
| 8 | #43 | Rubrics | **An AI draft that your scorers depend on** |
| 9 | #44 | Scoring service | Request shape and abstention |
| 10 | #45 | Training data tool | Split and review rules |
| 11 | #46 | Jenkins | Docker socket access |
| 12 | the `docs/handoff` pull request | This page, restack script | |

How to do it:

1. Review the lowest open pull request. Comment on what you would change; approve when satisfied.
2. Press **Squash and merge** (or ask the author to).
3. Tell `Artfever`, who runs `bash scripts/restack.sh`. It moves the later branches onto the new
   `main`. Without this the next pull request shows conflicts.
4. Wait for its checks, then go to step 1.

You must be able to explain this code in the viva, so ask questions in the reviews.

## 3. Your tasks, in order

| When | Issue | Task | Ready for you |
| --- | --- | --- | --- |
| First | #4 | Shared JSON schemas | Current shapes: `contracts/examples/`, `services/*/src/models.py` |
| First | #7 | Verdict engine: gates, weights, thresholds | Values in `config/verdict.yaml`; needs nothing from anyone |
| Then | #6 | Profile, ideas, cache | Postgres and Redis in Compose |
| Then | #10 | Validate workflow (stub the scorers first) | `POST /search`, `POST /score` examples |
| Then | #11, #12 | Gateway and React UI | Runtime API address and tests turn on the UI check in CI |
| Next | #19 | Sensitivity, what-if, challenge | Builds on #7 |
| Next | #18 | Four validator scorers | Rubrics, search, scoring service |
| Next | #20 | Critic and guardrails | The tool layer already filters injected instructions |
| Next | #21, #22 | Idea generators, Discover workflow | `GET /niches`, `GET /gaps` |
| Later | #28, #29, #30 | Tracing, evaluation, behaviour tests | Services expose `/metrics` (tools, scorer) |
| Together | #3, #17, #32 | Decisions, rubrics, labelled verdict set | |

Start #4, #7 and #6 now: they do not wait for any merge. Branch from `docs/handoff`, note the
commit you started from (`git rev-parse HEAD`), and open your pull request once the stack is in
`main`, after moving your work: `git fetch && git rebase --onto origin/main <that commit>`.

## 4. Using the services on your machine

Create `.env` from `.env.example` and set `POSTGRES_PASSWORD`.

```bash
# Knowledge base with keyword search only: light and quick to load
SEARCH_MODELS=off docker compose --profile app up -d --build kb
docker compose --profile app --profile jobs run --rm --build ingestion \
  python -m src.cli --from-snapshot snapshot/cards.jsonl.gz        # 9,251 cards
curl -s http://127.0.0.1:8001/search -H 'content-type: application/json' \
  -d '{"query":"flashcards from lecture notes","k":3}'
```

Without `SEARCH_MODELS=off` you also get vector search and reranking, but embedding all 9,251 cards
on CPU takes a long time (about 13 minutes on 8 threads). For full search with a small data set use
`docker compose exec kb python -m src.seed` (8 invented cards) on an empty database.

| Service | Address with Compose | Notes |
| --- | --- | --- |
| Knowledge base | `http://127.0.0.1:8001` | API docs at `/docs` |
| Scorer | `http://127.0.0.1:8002` | Needs a model (Ollama on your machine) or answers 502; abstains without evidence |
| Analyst | `http://127.0.0.1:8003` | `POST /analyze` needs vectors, so models must be on |

For tests, do not call real models: replay the files in `contracts/examples/` through a fake
transport, as `services/scorer/tests/test_score.py` does.

## 5. Interfaces you will call

| Call | Request | Answer |
| --- | --- | --- |
| `POST kb:8000/search` | `query`, `k`, `sources`, `niche`, `published_after`, `mode` | `results[]`: `evidence_id`, `card_id`, `quote`, `source`, `url` |
| `GET kb:8000/cards/{id}` | | The idea card |
| `POST scorer:8000/score` | `rubric` (a `rubrics/` file as JSON), `idea`, `evidence[]`, `features` | `score` or `abstained`, `confidence`, `evidence_ids`, `reason`, versions |
| `GET analyst:8000/niches` | | Niches with status, trend and monthly series |
| `GET analyst:8000/gaps` | | Gaps with `evidence_ids` |

Details: the `README.md` in each service folder.

## 6. What is not finished on the other side

- No training data, fine-tuned model or comparison yet (#24, #25, #27).
- The scorer in the cluster uses the untrained base model, which usually abstains or scores badly.
- The hosted fallback model is undecided (#3, decision record 0005).
- No failing Jenkins run yet (#5). Requests and limits are not measured under load (#31).
