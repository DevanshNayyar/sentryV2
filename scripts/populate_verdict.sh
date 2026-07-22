#!/usr/bin/env bash
# Sentry v2 — P5 FLAGSHIP verdict execution step.
#
# Runs the deterministic reachable_vulnerable_dependency verdict (verdict/
# reachable_vulnerable_dependency.py) AS verdict_user — the only role that may write a
# Finding (the Wall; Doc 3 §7). It reads sentry-system + sentry-reference over the
# composite sentry-fabric, computes the flagship conjunction, and materializes ONE
# Finding into sentry-system when (and only when) the verdict FIRES.
#
# BOTH polarities, same vulnerable pyyaml@5.3.1 — the FIRE/SILENT split is REACHABILITY:
#   * cpg-vuln    reaches yaml.load            -> FIRE   -> Finding written (INV-REACH-POS)
#   * cpg-patched reaches yaml.safe_load only  -> SILENT -> no Finding     (INV-REACH-NEG)
# Cross-checked against the oracle's fixtures/pyyaml_gold/expected.json (FIRE/SILENT),
# so the graph verdict and the AST oracle agree. The verdict is the GRAPH's answer; this
# step never decides it — it runs the query and records what fired.
#
# MUST run AFTER the CPG + dependency-bridge populates (the code region + bridge it reads)
# and AFTER the reference snapshot load (the right side of the join). Idempotent: the
# Finding is MERGE-on-NODE-KEY, so re-running keeps it stable.
#
# Usage:  ./scripts/populate_verdict.sh
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

PY="${PYTHON:-$REPO_ROOT/.venv/bin/python}"
[ -x "$PY" ] || PY=python3

SNAPSHOT_ID="${SNAPSHOT_ID:-gold-2020-14343-v1}"

printf '\n\033[1m>> running the flagship verdict on both polarities, writing Finding(s) as verdict_role\033[0m\n'

SNAPSHOT_ID="$SNAPSHOT_ID" "$PY" - <<'PY'
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, "verdict")
from neo4j import GraphDatabase
import reachable_vulnerable_dependency as rvd

REPO_ROOT = os.getcwd()
GOLD = Path(REPO_ROOT) / "fixtures" / "pyyaml_gold"
spec = json.loads((GOLD / "expected.json").read_text())

# Verdict inputs come from the oracle's own fixture spec (no drift between what the
# oracle asserts and what the graph verdict targets): the vulnerable dependency, the
# vulnerable sink symbol, and the snapshot to pin to.
PURL = spec["dependency"]["purl"]
SINK = spec["vulnerable_sink"]
SINK_FQN = f"{SINK['module']}.{SINK['function']}"   # e.g. 'yaml.load'
SNAPSHOT_ID = os.environ.get("SNAPSHOT_ID", "gold-2020-14343-v1")

# polarity name -> (scan_id partition written by populate_cpg_partitions.sh). The minimal
# P5 gate is FIRE + SILENT only; the indeterminate polarity is NOT in P5's scope (it has
# no CPG partition) and is deliberately skipped here (CLAUDE.md scope discipline).
POLARITY_SCAN = {"vulnerable": "cpg-vuln", "patched": "cpg-patched"}

uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
user = os.environ.get("VERDICT_USER", "verdict_user")
pw = os.environ.get("VERDICT_PASSWORD", "verdict_pw_changeme")

driver = GraphDatabase.driver(uri, auth=(user, pw))
driver.verify_connectivity()
failures = []
try:
    for pol in spec["polarities"]:
        name = pol["name"]
        if name not in POLARITY_SCAN:
            continue
        scan_id = POLARITY_SCAN[name]
        expected_fire = pol["expected_verdict"] == "FIRE"

        result = rvd.run_verdict(driver, scan_id=scan_id, purl=PURL,
                                 sink_fqn=SINK_FQN, snapshot_id=SNAPSHOT_ID)
        got = "FIRE" if result.fired else "SILENT"
        ok = result.fired == expected_fire
        flag = "OK" if ok else "MISMATCH"
        print(f"  [{flag}] {name:<11} scan_id={scan_id!r:<13} expected={pol['expected_verdict']:<7} "
              f"got={got:<7} ({pol['maps_to_invariant']})")
        if result.fired:
            print(f"           Finding uid={result.uid[:12]} confidence={result.confidence} "
                  f"provenance={result.provenance} cve={result.cve_id} cwe={result.cwe_id} "
                  f"pinned={result.reference_snapshot_id}")
        for r in result.reasons:
            print(f"           - {r}")
        if not ok:
            failures.append(f"{name}: expected {pol['expected_verdict']}, got {got}")
finally:
    driver.close()

if failures:
    print("\nVERDICT POPULATE FAILED:", "; ".join(failures), file=sys.stderr)
    raise SystemExit(1)
print("\ndone: flagship verdict ran on both polarities; FIRE on cpg-vuln, SILENT on cpg-patched "
      "(cross-checked against expected.json)")
PY
