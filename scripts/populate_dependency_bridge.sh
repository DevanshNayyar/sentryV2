#!/usr/bin/env bash
# Sentry v2 — P4 dependency collector + EXPORTS_MODULE bridge populate step.
#
# Parses the gold CycloneDX SBOM through the REAL dependency collector
# (collectors/dependency_collector.py, Doc 9) and writes Dependency(pyyaml@5.3.1) +
# the EXPORTS_MODULE bridge into sentry-system THROUGH the collector framework + store
# layer, AS collector_user (the Wall, write side — never admin).
#
# PARTITION DECISION (Doc 9 §2). EXPORTS_MODULE is a sentry-system edge, so the
# Dependency and the CpgModule it bridges to MUST share a scan_id (the store MATCHes
# both endpoints by NODE KEY). P3's CPG adapter landed CpgModule('yaml') in BOTH
# polarity partitions (cpg-vuln, cpg-patched), so the bridge is written INTO those same
# partitions — mirroring P3's (scan_id, commit_sha) — never into a fresh partition where
# no CpgModule('yaml') exists (the edge would dangle and the flagship join would return
# zero rows on the gold case itself). The bridge is present in BOTH polarities because
# the dependency is declared in both code versions; only REACHABILITY differs, and that
# FIRE/SILENT verdict is P5's job, not this step's.
#
# This step does NOT author CpgModule — that node is the CPG adapter's (Doc 8). It
# ASSERTS the bridge target pre-exists, writes the Dependency + the edge, then ROUND-
# TRIPS the Dependency node AND the EXPORTS_MODULE edge by key: the store's edge writer
# is MATCH-MATCH-MERGE (Doc 4 §3), so a missing endpoint silently DROPS the edge — we
# verify the edge actually landed, not just the batch count. Idempotent: MERGE-on-NODE-
# KEY, so re-running keeps counts stable.
#
# MUST run AFTER scripts/populate_cpg_partitions.sh (the bridge target must exist first).
#
# Usage:  ./scripts/populate_dependency_bridge.sh
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

PY="${PYTHON:-$REPO_ROOT/.venv/bin/python}"
[ -x "$PY" ] || PY=python3

printf '\n\033[1m>> parsing gold SBOM via the dependency collector, writing Dependency + bridge as collector_role\033[0m\n'

"$PY" - <<'PY'
import os
import sys
from pathlib import Path

sys.path.insert(0, "collectors")
from neo4j import GraphDatabase
import system_store as ss
from dependency_collector import DependencyCollector

REPO_ROOT = os.getcwd()
SBOM = Path(REPO_ROOT) / "fixtures" / "pyyaml_gold" / "sbom.json"
SYSTEM_DB = ss.SYSTEM_DB

GOLD_PURL = "pkg:pypi/pyyaml@5.3.1"
GOLD_MODULE = "yaml"

# (scan_id, commit_sha) per polarity — MIRROR scripts/populate_cpg_partitions.sh so the
# Dependency joins the SAME scan partition the CPG adapter wrote CpgModule('yaml') into.
JOBS = [
    ("cpg-vuln", "p3cpgvuln"),
    ("cpg-patched", "p3cpgpatched"),
]

uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
user = os.environ.get("COLLECTOR_USER", "collector_user")
pw = os.environ.get("COLLECTOR_PASSWORD", "collector_pw_changeme")

driver = GraphDatabase.driver(uri, auth=(user, pw))
driver.verify_connectivity()
try:
    for scan_id, commit_sha in JOBS:
        # Doc 9 §2 precondition: the bridge TARGET (P3's CpgModule) must already exist in
        # this partition, or the edge dangles (silent zero-row failure). Fail loudly.
        with driver.session(database=SYSTEM_DB) as s:
            mods = s.run(
                "MATCH (m:CpgModule {scan_id:$sid, import_name:$im}) RETURN count(m) AS v",
                sid=scan_id, im=GOLD_MODULE).single()["v"]
        assert mods > 0, (
            f"CpgModule(import_name={GOLD_MODULE!r}) absent in {scan_id!r} — run "
            "scripts/populate_cpg_partitions.sh first (the bridge target must exist, Doc 9 §2)")

        batch = DependencyCollector(scan_id, commit_sha).collect(SBOM)
        ss.write_batch(driver, batch)

        # round-trip every written NODE by its NODE KEY (the write actually landed)
        for n in batch["nodes"]:
            key = {k: n.props[k] for k in ss.node_key(n.label)}
            assert ss.read_node(driver, n.label, key) is not None, \
                f"{n.label} {key} did not round-trip"

        # round-trip the EXPORTS_MODULE EDGE by path — the store MATCHes both endpoints,
        # so a missing endpoint silently drops the edge; verify it actually landed.
        with driver.session(database=SYSTEM_DB) as s:
            row = s.run(
                "MATCH (d:Dependency {scan_id:$sid, purl:$purl})"
                "-[r:EXPORTS_MODULE]->(m:CpgModule {scan_id:$sid, import_name:$im}) "
                "RETURN count(r) AS v, collect(DISTINCT r.provenance) AS prov",
                sid=scan_id, purl=GOLD_PURL, im=GOLD_MODULE).single()
        assert row["v"] > 0, (
            f"EXPORTS_MODULE bridge did not land in {scan_id!r} — endpoint missing, edge dropped "
            "(Doc 4 §3); the bridge would dangle and the flagship join return zero rows")

        deps = ss.count_nodes(driver, "Dependency", scan_id)
        print(f"  scan_id={scan_id!r:<14} commit={commit_sha!r:<16} "
              f"Dependency={deps} EXPORTS_MODULE={row['v']} provenance={row['prov']}")
finally:
    driver.close()
print("done: Dependency + EXPORTS_MODULE bridge written + round-tripped (node AND edge) as collector_user")
PY
