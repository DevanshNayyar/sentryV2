#!/usr/bin/env bash
# Thin wrapper: activate the venv (for pyyaml + pytest) and run the orchestrator.
# Usage:  ./harness/orchestrate.sh <plan|run|status|approve|reset> [args...]
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"
[ -f .venv/bin/activate ] && source .venv/bin/activate
exec python harness/orchestrate.py "$@"
