#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ! -x .venv/bin/python ]]; then
  python3 -m venv .venv
fi
.venv/bin/python -c 'import sys; assert sys.version_info >= (3,11), "Use Python 3.11 or newer"'
if ! cmp -s requirements.txt .venv/planner-installed.txt; then
  .venv/bin/python -m pip install -r requirements.txt
  cp requirements.txt .venv/planner-installed.txt
fi
exec .venv/bin/python app.py --open "$@"
