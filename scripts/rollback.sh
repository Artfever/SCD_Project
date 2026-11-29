#!/usr/bin/env bash
# Return every deployment to its previous revision.
set -euo pipefail
cd "$(dirname "$0")/.."

context=${KUBE_CONTEXT:-scd-project}
ns=idea-validator
for deployment in $(kubectl --context "$context" -n "$ns" get deployments -o name); do
  # A first deployment has no previous revision
  kubectl --context "$context" -n "$ns" rollout undo "$deployment" || echo "no earlier revision: $deployment"
done
