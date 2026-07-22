#!/usr/bin/env bash
# Sentry v2 — S0 bootstrap. The literal first command of the build.
#
# Brings up the data-plane infrastructure, waits for the one-shot init container
# to finish provisioning (databases -> constraints -> composite -> RBAC roles),
# then runs the gates so you SEE the Wall stand up:
#   * structural gates (no DB)  -> must already be green
#   * neo4j gates (RBAC wall)   -> stop SKIPPING and start passing
#
# This does not build any component. It pours the foundation S1+ stands on.
# Usage:  ./scripts/bootstrap.sh
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"
COMPOSE="infra/docker-compose.yml"
INIT_CONTAINER="sentry-neo4j-init"

say() { printf '\n\033[1m=== %s\033[0m\n' "$*"; }

# Activate the venv if present so pytest + deps resolve.
[ -f .venv/bin/activate ] && source .venv/bin/activate

say "1/4 bringing up infra (neo4j enterprise + one-shot init)"
if ! command -v docker >/dev/null 2>&1; then
  echo "ERROR: docker not found. Install Docker Desktop and retry." >&2
  exit 1
fi
docker compose -f "$COMPOSE" up -d || { echo "ERROR: compose up failed." >&2; exit 1; }

say "2/4 waiting for provisioning to complete (init container exit)"
# The init container is restart:no and exits when init.sh finishes. Its exit
# code IS the provisioning verdict.
INIT_EXIT="$(docker wait "$INIT_CONTAINER" 2>/dev/null || echo 1)"
echo "init container exit code: ${INIT_EXIT}"
if [ "$INIT_EXIT" != "0" ]; then
  echo "ERROR: provisioning failed. Logs:" >&2
  docker logs "$INIT_CONTAINER" 2>&1 | tail -n 40
  exit 1
fi
docker logs "$INIT_CONTAINER" 2>&1 | tail -n 12

say "3/4 structural gates (no DB) — must be green"
pytest -m "not neo4j" -q || { echo "ERROR: structural gates red. Fix before proceeding." >&2; exit 1; }

say "4/4 graph gates (DB up) — the RBAC Wall should now PASS, not skip"
pytest -m neo4j -q
GRAPH_EXIT=$?

say "S0 result"
if [ "$GRAPH_EXIT" -eq 0 ]; then
  echo "FOUNDATION POURED: infra up, provisioned, RBAC wall enforced."
  echo "Next: ./scripts/kickoff.sh P1   (load context for the reference-graph sprint)"
else
  echo "Infra is up and structural gates pass, but a graph gate is RED (not skipped)."
  echo "Inspect the output above. S0 is not done until the RBAC wall passes."
fi
echo "(neo4j browser: http://localhost:7474  bolt://localhost:7687)"
exit "$GRAPH_EXIT"
