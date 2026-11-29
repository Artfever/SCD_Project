#!/usr/bin/env bash
# Run the tests of every Python service, one process per service, then the cross-service suites.
set -euo pipefail
cd "$(dirname "$0")/.."

PYTHON=${PYTHON:-python}
for dir in services/*/ jobs/*/ contracts/ eval/behaviour/; do
  compgen -G "${dir}tests/test_*.py" >/dev/null || continue
  echo "== pytest ${dir}"
  (cd "$dir" && "$PYTHON" -m pytest tests)
done
