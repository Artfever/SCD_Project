#!/usr/bin/env bash
# Usage: rollback.sh                    undo the last release made by deploy.sh
#        rollback.sh <deployment> ...   return these deployments to their previous revision
set -euo pipefail
cd "$(dirname "$0")/.."

context=${KUBE_CONTEXT:-scd-project}
ns=idea-validator
record=${REVISIONS_FILE:-.release-revisions}
k() { kubectl --context "$context" -n "$ns" "$@"; }
revision() { k get deployment "$1" -o jsonpath='{.metadata.annotations.deployment\.kubernetes\.io/revision}'; }

if [ "$#" -gt 0 ]; then
  for name in "$@"; do
    k rollout undo "deployment/$name"
  done
  exit 0
fi

if [ ! -s "$record" ]; then
  echo "No release record ($record): nothing was deployed before. Name the deployments to undo." >&2
  exit 1
fi
restored=()
while read -r name before; do
  [ -n "$before" ] || continue
  # Deployments the release did not change keep their revision and are left alone
  if [ "$(revision "$name")" != "$before" ]; then
    k rollout undo "deployment/$name" --to-revision="$before"
    restored+=("$name")
  fi
done < "$record"
for name in "${restored[@]}"; do
  k rollout status "deployment/$name" --timeout=300s
done
# The record is used once: undoing changes the revision numbers
rm -f "$record"
echo "restored ${#restored[@]} deployments"
