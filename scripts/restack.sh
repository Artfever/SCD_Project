#!/usr/bin/env bash
# After the bottom pull request of the stack was squash-merged, move the remaining branches onto main.
#
#   bash scripts/restack.sh            # rebase locally and push
#   PUSH=0 bash scripts/restack.sh     # rebase locally only
#
# The merged branch is found from GitHub; set MERGED=<branch> to name it. Needs a clean working tree.
set -euo pipefail
cd "$(dirname "$0")/.."

# Bottom to top: each branch starts where the one before it ends
stack=(
  chore/1-bootstrap-structure
  feat/9-tool-layer
  feat/13-scouts
  feat/8-kb-search
  feat/14-ingestion
  feat/15-hybrid-search
  feat/16-analyst
  docs/17-rubrics
  feat/26-scorer
  feat/24-dataset-tool
  ci/5-jenkins
  docs/handoff
)
push=${PUSH:-1}

[ -z "$(git status --porcelain)" ] || { echo "Commit or stash your changes first." >&2; exit 1; }
git fetch --quiet --prune origin

merged=${MERGED:-}
if [ -z "$merged" ]; then
  for branch in "${stack[@]}"; do
    state=$(gh pr view "$branch" --json state --jq .state 2>/dev/null || echo NONE)
    [ "$state" = MERGED ] && merged=$branch || break
  done
fi
[ -n "$merged" ] || { echo "The bottom pull request is not merged yet. Nothing to do."; exit 0; }

start=-1
for i in "${!stack[@]}"; do
  [ "${stack[$i]}" = "$merged" ] && start=$i
done
[ "$start" -ge 0 ] || { echo "$merged is not part of the stack." >&2; exit 1; }

# Never force-push over commits that exist only on GitHub (for example a reviewer's fix)
for branch in "${stack[@]:$((start + 1))}"; do
  remote=$(git rev-parse --verify --quiet "origin/$branch") || continue
  if [ "$(git rev-parse --verify --quiet "$branch")" != "$remote" ]; then
    echo "$branch differs from origin/$branch. Bring them in line first." >&2
    exit 1
  fi
done

# Where the next branch was based, remembered before anything moves
old_base=$(git rev-parse "$merged")
if git merge-base --is-ancestor "$old_base" origin/main; then
  echo "$merged is already part of main."
fi
onto=origin/main
moved=()
for branch in "${stack[@]:$((start + 1))}"; do
  git rev-parse --verify --quiet "$branch" >/dev/null || continue
  if git merge-base --is-ancestor origin/main "$branch"; then
    echo "$branch already starts from the current main. Stack is up to date."
    exit 0
  fi
  old_tip=$(git rev-parse "$branch")
  echo "== rebase $branch"
  if ! git rebase --quiet --onto "$onto" "$old_base" "$branch"; then
    git rebase --abort
    echo "Conflict in $branch. Nothing after it was changed; resolve this one by hand." >&2
    exit 1
  fi
  old_base=$old_tip
  onto=$branch
  moved+=("$branch")
done

if [ "$push" = 1 ] && [ "${#moved[@]}" -gt 0 ]; then
  for branch in "${moved[@]}"; do
    git push --quiet --force-with-lease origin "$branch"
    echo "pushed $branch"
  done
fi
echo "Done: ${#moved[@]} branches now sit on main."
