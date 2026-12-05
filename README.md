# Idea Generator with Go / No-Go

A multi-agent system that helps a student choose a project. It collects products and ideas from
public sources, maps niches and trends, proposes ideas that fit a student's profile, and judges an
idea the student brings. The answer is `GO`, `PIVOT`, `NO-GO` or `INSUFFICIENT_EVIDENCE`, with the
evidence behind it, how stable it is and what would change it.

CS4032 Software Construction and Development, semester project.

| Member | Roll number | GitHub | Modules |
| --- | --- | --- | --- |
| Muhammad Shaheer | 24I-3063 | [`Artfever`](https://github.com/Artfever) | M4, M5, M6, M6i, M7, M10, M10t, M14 |
| Taha Sohail | 24I-3165 | [`TahaSohail-Goat`](https://github.com/TahaSohail-Goat) | M1, M2, M3, M8, M9, M11, M12, M13 |

![A validation running: intake is done and four scorers work in parallel](docs/screenshots/34-ui-live-pipeline.png)

**Contents:** [Where to find everything](#where-to-find-everything) ·
[How it works](#how-it-works) · [Quick start](#quick-start-docker-compose) ·
[Troubleshooting](#troubleshooting) · [Tests](#tests-and-checks) ·
[Kubernetes](#run-on-kubernetes) · [CI/CD](#cicd) · [Results and limits](#results-and-limits)

## Where to find everything

| Item | Location |
| --- | --- |
| Report | [docs/report.md](docs/report.md) |
| Screenshots with captions | [docs/screenshots/](docs/screenshots/README.md) |
| Design decision records | [docs/decisions/](docs/decisions/) |
| AI-usage log | [docs/ai-usage-log.md](docs/ai-usage-log.md) |
| Contribution table | [docs/contribution-table.md](docs/contribution-table.md) |
| Scoring rubrics | [rubrics/](rubrics/) |
| Verdict rules, weights, thresholds | [config/verdict.yaml](config/verdict.yaml), engine in [services/verdict/](services/verdict/) |
| Fine-tuning data, scripts, results | [jobs/finetune/](jobs/finetune/README.md) |
| Trained model | [release `model-scorer-v2`](https://github.com/Artfever/SCD_Project/releases/tag/model-scorer-v2) |
| Evaluation sets | [eval/retrieval/](eval/retrieval/README.md), [eval/labelled/](eval/labelled/README.md) |
| End-to-end behaviour tests | [eval/behaviour/](eval/behaviour/README.md) |
| Interfaces between modules | [contracts/](contracts/README.md), [API](contracts/API.md) |
| Dockerfiles | `services/*/Dockerfile`, `jobs/*/Dockerfile` |
| Pipelines | [GitHub Actions](.github/workflows/), [Jenkinsfile](Jenkinsfile), [Jenkins setup](platform/jenkins/README.md) |
| Kubernetes manifests | [k8s/](k8s/) |

## How it works

A student registers, saves a profile (skills, hours, team size, goal), then uses one of two modes:

- **Validate:** describe an idea, answer a clarifying question if it matters, and get a verdict card.
- **Discover:** the system proposes ideas from gaps in the collected niches, debates them and ranks
  the survivors.

Four scoring agents search the knowledge base and either cite evidence or abstain. A Skeptic
objects, a critic keeps only the objections the evidence backs, and plain code decides:

1. **Gates**, in order: enough independent evidence, fits the available hours, no legal or safety
   blocker, not a copy of an existing product. The first failed gate decides.
2. **Score** from 0 to 100: a weighted sum of six dimensions, with weights set by the student's goal.
3. **Verdict:** `GO` from 60, `PIVOT` from 50, otherwise `NO-GO`. A floor on the first five
   dimensions and a minimum confidence apply.
4. **Stability:** 14 variations of weights and scores; if any changes the verdict, it is marked
   borderline.

Two rules shape the design: **no language model decides a verdict** (M11 is plain code), and
**only the tool layer reaches the internet** (enforced by NetworkPolicy on Kubernetes).

## Architecture

```mermaid
flowchart TB
    user([Student]) --> ui[M1 Web UI] --> gw[M1 Gateway]
    gw --> orch[M3 Orchestrator]
    orch <--> profile[M2 Profile and cache]
    orch --> ideation[M8 Idea generators]
    orch --> analyst[M7 Niche analyst]
    orch --> validators[M9 Validators]
    validators --> scorer[M10 Scoring model]
    scorer --> verdict[M11 Verdict engine]
    verdict --> critic[M12 Critic and guardrails]
    ideation & analyst & validators <--> kb[(M6 Knowledge base)]
    ingestion[M6i Ingestion] --> kb
    scouts[M4 Scouts] --> ingestion
    scouts <--> tools[M5 Tool layer]
    tools <--> net([Public sources])
    orch -. traces .-> ops[M13 AgenticOps]
```

| Module | What it does | Folder |
| --- | --- | --- |
| M1 Web UI and gateway | React interface; the only public API: login, rate limits, input rail, live events | `services/ui`, `services/gateway` |
| M2 Profile and cache | Profiles, ideas and versions in Postgres; verdict and search cache in Redis | `services/profile` |
| M3 Orchestrator | Validate and Discover as state machines: retries, budgets, approvals, replay | `services/orchestrator` |
| M4 Scouts | Collect from Hacker News, GitHub and DEV.to | `services/scouts` |
| M5 Tool layer | The single exit to the internet, with per-run caps | `services/tools` |
| M6 Knowledge base | Idea cards, hybrid search with reranking, evidence ids | `services/kb` |
| M6i Ingestion | Turns collected items into cards | `jobs/ingestion` |
| M7 Analyst | Niches, trends and gaps | `services/analyst` |
| M8 Idea generators | Ideator, Gap Analyst, Skeptic | `services/ideation` |
| M9 Validators | Four scorers that compute features and cite evidence | `services/validators` |
| M10 Scoring model | Rubric scoring with schema validation and fallback | `services/scorer` |
| M10t Fine-tuning | LoRA tuning of Qwen2.5-1.5B, offline | `jobs/finetune` |
| M11 Verdict engine | Fixed rules, no model | `services/verdict` |
| M12 Critic and guardrails | Claim check, injection defence, approval rule | `services/critic` |
| M13 AgenticOps | Traces, budgets, registry, evaluation, drift, dashboard | `services/agentops` |
| M14 Platform | CI, Jenkins, images, Kubernetes | `.github`, `k8s`, `scripts` |

## Quick start (Docker Compose)

You need Git (with Git Bash on Windows) and Docker Desktop (or Docker Engine with Compose).
These steps were checked from a fresh clone on Windows on 2026-12-05, with Docker given 8 CPUs and
7.8 GB of memory.

**1. Get the code and set a database password**

```bash
git clone https://github.com/Artfever/SCD_Project.git
cd SCD_Project
cp .env.example .env        # then edit .env and set POSTGRES_PASSWORD to any value
```

**2. Build and start the services**

```bash
docker compose --profile app up -d --build
```

**3. Load the card data (26,303 cards) and build the niches**

```bash
docker compose --profile app --profile jobs run --rm --build ingestion python -m src.cli --from-snapshot snapshot/cards.jsonl.gz
docker compose --profile app run --rm --build analyst python -m src.cli
```

Do not skip either command. Without cards every idea ends as `INSUFFICIENT_EVIDENCE`; without
niches **Discover** fails with "No niche with a known gap was found". The first command embeds every
card on the CPU and is slow: expect around 40 minutes on an 8-CPU laptop, and keep the machine
awake. For keyword search only, add `SEARCH_MODELS=off` to `.env` before step 2.

**4. Open <http://127.0.0.1:8080>**

Register, save your profile, then Validate an idea or Discover. The gateway is on
<http://127.0.0.1:8000> and Postgres on host port 5433.

**Stop:** `docker compose --profile app --profile jobs down` keeps the data. Adding `-v` deletes it.

### Scoring with a model (optional)

Without a model the scorers fall back to computed features: each score is marked
`features-fallback` and has a low confidence. To use a model, run [Ollama](https://ollama.com) on
the host and `ollama pull qwen2.5:1.5b`, which is what Compose points at by default. On Linux, or
for another server, set `MODEL_URL` and `MODEL_NAME` in `.env`. A hosted fallback can be set with
the `FALLBACK_*` variables. This uses the base model; the fine-tuned model is deployed on
[Kubernetes](#run-on-kubernetes).

Set `AUTH_SECRET` (32 characters or more) in `.env` to stay logged in across restarts.

## Troubleshooting

| Problem | Fix |
| --- | --- |
| Port 8080 is already in use | Create `docker-compose.override.yml` as below, then open the new port |
| Port 5433 is already in use | Change `POSTGRES_PORT` in `.env` |
| `required variable POSTGRES_PASSWORD is missing` | Copy `.env.example` to `.env` and set the password |
| Every idea is `INSUFFICIENT_EVIDENCE` | Load the card data (step 3) |
| Discover says no niche was found | Run the analyst command (step 3) |
| Discover says "Stopped at the budget" | A run is capped by [config/budgets.yaml](config/budgets.yaml); it reports how many ideas were validated |

To serve the interface on another port, the gateway must also allow the new address:

```yaml
services:
  ui:
    ports: !override ["127.0.0.1:8088:8080"]
  gateway:
    environment:
      CORS_ORIGINS: http://127.0.0.1:8088
```

## Tests and checks

You need Python 3.12, and Node 24.15 or newer for the interface.

```bash
git config core.hooksPath .githooks
python -m venv .venv                      # Python 3.12
source .venv/Scripts/activate             # Linux or macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
bash scripts/check.sh                     # lint, types, tests, repository rules
cd services/ui && npm ci && npm test      # interface tests
```

`check.sh` includes the [end-to-end behaviour tests](eval/behaviour/README.md), which start the real
services as processes and need neither Docker nor a model. Tests that need Postgres or Redis are
skipped unless `TEST_DATABASE_URL` or `TEST_REDIS_URL` is set (CI sets them). Manifest validation is
skipped if `kubeconform` is not installed.

## Run on Kubernetes

Needs `kubectl`, `minikube` and about 8 GB of free memory. Read the
[memory budget](docs/resource-budget.md) first.

Start the cluster (PowerShell; this also stops the Compose services):

```powershell
.\scripts\lab.ps1 cluster
```

Or start it directly:

```bash
minikube start -p scd-project --driver=docker --cni=calico --cpus=4 --memory=7168 --disk-size=20g --addons=metrics-server,ingress
```

Then, from Git Bash or a Linux shell:

```bash
bash scripts/build_images.sh local
bash scripts/load_images.sh local
bash scripts/deploy.sh local         # creates the secrets on the first run
bash scripts/smoke_test.sh           # every service answers /ready
bash scripts/netpol_test.sh          # only the tool layer reaches the internet
```

Run `minikube tunnel -p scd-project` and open <http://127.0.0.1/>. Stop with
`.\scripts\lab.ps1 stop` or `minikube stop -p scd-project`.

On the cluster, cards are collected by the scout and ingestion CronJobs and niches by the analyst
CronJob. Loading the committed snapshot there is not scripted, so a new cluster starts with an empty
knowledge base.

**With the fine-tuned model:** download `scorer-v2-q5_k_m.gguf` (about 1.1 GB) from the
[release](https://github.com/Artfever/SCD_Project/releases/tag/model-scorer-v2), then:

```bash
bash scripts/load_model.sh path/to/scorer-v2-q5_k_m.gguf     # checks the checksum
K8S_DIR=k8s/overlays/model bash scripts/deploy.sh local
```

Useful commands:

```bash
kubectl get pods -n idea-validator
kubectl top pods -n idea-validator
kubectl rollout undo deploy/gateway -n idea-validator
bash scripts/rollback.sh             # undo the last release made by deploy.sh
```

## CI/CD

GitHub Actions runs on every pull request, and all checks are required on `main`:

| Check | What it does |
| --- | --- |
| `lint-and-type` | ruff and strict mypy |
| `unit-tests` | pytest for each service, contract tests and end-to-end behaviour tests |
| `ui-component-tests` | Prettier, TypeScript and Vitest |
| `retrieval-gate` | Fails if hybrid or reranked search drops below the stored baseline |
| `docker-build-scan` | Builds every image and fails on a fixable critical vulnerability |
| `manifest-validation` | kubeconform on the manifests and a Compose file check |
| `repo-hygiene` | Conventional commits, attribution rules, no course PDFs or env files, secret scan |

Jenkins delivers `main` to the local cluster: build, push, deploy, smoke and NetworkPolicy tests,
rollback on failure, nightly evaluation ([setup](platform/jenkins/README.md)).

## Results and limits

Details, tables and caveats are in the [report](docs/report.md).

| Measure | Result |
| --- | --- |
| Agreement with the members' verdicts on 24 labelled ideas | 6 of 24 (25%); never a `GO` for an idea judged `NO-GO` |
| Search with reranking, 22 queries | recall@5 0.699, MRR@10 0.885 |
| Fine-tuned scorer, 86 test rows | Usable scores 38% to 97%; mean error 1.70 to 0.80 (hosted model 0.74) |

Known limits:

- Agreement with human verdicts is low, mostly because too little relevant evidence is found.
- The fine-tuned scorer is not clearly better than guessing the median score.
- The retrieval queries were drafted by AI and reworded by the members, so the course requirement
  for hand-written queries is **not met**.
- Relevance, duplicate and claim checks compare words, so they miss paraphrase and negation.
- Run state is in memory: a restart loses unfinished runs.
- Changes of 5 December (per-run caps, live calls, model readiness probe, Redis rollout) are covered
  by automated tests or manifest checks but were not tried on the cluster.

## Repository layout

```text
services/    one folder and Dockerfile per module
jobs/        ingestion, fine-tuning, evaluation
contracts/   shared JSON schemas and the interfaces between modules
prompts/     versioned prompts of the agents
config/      verdict weights, thresholds and budgets
rubrics/     versioned scoring rubrics
eval/        retrieval and labelled sets, end-to-end behaviour tests
k8s/         Kubernetes manifests and the model overlay
platform/    Jenkins server setup
scripts/     checks, build, deploy and test scripts
docs/        report, decisions, screenshots, plan, logs
```

## Working together

`main` is protected: changes arrive by pull request, need all checks and one approval from the other
member. See [CONTRIBUTING.md](CONTRIBUTING.md) and the [work plan](docs/plan.md).
