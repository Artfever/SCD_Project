#!/usr/bin/env bash
# Usage: push_images.sh <tag>. Pushes built images to the local registry.
set -euo pipefail
cd "$(dirname "$0")/.."

tag=${1:?usage: push_images.sh <tag>}
registry=${REGISTRY:-localhost:5000}
for f in services/*/Dockerfile jobs/*/Dockerfile; do
  name=$(basename "$(dirname "$f")")
  docker tag "scd/${name}:${tag}" "${registry}/scd/${name}:${tag}"
  docker push --quiet "${registry}/scd/${name}:${tag}"
done
