# Memory budget for a 24 GB laptop

Main machine: 23.7 GB usable RAM, 16 logical processors, RTX 3070 Laptop GPU (8 GB).

## Split between Windows and Linux

| Consumer | Memory | Setting |
| --- | --- | --- |
| Windows, editor, browser | about 10 GB measured with VS Code, Chrome and chat apps open | |
| WSL 2 (Docker and the cluster) | at most 12 GB | `memory=12GB` in `%USERPROFILE%\.wslconfig` |
| Spare | about 1.7 GB | |

Do not raise the WSL cap: Windows would start paging.

## Inside the 12 GB

| Part | Cap | Enforced by |
| --- | --- | --- |
| minikube node `scd-project` | 7 GB | container limit set by `scripts/lab.ps1` |
| Jenkins (issue #5) | 1.5 GB | container limit and JVM heap of 768 MB |
| Docker engine and image builds | about 3.5 GB | what is left |

## Run one mode at a time

| Mode | Command | Running | Upper bound in WSL |
| --- | --- | --- | --- |
| Develop | `.\scripts\lab.ps1 dev` | Postgres and Redis | about 0.7 GB |
| Develop, all services | `docker compose --profile app up --build` | Everything in Compose | about 7 GB |
| Cluster | `.\scripts\lab.ps1 cluster` | Full deployment | 7 GB |
| Delivery | cluster plus Jenkins | | 8.5 GB |
| Off | `.\scripts\lab.ps1 stop` | Nothing | quit Docker Desktop to release memory |

Never run the Compose application and the cluster together.

Models:

- During development Ollama runs on Windows and uses the GPU, so it costs little system RAM.
  Unload large models before running the cluster and Jenkins.
- In the cluster the scoring model runs quantised on CPU (decision record 0002).
- Train on Colab or Kaggle as the guide says, not while the cluster is running.

## Kubernetes budget

Starting estimates. Replace them with `kubectl top` measurements under load (issue #31).

| Workload | Request | Limit |
| --- | --- | --- |
| scorer | 96 Mi | 192 Mi |
| model server beside the scorer (overlay `k8s/overlays/model`) | 1024 Mi | 1792 Mi |
| kb | 576 Mi | 1280 Mi |
| analyst | 256 Mi | 768 Mi |
| postgres (with pgvector) | 256 Mi | 512 Mi |
| agentops | 192 Mi | 384 Mi |
| validators | 160 Mi | 320 Mi |
| orchestrator, ideation, critic (each) | 128 Mi | 256 Mi |
| profile | 128 Mi | 256 Mi |
| gateway, scouts (each) | 96 Mi | 192 Mi |
| tools | 96 Mi | 256 Mi |
| verdict (2 replicas, each) | 64 Mi | 128 Mi |
| redis | 64 Mi | 128 Mi |
| ui | 24 Mi | 64 Mi |
| **Total without the model server** | **2712 Mi** | **5504 Mi** |
| **Total with the model server** | **3736 Mi** | **7296 Mi** |

Scheduled jobs add while they run: scouts 96 Mi, ingestion 192 Mi, analyst 256 Mi of requests.

The namespace quota (`k8s/base/quota.yaml`) allows 7 Gi of requests and 11 Gi of limits, which
leaves room for rolling updates, jobs and autoscaling. Limits can add up to more than the node
holds, so watch real usage.

## Measured with the skeleton (2026-11-28)

| Item | Memory |
| --- | --- |
| Each Python service | about 35 MiB |
| ui, postgres, redis | 6, 33 and 3 MiB |
| Kubernetes system, Calico, ingress, metrics | about 1.7 GiB |
| Whole node | 2.25 GiB of 7 GiB |

At the requested amounts with the model server the node would use about 5.5 GiB, so the model
server and knowledge base are the two to watch.

## Measured with the data services and model (2026-11-28)

| Item | Memory |
| --- | --- |
| model server (base 1.5B model) | 1097 MiB |
| kb with models loaded, 546 cards | 312 MiB (317 MiB in a separate load test) |
| All project pods together | 2.2 GiB |
| Node, including system parts and file cache | 5.8 GiB of 7 GiB |
| Jenkins and registry during delivery | 680 MiB and 53 MiB |

The node is closer to its limit than estimated. Stop Jenkins before loading large data sets. Windows
had 3.6 GB free during a Jenkins build with the cluster running.

## Load test of the knowledge base (2026-11-29, 9,251 cards)

| Case | Result | Peak memory |
| --- | --- | --- |
| Before: 8 concurrent searches | all 24 failed, container `OOMKilled` | over the 1280 MiB limit |
| After: 8 concurrent searches | 24 of 24 succeeded | 434 MiB |
| After: 16 concurrent searches | 64 of 64 succeeded, about 2 s each at 1 CPU | 437 MiB |

The first real validation had found no evidence because of this crash. Fix: one model inference at a
time and smaller batches; the CPU limit went from 1 to 2. The model server's prompt cache (8 GiB by
default) is now off: it had reached 1767 MiB of its 1792 MiB limit, and used 866 MiB afterwards.

## Under load (2026-11-30, whole system, 9,251 cards, model server)

First attempt: Postgres was restarted five times because its health check, with a 1 s timeout, went
unanswered, and the validations found no evidence. One keyword search took 8.8 s: the query
recounted the chunk table for every matching row. With the word weights computed once it takes
89 ms, with the same ranking.

Second attempt, three validations at once (`kubectl top`, every 10 s for 370 s):

| Container | Peak memory | Request / limit | Peak CPU |
| --- | --- | --- | --- |
| model server | 1005 MiB | 1024 / 1792 Mi | 3.6 cores |
| kb | 443 MiB (cgroup peak) | 576 / 1280 Mi | 1.1 cores |
| profile | 136 MiB | was 96 / 192 Mi, now 128 / 256 Mi | |
| analyst | 113 MiB | 256 / 768 Mi | |
| postgres | 93 MiB (503 MiB before the query fix) | 256 / 512 Mi | 0.4 cores |
| gateway | 73 MiB | 96 / 192 Mi | |
| every other service | 39 to 50 MiB | | |
| whole node | 5957 MiB of 7168 MiB | | |

No container was killed or restarted. The validations took about 6 minutes each when three ran at
once, against about 2 minutes alone: the single CPU model server answers one request at a time and is
the bottleneck. One Discover run took about 5 minutes. Requests of the small services are higher than
they need and can be lowered if memory gets tight.

## Teammate machine

`TahaSohail-Goat`: HP EliteBook 840 G5, Intel Core i5-8250U (4 cores, 8 threads), 16 GB RAM
(15.8 GB usable), Intel UHD 620 graphics, Windows 11 Pro. WSL is capped at 8 GB in
`%USERPROFILE%\.wslconfig`.

Run Docker Compose with only the services in use, no Kubernetes cluster and no model training.

## The tool layer ran out of memory (2026-12-02)

Collecting 24 months of cards for the knowledge base made `tools` exit with `OOMKilled` three times at its limit of 192 Mi, and the scouts then stopped DEV.to and GitHub after three failed requests. The cache held up to 128 pages of up to 5 MB each. It is now also limited to 16 million characters of page text, and the limit of the container is 256 Mi.
