#!/usr/bin/env bash
# Sentry v2 — spine.template-fixture system-graph populate step (Doc 21 §8.5 / §11).
#
# Writes the FIRE polyglot 2-service scan (Go web front-end -> Python billing) into
# sentry-system THROUGH the collector framework + store layer, AS collector_user (the
# Wall, write side — never admin). ONE scan_id holding BOTH services and the Correlator's
# cross-service crossing (CALLS_ENDPOINT + ROUTES_TO), so the read-only neo4j twin
# `test_polyglot_fixture_crossing_is_in_graph` becomes non-vacuous.
#
# Idempotent: the batch is MERGE-on-NODE-KEY, so re-running does not duplicate.
#
# Usage:  ./scripts/populate_template_fixture.sh
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

PY="${PYTHON:-$REPO_ROOT/.venv/bin/python}"
[ -x "$PY" ] || PY=python3

printf '\n\033[1m>> populating sentry-system with the polyglot FIRE 2-service scan via collector_role\033[0m\n'

"$PY" - <<'PY'
import os
import sys

sys.path.insert(0, "collectors")
from neo4j import GraphDatabase
import template_fixture as tf

uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
user = os.environ.get("COLLECTOR_USER", "collector_user")
pw = os.environ.get("COLLECTOR_PASSWORD", "collector_pw_changeme")

driver = GraphDatabase.driver(uri, auth=(user, pw))
driver.verify_connectivity()
try:
    batch = tf.populate(driver)
    ce = [e for e in batch["edges"] if e.rtype == "CALLS_ENDPOINT"]
    rt = [e for e in batch["edges"] if e.rtype == "ROUTES_TO"]
    print(f"  scan_id={tf.FIRE_SCAN!r}  nodes={len(batch['nodes'])}  edges={len(batch['edges'])}")
    print(f"  CALLS_ENDPOINT={len(ce)} (prov={[e.props['provenance'] for e in ce]})  "
          f"ROUTES_TO={len(rt)} (prov={[e.props['provenance'] for e in rt]})")
    # confirm the crossing is traversable in-graph (the exact twin query, non-vacuous)
    with driver.session(database=os.environ.get("SENTRY_SYSTEM_DB", "sentry-system")) as s:
        crossing = s.run(
            "MATCH (:CpgCall {scan_id:$sc})-[ce:CALLS_ENDPOINT]->(:Endpoint)"
            "-[:ROUTES_TO]->(:CpgMethod) WHERE ce.provenance='inferred' "
            "RETURN count(*) AS v", sc=tf.FIRE_SCAN).single()["v"]
    assert crossing > 0, "the FIRE crossing did not round-trip into sentry-system"
    print(f"  in-graph crossing count = {crossing}  (non-vacuous)")
finally:
    driver.close()
print(f"done: FIRE_SCAN={tf.FIRE_SCAN!r} written + crossing verified as collector_user")
PY
