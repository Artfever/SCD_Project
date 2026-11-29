#!/usr/bin/env bash
# Type check every Python service.
set -euo pipefail
cd "$(dirname "$0")/.."

PYTHON=${PYTHON:-python}
for dir in services/*/ jobs/*/; do
  # The UI also has a src folder, but no Python in it
  compgen -G "${dir}src/*.py" >/dev/null || continue
  echo "== mypy ${dir}"
  extra=$([ -f "${dir}tests_support.py" ] && echo tests_support.py || true)
  (cd "$dir" && "$PYTHON" -m mypy --config-file ../../pyproject.toml src tests $extra)
done

# The cross-service suites, and the stand-in database that runs inside the profile service
echo "== mypy eval/behaviour"
(cd eval/behaviour && "$PYTHON" -m mypy --config-file ../../pyproject.toml tests)
(cd services/profile &&
  "$PYTHON" -m mypy --config-file ../../pyproject.toml src ../../eval/behaviour/support/memory_profile.py)
