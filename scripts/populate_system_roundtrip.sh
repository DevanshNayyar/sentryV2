#!/usr/bin/env bash
# Sentry v2 — S3 (P2) system-graph populate step.
#
# Writes the persistent 'p2-roundtrip' partition into sentry-system THROUGH the
# collector framework + store layer, AS collector_user (the Wall, write side — never
# admin). This is the framework-written evidence the provenance/partition gate's
# non-vacuity guard checks; it is deliberately a DISTINCT scan_id from the S2 'gold'
# throwaway deps, so the gate proves it is testing framework writes, not leftovers.
#
# Idempotent: the batch is MERGE-on-NODE-KEY, so re-running does not duplicate.
#
# Usage:  ./scripts/populate_system_roundtrip.sh [SCAN_ID]
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

SCAN_ID="${1:-p2-roundtrip}"
PY="${PYTHON:-$REPO_ROOT/.venv/bin/python}"
[ -x "$PY" ] || PY=python3

printf '\n\033[1m>> populating sentry-system partition scan_id=%s via collector_role\033[0m\n' "$SCAN_ID"

"$PY" - "$SCAN_ID" <<'PY'
import os
import sys

sys.path.insert(0, "collectors")
from neo4j import GraphDatabase
import system_store as ss
from p2_roundtrip_fixture import build_batch

scan_id = sys.argv[1]
uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
user = os.environ.get("COLLECTOR_USER", "collector_user")
pw = os.environ.get("COLLECTOR_PASSWORD", "collector_pw_changeme")

driver = GraphDatabase.driver(uri, auth=(user, pw))
driver.verify_connectivity()
try:
    batch = build_batch(scan_id, "p2roundtripcommit")
    ss.write_batch(driver, batch)
    # verify the round-trip: read each node back by its NODE KEY
    for n in batch["nodes"]:
        key = {k: n.props[k] for k in ss.node_key(n.label)}
        stored = ss.read_node(driver, n.label, key)
        assert stored is not None, f"{n.label} {key} did not round-trip"
        print(f"  {n.label:<10} key={key}  provenance={stored.get('provenance')!r}")
finally:
    driver.close()
print(f"done: scan_id={scan_id!r} written + round-tripped as collector_user")
PY
