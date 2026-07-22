#!/usr/bin/env bash
# Sentry v2 — end-to-end data-plane run (gold vulnerable codebase -> graph).
#
# This is a CONVENIENCE ORCHESTRATOR. It does not add capability and it does not
# touch the Wall: it runs the already-proven populate scripts in the documented
# order (SENTRY_V2_BUILD_STATE.md), each of which drives a REAL collector as its
# REAL role user, then points you at the Neo4j browser to SEE the graph.
#
# The "vulnerable codebase" is the gold fixture fixtures/pyyaml_gold/ :
#   vulnerable_target.py  reaches yaml.load   (pyyaml 5.3.1, CVE-2020-14343)  -> verdict FIRES
#   patched_target.py     reaches yaml.safe_load only                         -> verdict SILENT
#
# Data flows through the data plane, across the Wall, per role:
#   reference_refresh_user  -> load CVE canon (right side of the flagship join)
#   collector_user          -> CPG adapter (ast) + dependency collector + EXPORTS_MODULE bridge
#   verdict_user            -> deterministic flagship query -> Finding  (the ONLY Finding writer)
#
# PRECONDITION: infra up + provisioned. Run ./scripts/bootstrap.sh once first if the
# databases/roles do not exist yet. This script assumes they do.
#
# Usage:  ./scripts/run_e2e.sh
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"
[ -f .venv/bin/activate ] && source .venv/bin/activate

step() { printf '\n\033[1m=== %s\033[0m\n' "$*"; }

step "1/7  reference snapshot — load CVE-2020-14343 canon (reference_refresh_user)"
./scripts/load_reference_snapshot.sh
./scripts/load_osv_snapshot.sh

step "2/7  version store — Snapshot metadata node (so every Finding pin resolves)"
./scripts/populate_version_snapshot.sh

step "3/7  S2 — throwaway system deps (partition/round-trip witness)"
./scripts/seed_s2_throwaway_deps.sh

step "4/7  P2 — framework write-layer round-trip (collector_user)"
./scripts/populate_system_roundtrip.sh

step "5/7  P3 — CPG adapter: normalize the vulnerable + patched source to the graph"
./scripts/populate_cpg_partitions.sh

step "6/7  P4 — dependency collector + EXPORTS_MODULE bridge (the flagship join surface)"
./scripts/populate_dependency_bridge.sh

step "7/7  P5 — flagship verdict: FIRE on vulnerable, SILENT on patched -> Finding"
./scripts/populate_verdict.sh

step "DONE — the data plane is populated. See the graph:"
cat <<'EOF'

  Neo4j Browser:  http://localhost:7474
    bolt://localhost:7687   (any role user; read-only exploring: narrator_user / narrator_pw_changeme)

  Pick the database (top-left DB selector) then run a query. Useful ones:

  -- the FIRED verdict and everything it stands on (db: sentry-system)
  MATCH (f:Finding) RETURN f;

  -- the reachability chain the vulnerable polarity walks (db: sentry-system)
  MATCH p = (e:EntryPoint {scan_id:'cpg-vuln'})-[:RESOLVES_TO*]->(c:CpgCall)
  RETURN p LIMIT 50;

  -- the flagship join surface: dependency -> module bridge (db: sentry-system)
  MATCH (d:Dependency)-[:EXPORTS_MODULE]->(m:CpgModule) RETURN d, m;

  -- the CVE canon (right side of the join) (db: sentry-reference)
  MATCH (n) RETURN n LIMIT 100;

  Prove it honestly:  pytest tests/ -m neo4j -q      (expect 67/67 green)
EOF
