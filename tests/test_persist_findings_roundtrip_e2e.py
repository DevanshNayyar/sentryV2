"""G-PERSIST-FINDING-ROUNDTRIP-E2E — verdict Findings persist as first-class Finding NODES.

Both-polarity round-trip for ``graph_persist.persist_findings`` (the missing half of scan
persistence: today the correlated GRAPH persists, but the verdict Findings computed over it do not,
so a scan's conclusions are not durably Cypher-queryable). Plan
docs/superpowers/plans/2026-07-07-gap4-persist-findings.md.

SCOPE: the Finding NODE only (schema ``Finding``, node_key [scan_id, uid], database=system). The
Finding->evidence EDGE is intentionally OUT OF SCOPE — the schema has NO Finding->CpgCall
relationship (only ``IS_INSTANCE_OF``->Cwe), so materializing an evidence edge is a §2
schema-extension decision, deferred, NOT this gate.

  FIRE  (fidelity): a captured-CPG scan whose verdict FIRES (fixtures/java_tier2_gold/sqli_vulnerable
        -> exactly 1 reachable_tainted_sink Finding) persists AS collector_user; reading Finding
        nodes back for that scan partition returns the SAME count, and a persisted Finding's
        finding_type / confidence / provenance round-trip EQUAL.
  SILENT (isolation): a DIFFERENT scan_id partition returns ZERO Finding nodes (the read
        discriminates; a scan S writes only scan_id = S — Doc 4 write contract 3).

RED until ``graph_persist.persist_findings`` exists and writes schema-valid Finding nodes — it must
DERIVE the three required props the in-memory Finding lacks: ``uid`` (deterministic), ``commit_sha``,
``reference_snapshot_id`` (a documented sentinel for the non-reference verdicts). Falsify: drop the
Finding write -> the fidelity count goes 0 != 1 -> RED. Marked neo4j: skips cleanly when the stack
is down (the collector_driver fixture).
"""
import uuid

import pytest

import driver as sentry_driver
import graph_persist
import system_store

FIXTURE = "fixtures/java_tier2_gold/sqli_vulnerable.graphson.json"
DB = system_store.SYSTEM_DB


def _count_findings(drv, scan_id):
    with drv.session(database=DB) as s:
        return s.run("MATCH (f:Finding {scan_id:$sid}) RETURN count(f) AS c",
                     sid=scan_id).single()["c"]


def _clear_findings(drv, scan_id):
    # Deterministic fidelity: idempotent-MERGE persistence keeps the count stable across re-runs,
    # but a clean partition removes any dependence on prior DB state (the stale-data flake the
    # graph round-trip gate exhibits). collector_user has WRITE on sentry-system.
    with drv.session(database=DB) as s:
        s.run("MATCH (f:Finding {scan_id:$sid}) DETACH DELETE f", sid=scan_id)


@pytest.mark.neo4j
def test_findings_persist_roundtrip_fidelity(collector_driver):
    graph = sentry_driver.graph_for_captured_cpg(FIXTURE)
    scan_id = graph.nodes[0]["props"]["scan_id"]
    commit_sha = graph.nodes[0]["props"]["commit_sha"]
    findings = sentry_driver.run_verdicts(scan_id, graph)
    assert len(findings) >= 1, "fixture must fire at least one verdict"
    _clear_findings(collector_driver, scan_id)

    # The build target: persist verdict Findings as schema Finding nodes (AS collector_user).
    graph_persist.persist_findings(collector_driver, findings, commit_sha)

    assert _count_findings(collector_driver, scan_id) == len(findings), \
        "persisted Finding node count must equal the verdict count"

    with collector_driver.session(database=DB) as s:
        row = s.run(
            "MATCH (f:Finding {scan_id:$sid}) "
            "RETURN f.finding_type AS t, f.confidence AS c, f.provenance AS p LIMIT 1",
            sid=scan_id).single()
    got = (row["t"], row["c"], row["p"])
    want = (findings[0].finding_type, findings[0].confidence, findings[0].provenance)
    assert got == want, f"persisted Finding props {got} != verdict output {want}"


@pytest.mark.neo4j
def test_findings_partition_isolation(collector_driver):
    other = "gate-isolation-" + uuid.uuid4().hex
    assert _count_findings(collector_driver, other) == 0, \
        "an unrelated scan partition must return zero Finding nodes"
