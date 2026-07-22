#!/usr/bin/env bash
# Sentry v2 — S1 (P1) reference snapshot loader.
#
# Loads stores/reference/load_snapshot.cypher into the sentry-reference canon,
# pinned to a fixed snapshot_id, executed AS reference_refresh_user — canon's only
# writer (the Wall; Doc 3 §7 / Doc 5 §4). The loader is MERGE-on-NODE-KEY, so the
# snapshot is IMMUTABLE and the load is idempotent: re-running with the same
# snapshot_id is a no-op. A changed snapshot is a NEW snapshot_id, never an
# in-place rewrite (Doc 2 §6, Doc 5 §6).
#
# Usage:  ./scripts/load_reference_snapshot.sh [SNAPSHOT_ID]
#         SNAPSHOT_ID=gold-2020-14343-v1 ./scripts/load_reference_snapshot.sh
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

# Pinned snapshot id. Stable + descriptive; reused at P5 as the Finding's
# reference_snapshot_id, so the verdict pins to exactly this canon.
SNAPSHOT_ID="${SNAPSHOT_ID:-${1:-gold-2020-14343-v1}}"

CONTAINER="${SENTRY_NEO4J_CONTAINER:-sentry-neo4j}"
DB="${SENTRY_REFERENCE_DB:-sentry-reference}"
USER="${REFERENCE_REFRESH_USER:-reference_refresh_user}"
PASS="${REFERENCE_REFRESH_PASSWORD:-reference_refresh_pw_changeme}"
CYPHER_FILE="stores/reference/load_snapshot.cypher"

say() { printf '\n\033[1m>> %s\033[0m\n' "$*"; }

[ -f "$CYPHER_FILE" ] || { echo "ERROR: $CYPHER_FILE not found" >&2; exit 1; }
command -v docker >/dev/null 2>&1 || { echo "ERROR: docker not found" >&2; exit 1; }

say "loading $CYPHER_FILE into '$DB' as '$USER' (snapshot_id=$SNAPSHOT_ID)"
# --fail-fast: any DDL/constraint error stops the load loudly (no silent partial).
docker exec -i "$CONTAINER" cypher-shell \
  -u "$USER" -p "$PASS" -d "$DB" \
  --fail-fast --format plain \
  -P "snapshot_id => '$SNAPSHOT_ID'" \
  < "$CYPHER_FILE"

say "verifying the gold chain is present + pinned to $SNAPSHOT_ID"
docker exec -i "$CONTAINER" cypher-shell -u "$USER" -p "$PASS" -d "$DB" --format plain \
  -P "snapshot_id => '$SNAPSHOT_ID'" \
  "MATCH (c:Cve {snapshot_id:\$snapshot_id})-[:HAS_WEAKNESS]->(w:Cwe),
         (c)-[:AFFECTS]->(p:Cpe),
         (c)-[:HAS_SCORE]->(v:Cvss)
   RETURN c.cve_id AS cve, w.cwe_id AS cwe, p.cpe23 AS cpe,
          v.base_score AS cvss, v.severity AS severity;"

say "done. (Snapshot METADATA node lives in the version store, Doc 6 — written by"
echo "   memory_role; not part of this P1 reference load.)"
