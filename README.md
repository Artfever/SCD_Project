# Idea Generator with Go / No-Go

An interactive multi-agent system that helps a student choose a project. It collects startup ideas
and products from public sources, maps niches and trends, proposes ideas that fit a student's
profile, and returns a verdict (GO, PIVOT, NO-GO or INSUFFICIENT EVIDENCE) with its evidence.

CS4032 Software Construction and Development, semester project.
Members: [`Artfever`](https://github.com/Artfever) and
[`TahaSohail-Goat`](https://github.com/TahaSohail-Goat).

## Status

| State | Modules |
| --- | --- |
| Working, tested end to end and run on the cluster | M1, M2, M3, M8, M9, M11, M12, M13 |
| Working | M4 scouts, M5 tool layer, M6 knowledge base (26,303 cards), M6i ingestion, M7 analyst, M14 delivery (Actions, Jenkins, rollout and rollback) |
| Working, with limits | M10 scoring model (LoRA-tuned Qwen2.5-1.5B served on the CPU, with a hosted fallback) and M10t fine-tuning data and scripts: on 24 test ideas it is not clearly better than guessing the median score ([report](docs/report.md) section 5) |

Main weakness: the whole system agrees with the
members' verdicts on only 25 % of the labelled ideas, mostly because it finds too little evidence,
so evidence retrieval has to improve. Progress is tracked in the
[issues](https://github.com/Artfever/SCD_Project/issues) and the [work plan](docs/plan.md).

## What a student does

Register, save a profile, then either **Validate** an idea or let the system **Discover** ideas.
Four scoring agents cite evidence from the knowledge base or abstain, a Skeptic objects, a critic
keeps only objections the evidence backs, and plain code decides `GO`, `PIVOT`, `NO-GO` or
`INSUFFICIENT_EVIDENCE`, with its stability and what would change it.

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

Two rules shape the design: **no language model decides a verdict** (M11 is plain code), and
**only the tool layer reaches the internet** (enforced by NetworkPolicy).

| Module | Folder | Owner |
| --- | --- | --- |
| M1 Web UI and API gateway | `services/ui`, `services/gateway` | TahaSohail-Goat |
| M2 Profile, session and cache | `services/profile` | TahaSohail-Goat |
| M3 Orchestrator | `services/orchestrator` | TahaSohail-Goat |
| M4 Scout agents | `services/scouts` | Artfever |
| M5 Tool layer | `services/tools` | Artfever |
| M6 Knowledge base | `services/kb` | Artfever |
| M6i Ingestion | `jobs/ingestion` | Artfever |
| M7 Niche and trend analyst | `services/analyst` | Artfever |
| M8 Idea generators | `services/ideation` | TahaSohail-Goat |
| M9 Validators | `services/validators` | TahaSohail-Goat |
| M10 Scoring model | `services/scorer` | Artfever |
| M10t Fine-tuning | `jobs/finetune` | Artfever |
| M11 Verdict engine | `services/verdict` | TahaSohail-Goat |
| M12 Critic and guardrails | `services/critic` | TahaSohail-Goat |
| M13 AgenticOps | `services/agentops` | TahaSohail-Goat |
| M14 Platform | `.github`, `k8s`, `scripts`, `Jenkinsfile` | Artfever |

## Requirements

Git (with Git Bash on Windows), Python 3.12, Docker Desktop, and Node 24 to work on the UI. For
the cluster also `kubectl` and `minikube`, and about 8 GB of free memory.

## Set up

```bash
git clone https://github.com/Artfever/SCD_Project.git
cd SCD_Project
git config core.hooksPath .githooks
python -m venv .venv                 # Python 3.12
source .venv/Scripts/activate        # Linux or macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
bash scripts/check.sh                # lint, types, tests, repository rules
cd services/ui && npm ci && npm test  # the web interface
```

`scripts/check.sh` includes [the end-to-end behaviour tests](eval/behaviour/README.md), which
start the real services as processes and need neither Docker nor a model.

## Run with Docker Compose (development)

```bash
cp .env.example .env                 # then set POSTGRES_PASSWORD
docker compose --profile app up --build
```

Open <http://127.0.0.1:8080>, register, save your profile and validate an idea. The gateway is on
<http://127.0.0.1:8000>, Postgres on host port 5433 (change `POSTGRES_PORT` in `.env`). Set
`AUTH_SECRET` in `.env` to stay logged in across restarts.

Load the card data first (below), or every idea ends as `INSUFFICIENT_EVIDENCE`. Without a model
server at `MODEL_URL` the scorers fall back to computed features, marked on each score, with a
low confidence.
For Postgres and Redis only: `docker compose up -d postgres redis`.

## Load the card data

```bash
docker compose --profile app up -d --build kb
docker compose --profile app --profile jobs run --rm --build ingestion \
  python -m src.cli --from-snapshot snapshot/cards.jsonl.gz
docker compose --profile app run --rm --build analyst python -m src.cli  # niches and gaps
```

Embedding all cards on CPU takes a while. Prefix the first command with `SEARCH_MODELS=off` for
keyword search only. Run the last command again after loading new cards: without niches
**Discover** fails with "No niche with a known gap was found" (Kubernetes runs it as a CronJob).

## Run on Kubernetes

PowerShell (stops Compose services, then starts a 7 GB minikube node with Calico):

```powershell
.\scripts\lab.ps1 cluster
```

Git Bash:

```bash
bash scripts/build_images.sh local
bash scripts/load_images.sh local
bash scripts/deploy.sh local         # creates the database secret on first run
bash scripts/smoke_test.sh           # every service answers /ready
bash scripts/netpol_test.sh          # only the tool layer reaches the internet
```

To open the UI, run `minikube tunnel -p scd-project` and visit <http://127.0.0.1/>.
Stop with `.\scripts\lab.ps1 stop`. Read the [memory budget](docs/resource-budget.md) first.

Useful commands:

```bash
kubectl get pods -n idea-validator
kubectl top pods -n idea-validator
kubectl rollout undo deploy/gateway -n idea-validator
bash scripts/rollback.sh              # undo the last release made by deploy.sh
```

## CI/CD

GitHub Actions runs on every pull request. These checks are required on `main`:

| Check | What it does today |
| --- | --- |
| `lint-and-type` | ruff and strict mypy |
| `unit-tests` | pytest for each service, the contract tests and the end-to-end behaviour tests |
| `ui-component-tests` | Prettier, TypeScript and Vitest for `services/ui` |
| `retrieval-gate` | Fails if hybrid or reranked search drops below the stored baseline |
| `docker-build-scan` | Builds every image, fails on a fixable critical vulnerability |
| `manifest-validation` | kubeconform on the manifests, Compose file check |
| `repo-hygiene` | Conventional commits, no AI attribution, no course PDFs or env files, secret scan |

Jenkins delivers merged code to the local cluster (`Jenkinsfile`,
[setup](platform/jenkins/README.md)).

## Working together

`main` is protected: changes arrive by pull request, need the checks above and one approval from the
other member. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Layout

```text
services/    one folder and Dockerfile per module
jobs/        ingestion, fine-tuning, evaluation
contracts/   shared JSON schemas and the interfaces between modules
prompts/     versioned prompts of the agents
config/      verdict weights and thresholds (becomes a ConfigMap)
rubrics/     versioned scoring rubrics
eval/        retrieval and labelled evaluation sets, end-to-end behaviour tests
k8s/base/    Kubernetes manifests
platform/    Jenkins server setup
scripts/     checks, build, deploy and test scripts
docs/        plan, memory budget, decisions, AI-usage log, report material
```

## Documents

[Interfaces](contracts/API.md) · [Report draft](docs/report.md) ·
[Work plan](docs/plan.md) · [Memory budget](docs/resource-budget.md) ·
[Decisions](docs/decisions/) · [AI-usage log](docs/ai-usage-log.md) ·
[Contribution table](docs/contribution-table.md) · [Screenshot checklist](docs/screenshots/README.md)
