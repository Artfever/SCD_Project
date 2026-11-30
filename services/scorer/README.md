# M10 Scoring Model

Owner: `Artfever`. Issue #26.

Applies a rubric to an idea using only the evidence given.

| Endpoint | Purpose |
| --- | --- |
| `POST /score` | `{"rubric", "idea", "evidence", "features"}` returns a dimension score |
| `POST /prompt` | The messages a model would receive (used to build training data) |
| `GET /ready` | 503 when a configured model does not answer |
| `GET /metrics` | Scores, abstentions, invalid outputs, errors, fallbacks |

`rubric` is the content of a file in `rubrics/` as JSON. A score cites only ids from `evidence`;
without evidence the service abstains (`abstained: true`, `score: null`). An invalid answer is
retried once, then the fallback model is asked. If no answer was usable but a model gave a score
without citing anything, the service abstains; otherwise it answers 502.

The server is asked to enforce a JSON schema (`STRUCTURED_OUTPUT=off` disables this, for model
comparisons).

| Variable | Meaning |
| --- | --- |
| `MODEL_URL`, `MODEL_NAME` | OpenAI compatible endpoint (llama.cpp, Ollama) |
| `FALLBACK_URL`, `FALLBACK_MODEL`, `FALLBACK_API_KEY` | Hosted model |
| `FALLBACK_MAX_TOKENS` | Reply limit of the hosted model, default 2048 |
| `MODEL_TIMEOUT_SECONDS` | Default 120 |

## Addresses

`/v1` is added to an address unless it already ends in a version. For Gemini use
`https://generativelanguage.googleapis.com/v1beta/openai`.

## On Kubernetes

The base deployment has no model, so the service only abstains. To add the CPU model server:

```bash
bash scripts/load_model.sh                              # base model, or pass your own .gguf
K8S_DIR=k8s/overlays/model bash scripts/deploy.sh local
```

The fallback goes through M5, the only service with internet access (decision record 0005). The
model overlay sets `FALLBACK_URL=http://tools:8000/v1`; the key is given to M5 at deployment, from
the environment and never from a file in the repository:

```bash
HOSTED_MODEL_KEY=<key> K8S_DIR=k8s/overlays/model bash scripts/deploy.sh local
```

Without the key M5 answers 503 and the scorer behaves as it does with no fallback.

## Measured with the fine-tuned model (2026-12-01)

Q5_K_M file (1.13 GB) on the cluster: the model container used 247 MiB in `kubectl top` while
scoring (the model file is held as reclaimable file cache). Over 12 sample ideas it answered 72
requests without a retry and abstained on 11. Accuracy and sizes:
[jobs/finetune/results](../../jobs/finetune/results/README.md).

## Measured with the base model (2026-11-28)

llama.cpp on 4 CPU threads, `qwen2.5:1.5b` GGUF (986 MB): about 920 MiB of memory, 4 to 8 seconds
per score. On one test idea with three evidence items it abstained on five of six dimensions and
failed once, with invalid evidence ids. This is the untrained baseline for issue #27.
