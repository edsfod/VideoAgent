#!/usr/bin/env bash
# Which test.yml jobs a push needs, from the files it changed; the rules live in changed_jobs.py.
# Prints cli=, gui= and installer= to $GITHUB_OUTPUT, or to stdout when run by hand:
# bash .github/scripts/changed-jobs.sh [base [head]]; head defaults to HEAD.
set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
if command -v python3 >/dev/null 2>&1 && python3 -c '' 2>/dev/null; then
  exec python3 "$here/changed_jobs.py" "$@"
fi
exec uv run --no-project --quiet python "$here/changed_jobs.py" "$@"
