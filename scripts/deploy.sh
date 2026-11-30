#!/usr/bin/env bash
# Usage: deploy.sh <tag>. K8S_DIR=k8s/overlays/model adds the model server.
set -euo pipefail
cd "$(dirname "$0")/.."

tag=${1:?usage: deploy.sh <tag>}
context=${KUBE_CONTEXT:-scd-project}
ns=idea-validator
k() { kubectl --context "$context" "$@"; }
# A record left by an earlier release must not be used if this one fails early
rm -f "${REVISIONS_FILE:-.release-revisions}"

k create namespace "$ns" --dry-run=client -o yaml | k apply -f -
# The database password is generated once, kept in the cluster and never written to the repository
if ! k -n "$ns" get secret postgres-auth >/dev/null 2>&1; then
  k -n "$ns" create secret generic postgres-auth --from-literal=password="$(openssl rand -hex 24)"
fi
# The key that signs login tokens, generated the same way
if ! k -n "$ns" get secret gateway-auth >/dev/null 2>&1; then
  k -n "$ns" create secret generic gateway-auth --from-literal=secret="$(openssl rand -hex 32)"
fi
# The hosted model's key comes from the caller's environment and only M5 receives it
if [ -n "${HOSTED_MODEL_KEY:-}" ]; then
  k -n "$ns" create secret generic hosted-model --from-literal=api-key="$HOSTED_MODEL_KEY"     --dry-run=client -o yaml | k apply -f -
fi
# What runs now, so that a failed release can be undone exactly (scripts/rollback.sh)
k -n "$ns" get deployments \
  -o jsonpath='{range .items[*]}{.metadata.name} {.metadata.annotations.deployment\.kubernetes\.io/revision}{"\n"}{end}' \
  > "${REVISIONS_FILE:-.release-revisions}"
kubectl kustomize "${K8S_DIR:-k8s/base}" \
  | sed -E "s#(image: scd/[a-z0-9-]+):dev#\1:${tag}#" \
  | k apply -f -
# A reused tag leaves the pod spec unchanged, so pods would keep running the old image
if [ "$tag" = local ]; then
  k -n "$ns" rollout restart deployment
fi
k -n "$ns" rollout status statefulset/postgres --timeout=300s
for deployment in $(k -n "$ns" get deployments -o name); do
  k -n "$ns" rollout status "$deployment" --timeout=300s
done
