#!/usr/bin/env bash
# Usage: check_eval.sh [tag]. Runs the evaluation Job, prints its log and fails when it fails.
# Without a tag (or TAG) the Job uses the same image tag as the running gateway.
set -euo pipefail
cd "$(dirname "$0")/.."

context=${KUBE_CONTEXT:-scd-project}
ns=idea-validator
timeout=${EVAL_TIMEOUT_SECONDS:-3600}
k() { kubectl --context "$context" -n "$ns" "$@"; }
apply_configmap() { # <name> <--from-file=...>
  name=$1
  shift
  k create configmap "$name" "$@" --dry-run=client -o yaml | k apply -f -
}

tag=${1:-${TAG:-}}
if [ -z "$tag" ]; then
  image=$(k get deployment gateway -o jsonpath='{.spec.template.spec.containers[0].image}')
  tag=${image##*:}
fi

# A Job cannot be changed once created
k delete job evaluation --ignore-not-found --wait=true

files=()
for file in eval/labelled/*.jsonl eval/labelled/baseline.json; do
  [ -f "$file" ] && files+=("--from-file=$file")
done
apply_configmap labelled-config "${files[@]}"
apply_configmap eval-config --from-file=config/budgets.yaml
sed "s#image: scd/evaluation:dev#image: scd/evaluation:${tag}#" k8s/eval-job.yaml | k apply -f -

result=""
deadline=$((SECONDS + timeout))
while [ -z "$result" ] && [ "$SECONDS" -lt "$deadline" ]; do
  sleep 10
  if [ "$(k get job evaluation -o jsonpath='{.status.succeeded}')" = 1 ]; then result=passed; fi
  if [ -n "$(k get job evaluation -o jsonpath='{.status.failed}')" ]; then result=failed; fi
done

k logs job/evaluation || echo "no log: the pod did not start" >&2
if [ "$result" != passed ]; then
  k describe job evaluation >&2
fi
# Removed so that the next apply of the Job file starts cleanly; the results stay on the volume
k delete job evaluation --ignore-not-found --wait=false
echo "evaluation: ${result:-timed out}"
[ "$result" = passed ]
