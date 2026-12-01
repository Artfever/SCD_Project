# Handoff to TahaSohail-Goat

`Artfever`'s data and platform work is written and waiting for your review. You do not need a GPU or
a Kubernetes cluster. There are no daily targets: work through the tasks in order until the whole
project is complete (submission closes on 6 December 2026, 11:59 pm).

## 1. Review and merge pull requests #36 to #47

Each builds on the one before it, so go strictly from #36 upwards. For each one:

1. Check that it targets `main`. GitHub switches the next one over after each merge.
2. If an **Update branch** button appears, press it and wait for the checks (a few minutes).
3. Read the changes under **Files changed**, comment, then **Review changes → Approve**.
4. Merge with **Create a merge commit**. Do **not** use "Squash and merge": it would break the pull
   requests above it.

If one shows conflicts or does not target `main`, stop and tell `Artfever`. Open comments must be
resolved before merging.

| Pull request | Content | Look at in particular |
| --- | --- | --- |
| #36 | Repository, CI, Kubernetes base | Module ownership in `docs/plan.md` |
| #37 | Tool layer | What would get past the sanitiser? |
| #38 | Scouts | Sources; leaving out the YC directory |
| #39 | Knowledge base | Response shapes your modules will use |
| #40 | Ingestion and card snapshot | Deduplication rules |
| #41 | Hybrid search and retrieval gate | **The 22 queries and judgements are an AI draft** |
| #42 | Niche analyst | Are niche names and gaps usable for M8? |
| #43 | Rubrics | **An AI draft that your scorers depend on** |
| #44 | Scoring service | Request shape and abstention |
| #45 | Training data tool | Split and review rules |
| #46 | Jenkins | Docker socket access |
| #47 | This page and status updates | Dates below |

You must be able to explain this code in the viva, so ask questions in the reviews.

## 2. Set up your laptop (16 GB, Windows 11, issue #2)

Install Git (with Git Bash), GitHub CLI, Python 3.12, Node 24 and Docker Desktop. Limit Docker's memory by
creating `%USERPROFILE%\.wslconfig`, then run `wsl --shutdown`:

```ini
[wsl2]
memory=8GB
```

In Git Bash:

```bash
git clone https://github.com/Artfever/SCD_Project.git
cd SCD_Project                      # already cloned: git switch main && git pull
gh auth login                       # your own GitHub account
git config user.name "<your name>"
git config user.email "<an email linked to your GitHub account>"
git config core.hooksPath .githooks
python -m venv .venv
source .venv/Scripts/activate
pip install -r requirements-dev.txt
bash scripts/check.sh
```

## 3. Rules for Claude and other AI tools (mandatory)

- Every commit, push, pull request, issue, review and comment goes through **your own GitHub
  account**. Never through Claude, a bot, an AI GitHub App or a cloud agent with its own identity.
- Commits are authored and committed with your own git name and e-mail. Never `--author` or an AI
  identity.
- No `Co-Authored-By` line for Claude or any AI, no "Generated with Claude Code" footer, no session
  links, and no `claude/` branch names.
- Check before every push: `git log -1 --format="%an <%ae> | %cn <%ce>%n%B"` and `gh auth status`.
- Tell the tool to read [CLAUDE.md](../CLAUDE.md) and [AGENTS.md](../AGENTS.md) first. The commit hook
  and CI reject AI co-author lines.
- This is about GitHub identity. The course still requires you to record AI help honestly in
  [ai-usage-log.md](ai-usage-log.md).

## 4. Your tasks, in order

One issue, one branch from `main`, one pull request, reviewed by `Artfever`. Merge your own pull
requests with a merge commit after approval. Build the thinnest version that meets the issue first,
then continue until every issue is done.

| Order | Issues | Done when |
| --- | --- | --- |
| 1 | Reviews, #2, #4, #3 (together) | Everything on `main`; shared schemas agreed |
| 2 | #7, #19, #6 | Verdict engine with tests (gates, sensitivity, what-if); profiles stored |
| 3 | #10, #18 | Validate workflow with four scorers |
| 4 | #11, #12 | One Validate run from the UI to a verdict; `Artfever` deploys it |
| 5 | #20, #21, #22 | Critic, idea generators, Discover workflow |
| 6 | #23, #28, #29, #30 | Full screens, tracing, evaluation, dashboard, behaviour tests |
| 7 | #32 (together), #33, #34 (together) | Tuned verdict, merge conflict screenshot |
| 8 | #35 (together) | Report, screenshots, AI-usage log, contribution table |

Labelling ideas for #32 is manual work, so it can begin alongside earlier tasks.

What `Artfever` hands you: checked rubrics before you start the scorers (#18), a scorer answering with
a real model when it is ready, and cluster deployment on request.

## 5. Using the services on your machine

Create `.env` from `.env.example` and set `POSTGRES_PASSWORD`.

```bash
# Knowledge base with keyword search only: light and quick to load
SEARCH_MODELS=off docker compose --profile app up -d --build kb
docker compose --profile app --profile jobs run --rm --build ingestion \
  python -m src.cli --from-snapshot snapshot/cards.jsonl.gz        # 20,444 cards
curl -s http://127.0.0.1:8001/search -H 'content-type: application/json' \
  -d '{"query":"flashcards from lecture notes","k":3}'
docker compose --profile app --profile jobs stop                   # when you finish
```

Do not run Kubernetes on your laptop. Without `SEARCH_MODELS=off` you also get vector search, but
embedding all cards on CPU takes a long time.

| Service | Address with Compose | Notes |
| --- | --- | --- |
| Knowledge base | `http://127.0.0.1:8001` | API docs at `/docs` |
| Scorer | `http://127.0.0.1:8002` | Abstains without evidence; with evidence it needs a model, otherwise 502 |
| Analyst | `http://127.0.0.1:8003` | `POST /analyze` needs vectors, so models must be on |

You have no GPU, so do not wait for real models: in tests, replay the files in `contracts/examples/`
through a fake transport, as `services/scorer/tests/test_score.py` does.

## 6. Interfaces you will call

| Call | Request | Answer |
| --- | --- | --- |
| `POST kb:8000/search` | `query`, `k`, `sources`, `niche`, `published_after`, `mode` | `results[]`: `evidence_id`, `card_id`, `quote`, `source`, `url` |
| `GET kb:8000/cards/{id}` | | The idea card |
| `POST scorer:8000/score` | `rubric` (a `rubrics/` file as JSON), `idea`, `evidence[]`, `features` | `score` or `abstained`, `confidence`, `evidence_ids`, `reason`, versions |
| `GET analyst:8000/niches` | | Niches with status, trend and monthly series |
| `GET analyst:8000/gaps` | | Gaps with `evidence_ids` |

Details are in the `README.md` of each service. Values for the verdict engine are in
`config/verdict.yaml`.

## 7. What is not finished on the other side

- No training data, fine-tuned model or comparison yet (#24, #25, #27).
- The scorer in the cluster uses the untrained base model, which usually abstains or scores badly.
- The hosted fallback model is undecided (#3, decision record 0005).
- No failing Jenkins run yet (#5). Requests and limits are not measured under load (#31).
