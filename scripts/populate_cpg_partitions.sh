#!/usr/bin/env bash
# Sentry v2 — S4 (P3) CPG-adapter system-graph populate step.
#
# Normalizes BOTH gold targets through the REAL CPG adapter (collectors/cpg_adapter.py,
# Doc 8) and writes the resulting canonical batches into sentry-system THROUGH the
# collector framework + store layer, AS collector_user (the Wall, write side — never
# admin). Two DISTINCT partitions so the polarities are separable:
#   * vulnerable_target.py -> scan_id='cpg-vuln'    (the FIRE polarity's code region)
#   * patched_target.py    -> scan_id='cpg-patched' (the SILENT polarity's code region)
#
# This is the framework-written evidence the provenance/partition gate's P3 non-vacuity
# guard checks (tests/test_graph_invariants.py). It does NOT decide a verdict — it only
# LANDS the normalized code region the P5 reachability query will later walk.
#
# Idempotent: the adapter's nodes use the deterministic uid (Doc 2 §5.3) and the batch
# is MERGE-on-NODE-KEY, so re-running does not duplicate.
#
# Usage:  ./scripts/populate_cpg_partitions.sh
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

PY="${PYTHON:-$REPO_ROOT/.venv/bin/python}"
[ -x "$PY" ] || PY=python3

printf '\n\033[1m>> normalizing both gold targets via the CPG adapter, writing as collector_role\033[0m\n'

"$PY" - <<'PY'
import json
import os
import sys

sys.path.insert(0, "collectors")
from neo4j import GraphDatabase
import system_store as ss
from cpg_adapter import CpgAdapter

REPO_ROOT = os.getcwd()
GOLD = os.path.join(REPO_ROOT, "fixtures", "pyyaml_gold")

# Entry functions come from the fixture's own expected.json (no drift between the
# oracle's entry points and what the adapter marks as exposed EntryPoints).
spec = json.load(open(os.path.join(GOLD, "expected.json")))
entry_funcs = [e["function"] for e in spec["entry_points"]]

# (target file, scan_id, synthetic commit_sha) per polarity.
JOBS = [
    ("vulnerable_target.py", "cpg-vuln", "p3cpgvuln"),
    ("patched_target.py", "cpg-patched", "p3cpgpatched"),
]

uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
user = os.environ.get("COLLECTOR_USER", "collector_user")
pw = os.environ.get("COLLECTOR_PASSWORD", "collector_pw_changeme")

driver = GraphDatabase.driver(uri, auth=(user, pw))
driver.verify_connectivity()
try:
    from pathlib import Path
    for target, scan_id, commit_sha in JOBS:
        batch = CpgAdapter(scan_id, commit_sha).normalize(Path(GOLD) / target, entry_funcs)
        ss.write_batch(driver, batch)
        # verify each node round-trips by its NODE KEY (write actually landed)
        for n in batch["nodes"]:
            key = {k: n.props[k] for k in ss.node_key(n.label)}
            assert ss.read_node(driver, n.label, key) is not None, \
                f"{n.label} {key} did not round-trip"
        labels = sorted({n.label for n in batch["nodes"]})
        counts = {lbl: ss.count_nodes(driver, lbl, scan_id) for lbl in labels}
        print(f"  {target:<22} scan_id={scan_id!r:<14} "
              f"nodes={len(batch['nodes'])} edges={len(batch['edges'])} {counts}")
finally:
    driver.close()
print("done: both CPG partitions written + round-tripped as collector_user")
PY
