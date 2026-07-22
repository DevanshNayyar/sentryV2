#!/usr/bin/env bash
# Doc 3 s6 — ordered, healthcheck-gated initialization. Neo4j does NOT auto-run
# mounted Cypher; this runner is the mechanism. Applies each file against the
# correct database with --fail-fast so any DDL error stops init loudly rather than
# leaving a half-provisioned DBMS.
set -euo pipefail

# Connection settings. The compose file passes NEO4J_URI / NEO4J_INIT_USER /
# NEO4J_INIT_PASSWORD; accept those first, falling back to the older
# NEO4J_HOST/USER/PASSWORD names and finally to local defaults. (The mismatch
# between these two naming schemes is what made init connect to localhost inside
# its own container and get "Connection refused".)
NEO4J_URI="${NEO4J_URI:-neo4j://${NEO4J_HOST:-localhost}:7687}"
NEO4J_USER="${NEO4J_INIT_USER:-${NEO4J_USER:-neo4j}}"
NEO4J_PASSWORD="${NEO4J_INIT_PASSWORD:-${NEO4J_PASSWORD:-sentry_admin_changeme}}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Bolt readiness gate. The compose healthcheck (`neo4j status`) goes green when
# the process is up, which can be BEFORE Bolt accepts queries. Poll a trivial
# query until it succeeds so init does not race the DBMS.
echo ">> waiting for Bolt at ${NEO4J_URI} to accept queries"
for attempt in $(seq 1 60); do
  # Probe with a valid SYSTEM command (the `system` db rejects plain Cypher like
  # `RETURN 1`). SHOW DATABASES proves Bolt + auth + the system db are serving.
  if cypher-shell -a "$NEO4J_URI" -u "$NEO4J_USER" -p "$NEO4J_PASSWORD" \
       -d system --format plain 'SHOW DATABASES;' >/dev/null 2>&1; then
    echo ">> Bolt is serving (after ${attempt} attempt(s))"
    break
  fi
  if [ "$attempt" -eq 60 ]; then
    echo "ERROR: Bolt did not accept queries within ~120s" >&2
    exit 1
  fi
  sleep 2
done

run() {  # run <database> <file>
  echo ">> applying $2 on database '$1'"
  cypher-shell -a "$NEO4J_URI" -u "$NEO4J_USER" -p "$NEO4J_PASSWORD" \
    -d "$1" --fail-fast --format plain < "$HERE/$2"
}

# 1) databases (created against the reserved `system` db)
run system   01_create_databases.cypher

# 2) constraints, each on its own constituent
run sentry-system    02_constraints_system.cypher
run sentry-reference 03_constraints_reference.cypher
run sentry-version   04_constraints_version.cypher

# 3) composite database + aliases (on `system`)
run system   05_composite_database.cypher

# 4) RBAC roles + privileges (the Wall at the privilege layer; on `system`)
run system   06_rbac_roles.cypher

# 5) role-bound users (narrator_user for the RBAC-wall gate; on `system`)
run system   07_users.cypher

echo ">> init complete. Verify: SHOW DATABASES; SHOW CONSTRAINTS; SHOW ROLES; SHOW USERS;"
