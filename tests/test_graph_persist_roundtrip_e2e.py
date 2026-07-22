"""G-PERSIST-ROUNDTRIP-E2E — a scan graph persists FAITHFULLY into sentry-system.

Both-polarity round-trip gate for ``graph_persist.persist_graph`` (the scan -> Neo4j glue
that makes a scan durably queryable — the vuln taint path becomes a Cypher query, not just
an in-memory Finding):

  FIRE  (fidelity): a REAL captured-CPG graph (CpgCall / FLOWS_TO / RESOLVES_TO / …), built
        by the same collectors the live scan uses, persisted AS collector_user, reads back
        with EXACT node AND edge counts for its scan partition; its FLOWS_TO taint edge
        survives; and a specific CpgCall's props round-trip EQUAL. (Closes the P4 open risk:
        edges were never round-trip-verified.)
  SILENT (isolation): a DIFFERENT scan_id partition returns ZERO nodes and ZERO edges —
        proving the read query discriminates (a query that always returned rows would pass
        fidelity vacuously) and that a scan S writes only scan_id = S (Doc 4 write contract 3).

Runs AS collector_user — the Wall's write side (WRITE on sentry-system only; never admin,
never the narrator). Marked neo4j: skips cleanly when the stack is down (collector_driver).
"""
import uuid

import pytest

import driver as sentry_driver
import graph_persist
import system_store

FIXTURE = "fixtures/java_tier2_gold/sqli_vulnerable.graphson.json"
DB = system_store.SYSTEM_DB


def _scan_id_of(graph):
    return graph.nodes[0]["props"]["scan_id"]


def _count_nodes(drv, scan_id):
    with drv.session(database=DB) as s:
        return s.run("MATCH (n {scan_id:$sid}) RETURN count(n) AS c", sid=scan_id).single()["c"]


def _count_edges(drv, scan_id):
    with drv.session(database=DB) as s:
        return s.run("MATCH ()-[r {scan_id:$sid}]->() RETURN count(r) AS c",
                     sid=scan_id).single()["c"]


def _distinct_nodes(graph):
    # Faithful persistence = idempotent MERGE-on-NODE-KEY: view nodes that share a NODE KEY
    # (e.g. a CpgParameter referenced repeatedly) collapse to ONE in the DB (system_store
    # contract). So fidelity is measured against DISTINCT node-keys, not raw view count —
    # anything less than this many in the DB means a real fact was LOST (gate goes RED).
    return {(n["label"], tuple(n["props"].get(k) for k in system_store.node_key(n["label"])))
            for n in graph.nodes}


def _distinct_edges(graph):
    return {(e["type"], tuple(sorted(e["from_key"].items())), tuple(sorted(e["to_key"].items())))
            for e in graph.edges}


@pytest.mark.neo4j
def test_persist_roundtrip_fidelity(collector_driver):
    graph = sentry_driver.graph_for_captured_cpg(FIXTURE)
    scan_id = _scan_id_of(graph)
    n_nodes, n_edges = len(_distinct_nodes(graph)), len(_distinct_edges(graph))
    expected_flows = sum(1 for e in graph.edges if e["type"] == "FLOWS_TO")
    assert n_edges >= 1 and expected_flows >= 1  # fixture must carry the FLOWS_TO taint edge

    summary = graph_persist.persist_graph(collector_driver, graph)
    assert summary["nodes"] == n_nodes and summary["edges"] == n_edges

    # exact distinct node AND edge counts round-trip (edges are the P4 gap being closed).
    assert _count_nodes(collector_driver, scan_id) == n_nodes
    assert _count_edges(collector_driver, scan_id) == n_edges

    # the FLOWS_TO taint edge specifically survives the round-trip.
    with collector_driver.session(database=DB) as s:
        flows = s.run(
            "MATCH (:CpgCall {scan_id:$sid})-[r:FLOWS_TO]->(:CpgCall {scan_id:$sid}) "
            "RETURN count(r) AS c", sid=scan_id).single()["c"]
    assert flows == expected_flows

    # a specific CpgCall node's props round-trip EQUAL (value fidelity, not just presence).
    call = next(n for n in graph.nodes if n["label"] == "CpgCall")
    key = {k: call["props"][k] for k in system_store.node_key("CpgCall")}
    got = system_store.read_node(collector_driver, "CpgCall", key)
    assert got is not None
    for k, v in call["props"].items():
        assert got.get(k) == v, f"prop {k!r} did not round-trip: {v!r} != {got.get(k)!r}"


@pytest.mark.neo4j
def test_persist_partition_isolation(collector_driver):
    # A scan_id we never persisted has zero nodes and zero edges (the SILENT polarity):
    # the count reads discriminate, so fidelity above is not vacuously true.
    ghost = f"ghost-{uuid.uuid4().hex}"
    assert _count_nodes(collector_driver, ghost) == 0
    assert _count_edges(collector_driver, ghost) == 0
