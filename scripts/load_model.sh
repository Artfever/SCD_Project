#!/usr/bin/env bash
# Usage: load_model.sh [model.gguf]. Copies the model server image and a GGUF file into the cluster.
# Without an argument the base model downloaded by Ollama is used.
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
docker image inspect "$image" >/dev/null 2>&1 || docker pull "$image"
docker tag "$image" scd/llama-server:pinned
echo "== load the model server image"
minikube -p "$profile" image load scd/llama-server:pinned
echo "== copy the model"
minikube -p "$profile" ssh -- sudo mkdir -p /data/models
# A relative source: minikube reads "D:/..." as a node called D
(cd "$(dirname "$model")" && minikube -p "$profile" cp "./$(basename "$model")" "$profile:/data/models/model.gguf")
minikube -p "$profile" ssh -- sudo chmod 644 /data/models/model.gguf
echo "Deploy with: K8S_DIR=k8s/overlays/model bash scripts/deploy.sh <tag>"
