#!/usr/bin/env bash
set -u
cd "$(dirname "$0")/.."
status=0
.venv/bin/python scripts/workflow.py validate || status=1
.venv/bin/python -m pytest -q || status=1
git diff --check || status=1
exit "$status"
