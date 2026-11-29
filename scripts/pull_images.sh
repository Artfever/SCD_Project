#!/usr/bin/env bash
# Usage: pull_images.sh <tag>. The cluster node pulls from the registry.
set -euo pipefail
cd "$(dirname "$0")/.."

tag=${1:?usage: pull_images.sh <tag>}
node=${MINIKUBE_PROFILE:-scd-project}
# Name of the registry on the cluster network
registry=${NODE_REGISTRY:-scd-registry:5000}
for f in services/*/Dockerfile jobs/*/Dockerfile; do
  name=$(basename "$(dirname "$f")")
  echo "== pull ${name}:${tag}"
  docker exec "$node" ctr -n k8s.io images pull --plain-http "${registry}/scd/${name}:${tag}" >/dev/null
  docker exec "$node" ctr -n k8s.io images tag --force \
    "${registry}/scd/${name}:${tag}" "docker.io/scd/${name}:${tag}" >/dev/null
done
