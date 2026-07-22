#!/usr/bin/env bash
# Sentry v2 — S2 (P1) purl-native OSV loader.
#
# Loads stores/reference/load_osv.cypher into the sentry-reference canon AS
# reference_refresh_user — canon's only writer (the Wall; Doc 3 s7 / Doc 5 s2-3).
# Pinned to the SAME snapshot_id as the S1 gold seed (default gold-2020-14343-v1) so
# ALIASES_CVE resolves to the already-loaded Cve and the purl path is complete.
# MERGE-on-NODE-KEY => idempotent / immutable snapshot. A changed record is a NEW
# snapshot_id, never an in-place rewrite (Doc 2 s6).
#
# Usage:  ./scripts/load_osv_snapshot.sh [SNAPSHOT_ID]
#         SNAPSHOT_ID=gold-2020-14343-v1 ./scripts/load_osv_snapshot.sh
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

SNAPSHOT_ID="${SNAPSHOT_ID:-${1:-gold-2020-14343-v1}}"

CONTAINER="${SENTRY_NEO4J_CONTAINER:-sentry-neo4j}"
DB="${SENTRY_REFERENCE_DB:-sentry-reference}"
USER="${REFERENCE_REFRESH_USER:-reference_refresh_user}"
PASS="${REFERENCE_REFRESH_PASSWORD:-reference_refresh_pw_changeme}"
CYPHER_FILE="stores/reference/load_osv.cypher"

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

say "verifying the purl-native chain is present + pinned to $SNAPSHOT_ID"
# Reaches the CVE via the OSV path ONLY (no Cpe). If ALIASES_CVE silently did not
# resolve (e.g. wrong snapshot_id), cve comes back null -> visible here, and the
# G-GRAPH-PURL-MATCH gate would go RED on the missing CVE.
docker exec -i "$CONTAINER" cypher-shell -u "$USER" -p "$PASS" -d "$DB" --format plain \
  -P "snapshot_id => '$SNAPSHOT_ID'" \
  "MATCH (osv:OsvVuln {snapshot_id:\$snapshot_id})-[:AFFECTS_RANGE]->(ar:AffectedRange {snapshot_id:\$snapshot_id})
   OPTIONAL MATCH (osv)-[:ALIASES_CVE]->(cve:Cve {snapshot_id:\$snapshot_id})
   RETURN osv.osv_id AS osv, ar.ecosystem AS eco, ar.package AS pkg,
          ar.introduced AS introduced, ar.fixed AS fixed, cve.cve_id AS aliases_cve;"

say "done. (No MATCHES_PURL edge is written; that cross-store join is computed by"
echo "   verdict/purl_match.py and materialized only by the verdict at S8.)"
