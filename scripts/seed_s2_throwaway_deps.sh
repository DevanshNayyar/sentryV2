#!/usr/bin/env bash
# Sentry v2 — S2 THROWAWAY system fixtures (TEMPORARY; superseded by S7).
#
# Seeds two Dependency nodes into sentry-system so the purl-native gate has a left
# side to join, BEFORE the real SBOM collector exists. These are SCAFFOLDING:
#   * pkg:pypi/pyyaml@5.3.1  POSITIVE  — in [0, 5.4)  -> must match
#   * pkg:pypi/pyyaml@5.4    NEGATIVE  — == fixed boundary, half-open excludes it
# Both: scan_id='gold', provenance='declared' (an SBOM declares its deps), all
# schema-required Dependency properties set so the write is conformant and the NODE
# KEY + provenance-existence constraints accept it.
#
# Seeded AS the admin user, NOT through a collector: collector_role/collector_user
# are not provisioned until P2 (S3), and the user explicitly scoped these as raw-Cypher
# throwaways. S7's CycloneDX parser writes the REAL Dependency (as collector_role) and
# supersedes this seed — at which point this script can be deleted.
#
# Usage:  ./scripts/seed_s2_throwaway_deps.sh
set -euo pipefail

CONTAINER="${SENTRY_NEO4J_CONTAINER:-sentry-neo4j}"
DB="${SENTRY_SYSTEM_DB:-sentry-system}"
USER="${NEO4J_USER:-neo4j}"
PASS="${NEO4J_PASSWORD:-sentry_admin_changeme}"

say() { printf '\n\033[1m>> %s\033[0m\n' "$*"; }
command -v docker >/dev/null 2>&1 || { echo "ERROR: docker not found" >&2; exit 1; }

say "seeding THROWAWAY S2 Dependency fixtures into '$DB' (scan_id='gold')"
docker exec -i "$CONTAINER" cypher-shell -u "$USER" -p "$PASS" -d "$DB" --fail-fast --format plain <<'CYPHER'
// POSITIVE — in range [0, 5.4)
MERGE (d:Dependency {scan_id: 'gold', purl: 'pkg:pypi/pyyaml@5.3.1'})
SET d.commit_sha = 's2-throwaway', d.name = 'pyyaml', d.version = '5.3.1',
    d.ecosystem = 'pypi', d.scope = 'required', d.provenance = 'declared';
// NEGATIVE — at the fixed boundary, half-open excludes it
MERGE (d:Dependency {scan_id: 'gold', purl: 'pkg:pypi/pyyaml@5.4'})
SET d.commit_sha = 's2-throwaway', d.name = 'pyyaml', d.version = '5.4',
    d.ecosystem = 'pypi', d.scope = 'required', d.provenance = 'declared';
CYPHER

say "verifying both fixtures present in '$DB'"
docker exec -i "$CONTAINER" cypher-shell -u "$USER" -p "$PASS" -d "$DB" --format plain \
  "MATCH (d:Dependency {scan_id:'gold'}) RETURN d.purl AS purl, d.version AS version, d.scope AS scope, d.provenance AS provenance ORDER BY d.purl;"
