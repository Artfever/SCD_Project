#!/usr/bin/env bash
# Usage: load_model.sh [model.gguf]. Copies the model server image and a GGUF file into the cluster;
# the model-import Job installs the file when its checksum matches. Without an argument the base model
# downloaded by Ollama is used. For a file with no recorded checksum, set MODEL_SHA256.
set -euo pipefail
cd "$(dirname "$0")/.."
# Git Bash must not rewrite paths that belong to the cluster node
export MSYS_NO_PATHCONV=1

profile=${MINIKUBE_PROFILE:-scd-project}
image="ghcr.io/ggml-org/llama.cpp@sha256:472fde764c6c0d48d76f6563aeef68fedb7bb3514b2e2b5b71997cae26412ccb"
model=${1:-}
if [ -z "$model" ]; then
  models=${OLLAMA_MODELS:-$HOME/.ollama/models}
  manifest="$models/manifests/registry.ollama.ai/library/qwen2.5/1.5b"
  [ -f "$manifest" ] || { echo "Run: ollama pull qwen2.5:1.5b" >&2; exit 1; }
  digest=$(grep -o '"application/vnd.ollama.image.model","digest":"sha256:[0-9a-f]*' "$manifest" \
    | grep -o '[0-9a-f]\{64\}')
  model="$models/blobs/sha256-$digest"
fi
# The expected checksum: given, recorded in the repository by file name, or the Ollama blob's name
name=$(basename "$model")
expected=${MODEL_SHA256:-$(cat jobs/finetune/results/v2/colab-t4/*.sha256 jobs/finetune/results/*.sha256   | tr -d '' | awk -v name="$name" '$2 == name { print $1 }')}
case "$name" in sha256-*) expected=${expected:-${name#sha256-}} ;; esac
[ -n "$expected" ] || { echo "No recorded checksum for $name: set MODEL_SHA256" >&2; exit 1; }
docker image inspect "$image" >/dev/null 2>&1 || docker pull "$image"
docker tag "$image" scd/llama-server:pinned
echo "== load the model server image"
minikube -p "$profile" image load scd/llama-server:pinned
echo "== copy the model"
# The Job runs as user 10001 and renames the file inside this directory
minikube -p "$profile" ssh -- "sudo mkdir -p /data/models && sudo chown 10001 /data/models"
# A relative source: minikube reads "D:/..." as a node called D
(cd "$(dirname "$model")" && minikube -p "$profile" cp "./$name" "$profile:/data/models/incoming.gguf")
minikube -p "$profile" ssh -- sudo chmod 644 /data/models/incoming.gguf
echo "== verify and install it with the model-import Job"
k() { kubectl --context "$profile" "$@"; }
k apply -f k8s/base/namespace.yaml
k -n idea-validator delete job model-import --ignore-not-found
sed "s/__SHA256__/$expected/" k8s/model-import-job.yaml | k apply -f -
if ! k -n idea-validator wait --for=condition=complete job/model-import --timeout=600s; then
  k -n idea-validator logs job/model-import >&2 || true
  echo "Import failed: the served model was not changed" >&2
  exit 1
fi
k -n idea-validator logs job/model-import
echo "Deploy with: K8S_DIR=k8s/overlays/model bash scripts/deploy.sh <tag>"
