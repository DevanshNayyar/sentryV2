#!/usr/bin/env bash
# Sentry v2 — P5 version-store Snapshot populate step.
#
# Materializes the authoritative Snapshot METADATA node for the gold reference snapshot
# into sentry-version, AS memory_user — the version store's only writer (the Wall;
# Doc 3 §7 / Doc 6). The reference loader (load_reference_snapshot.sh) deliberately does
# NOT create this node ("Snapshot METADATA lives in the version store, written by
# memory_role"); P5 needs it because every Finding pins to it and INV-PIN (G-GRAPH-PIN)
# asserts that pin resolves to a real Snapshot.
#
# The snapshot_id MUST equal the one the reference snapshot was loaded under (the
# Finding's reference_snapshot_id pins to exactly this canon). Idempotent MERGE-on-NODE-
# KEY (the snapshot is immutable; re-running is a no-op). Mirrors the Snapshot MERGE in
# stores/version/write_records.cypher (the canonical template).
#
# Usage:  ./scripts/populate_version_snapshot.sh [SNAPSHOT_ID]
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

# Keep in lockstep with load_reference_snapshot.sh's default.
SNAPSHOT_ID="${SNAPSHOT_ID:-${1:-gold-2020-14343-v1}}"
CREATED_AT="${SNAPSHOT_CREATED_AT:-2026-06-30T00:00:00Z}"
MODEL_VERSION="${EXTRACTION_MODEL_VERSION:-structured-spine-seed-v1}"

CONTAINER="${SENTRY_NEO4J_CONTAINER:-sentry-neo4j}"
DB="${SENTRY_VERSION_DB:-sentry-version}"
USER="${MEMORY_USER:-memory_user}"
PASS="${MEMORY_PASSWORD:-memory_pw_changeme}"

say() { printf '\n\033[1m>> %s\033[0m\n' "$*"; }

command -v docker >/dev/null 2>&1 || { echo "ERROR: docker not found" >&2; exit 1; }

say "writing Snapshot('$SNAPSHOT_ID') into '$DB' as '$USER' (the version store's writer)"
docker exec -i "$CONTAINER" cypher-shell \
  -u "$USER" -p "$PASS" -d "$DB" \
  --fail-fast --format plain \
  -P "snapshot_id => '$SNAPSHOT_ID'" \
  -P "created_at => '$CREATED_AT'" \
  -P "extraction_model_version => '$MODEL_VERSION'" \
  "MERGE (sn:Snapshot {snapshot_id: \$snapshot_id})
   SET sn.created_at = datetime(\$created_at),
       sn.extraction_model_version = \$extraction_model_version,
       sn.provenance = 'proven';"

say "verifying the Snapshot node is present + pinned"
docker exec -i "$CONTAINER" cypher-shell -u "$USER" -p "$PASS" -d "$DB" --format plain \
  -P "snapshot_id => '$SNAPSHOT_ID'" \
  "MATCH (sn:Snapshot {snapshot_id: \$snapshot_id})
   RETURN sn.snapshot_id AS snapshot_id, sn.provenance AS provenance,
          sn.extraction_model_version AS model;"

say "done: gold Snapshot materialized in the version store as memory_user"
