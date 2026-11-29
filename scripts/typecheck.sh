#!/usr/bin/env bash
# Type check every Python service.
set -euo pipefail
cd "$(dirname "$0")/.."

PYTHON=${PYTHON:-python}
for dir in services/*/ jobs/*/; do
  [ -d "${dir}src" ] || continue
  echo "== mypy ${dir}"
  extra=$([ -f "${dir}tests_support.py" ] && echo tests_support.py || true)
  (cd "$dir" && "$PYTHON" -m mypy --config-file ../../pyproject.toml src tests $extra)
done
