#!/usr/bin/env bash
# Sentry v2 — spine.service-id system-graph populate step (Doc 21 s8.1-8.3, draft.5).
#
# Writes the persistent 'svc-partition' partition into sentry-system THROUGH the
# collector framework + store layer, AS collector_user (the Wall, write side — never
# admin). ONE scan_id holding TWO services (svc-web + svc-billing): the service_id
# STAMPING helper (framework.py) fills the third partition dimension, and the store
# MERGE templates persist all 4 new nodes + 5 new edges. This is the service-layer
# evidence the partition gate (G-GRAPH-PARTITION) sweeps — every service-layer node
# must carry scan_id (and service_id where the schema declares it).
#
# Idempotent: the batch is MERGE-on-NODE-KEY, so re-running does not duplicate.
#
# Usage:  ./scripts/populate_service_partition.sh [SCAN_ID]
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

SCAN_ID="${1:-svc-partition}"
PY="${PYTHON:-$REPO_ROOT/.venv/bin/python}"
[ -x "$PY" ] || PY=python3

printf '\n\033[1m>> populating sentry-system partition scan_id=%s (2 services) via collector_role\033[0m\n' "$SCAN_ID"

"$PY" - "$SCAN_ID" <<'PY'
import os
import sys

sys.path.insert(0, "collectors")
from neo4j import GraphDatabase
import system_store as ss
from service_roundtrip_fixture import build_batch

scan_id = sys.argv[1]
uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
user = os.environ.get("COLLECTOR_USER", "collector_user")
pw = os.environ.get("COLLECTOR_PASSWORD", "collector_pw_changeme")

driver = GraphDatabase.driver(uri, auth=(user, pw))
driver.verify_connectivity()
try:
    batch = build_batch(scan_id, "svcpartitioncommit")
    ss.write_batch(driver, batch)
    # verify the round-trip: read each node back by its NODE KEY, confirm the partition
    for n in batch["nodes"]:
        key = {k: n.props[k] for k in ss.node_key(n.label)}
        stored = ss.read_node(driver, n.label, key)
        assert stored is not None, f"{n.label} {key} did not round-trip"
        assert stored.get("scan_id") == scan_id, f"{n.label}: scan_id partition missing after write"
        sid = stored.get("service_id", "-")
        print(f"  {n.label:<11} key={key}  service_id={sid!r}  provenance={stored.get('provenance')!r}")
    print(f"  edges written: {len(batch['edges'])} "
          "(SERVICE_IN_IMAGE, FILE_IN_SERVICE, EXPOSES_ENDPOINT, ROUTES_TO, CALLS_ENDPOINT)")
finally:
    driver.close()
print(f"done: scan_id={scan_id!r} (2 services) written + round-tripped as collector_user")
PY
