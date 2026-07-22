"""Doc 4 companion — persist a correlated SCAN GRAPH (``driver.GraphHandle``) into sentry-system.

``driver.scan`` computes Findings in memory and returns the correlated ``GraphHandle``; this
module is the ONLY glue that lands that graph in the live system graph, so a scan is durably
QUERYABLE — the vuln taint path (source ─FLOWS_TO*→ sink) becomes a Cypher query over
sentry-system, not just an ephemeral in-memory Finding.

It adds NO write logic and NO judgement. It converts the graph's L5 view-dicts
(``{"label","props"}`` / ``{"type","from_key",…}``) back into the ``framework`` Node/Edge
records the store layer already consumes, then hands them to the CERTIFIED
``system_store.write_batch`` — idempotent MERGE-on-NODE-KEY, scan_id-partitioned, nodes before
edges. Every fact written was already validated by the collector that emitted it (I2); the DB
existence/NODE-KEY constraints are the write-time backstop.

THE WALL (write side): the caller passes a ``collector_role``-authenticated driver
(collector_user — WRITE on sentry-system ONLY, Doc 3 §7). This module holds no admin
credentials and has no path to a verdict/canon/version store; it cannot widen the Wall. The
graph it persists is inert FACT (what the code IS), never a verdict (what it MEANS).
"""
from __future__ import annotations

import json
import os

import framework
import system_store

# The verdicts wired into the live scan today (secret_reachable, reachable_dangerous_sink,
# reachable_tainted_sink) join ONLY sentry-system — they pin NO reference Snapshot. The schema
# requires ``Finding.reference_snapshot_id``, so a non-reference Finding carries this documented
# sentinel: an HONEST "no reference snapshot was pinned", never a fabricated snapshot_id (§3/§8).
# A future reference-pinned verdict flowing through here would pass its real snapshot_id instead.
NO_REFERENCE_SNAPSHOT = "unpinned"


def collector_driver_from_env():
    """Open a ``collector_role`` Neo4j driver from env (``NEO4J_URI`` / ``COLLECTOR_USER`` /
    ``COLLECTOR_PASSWORD``, with dev defaults matching infra/init), or return ``None`` if the
    ``neo4j`` package isn't installed OR the backend isn't reachable.

    This is what makes persistence ADDITIVE (approach A): a scan persists when the backend is UP
    and silently skips when it is parked — the in-memory verdict path never depends on it, so a
    scan still runs with zero infra. The identity is ``collector_user`` (WRITE on sentry-system
    only, Doc 3 §7) — never admin, never the narrator."""
    try:
        from neo4j import GraphDatabase
    except Exception:
        return None
    uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
    user = os.environ.get("COLLECTOR_USER", "collector_user")
    password = os.environ.get("COLLECTOR_PASSWORD", "collector_pw_changeme")
    try:
        drv = GraphDatabase.driver(uri, auth=(user, password))
        drv.verify_connectivity()
        return drv
    except Exception:
        return None


def graph_to_batch(graph) -> dict:
    """Convert a ``driver.GraphHandle`` (L5 view dicts) into a ``framework`` batch
    (``{"nodes": [Node], "edges": [Edge]}``) that ``system_store.write_batch`` consumes.

    Pure and deterministic — a straight relabel of the same facts (no validation re-run: the
    collectors already validated at emit time, I2; the DB constraints backstop the write).

    Deduplicated by NODE KEY / edge endpoints, LAST-write-wins — which is EXACTLY what
    ``write_batch``'s MERGE-on-NODE-KEY does (the view can carry the same node many times, e.g.
    a CpgParameter referenced repeatedly). Deduping here just avoids redundant MERGE round-trips
    and makes the returned summary report what actually LANDS in the DB, nothing more."""
    nodes: dict = {}
    for n in graph.nodes:
        lbl = n["label"]
        key = (lbl, tuple(n["props"].get(k) for k in system_store.node_key(lbl)))
        nodes[key] = framework.Node(label=lbl, props=dict(n["props"]))     # last-write-wins == MERGE
    edges: dict = {}
    for e in graph.edges:
        key = (e["type"], tuple(sorted(e["from_key"].items())), tuple(sorted(e["to_key"].items())))
        edges[key] = framework.Edge(
            rtype=e["type"],
            from_label=e["from_label"], from_key=dict(e["from_key"]),
            to_label=e["to_label"], to_key=dict(e["to_key"]),
            props=dict(e.get("props", {})),
        )
    return {"nodes": list(nodes.values()), "edges": list(edges.values())}


def persist_graph(driver, graph, database: str = system_store.SYSTEM_DB) -> dict:
    """Persist a correlated scan graph to sentry-system through a ``collector_role`` ``driver``.

    Idempotent (``write_batch`` MERGEs on NODE KEY, so a re-scan MERGEs and never duplicates).
    Returns a small summary ``{"nodes", "edges", "database"}`` for the caller/scan log — the
    verdict is untouched; this only makes the graph the verdict read durably queryable."""
    batch = graph_to_batch(graph)
    system_store.write_batch(driver, batch, database=database)
    return {"nodes": len(batch["nodes"]), "edges": len(batch["edges"]), "database": database}


def _finding_uid(finding, reference_snapshot_id: str) -> str:
    """Deterministic ``Finding`` uid (Doc 2 §5.3), stable across re-scans so persistence is
    idempotent — the NODE KEY is (scan_id, uid), so the SAME finding always MERGEs onto the SAME
    node and two DISTINCT findings never collide. Mirrors the flagship verdict's ``finding_uid``:
    ``synthesize_uid`` over a FINDING namespace + the identity-bearing content — finding_type, the
    verdict query version, the pinned snapshot, and the evidence the verdict was computed over.
    Evidence is canonicalized (``sort_keys``, ``default=str``) so heterogeneous shapes (tuples for
    taint/sink evidence, dicts for secret/config) hash deterministically. Never random (a random id
    would duplicate the Finding on every re-scan and destroy the version store's delta logic)."""
    evidence = json.dumps(finding.evidence, sort_keys=True, default=str)
    code = f"{finding.finding_type}|{finding.verdict_query_version}|{reference_snapshot_id}|{evidence}"
    return framework.synthesize_uid(finding.scan_id, "FINDING", finding.finding_type, 0, 0, code)


def finding_to_node(finding, commit_sha: str,
                    reference_snapshot_id: str = NO_REFERENCE_SNAPSHOT) -> framework.Node:
    """Map one in-memory verdict ``Finding`` -> a schema ``Finding`` ``framework.Node`` carrying the
    full NODE KEY + partition + provenance the schema requires. The driver authors NO field by
    judgement: ``finding_type`` / ``verdict_query_version`` / ``confidence`` / ``provenance`` are the
    verdict module's OWN output (§3, the immutable verdict crossing the Wall). The three props the
    in-memory Finding lacks are DERIVED deterministically, never decided: ``uid`` (Doc 2 §5.3),
    ``commit_sha`` (the scan's, threaded in), ``reference_snapshot_id`` (the non-reference sentinel).
    Idempotent by NODE KEY, so re-persisting the same scan never duplicates."""
    return framework.Node(label="Finding", props={
        "scan_id": finding.scan_id,
        "uid": _finding_uid(finding, reference_snapshot_id),
        "commit_sha": commit_sha,
        "finding_type": finding.finding_type,
        "verdict_query_version": finding.verdict_query_version,
        "reference_snapshot_id": reference_snapshot_id,
        "confidence": finding.confidence,
        "provenance": finding.provenance,
    })


def persist_findings(driver, findings, commit_sha: str,
                     reference_snapshot_id: str = NO_REFERENCE_SNAPSHOT,
                     database: str = system_store.SYSTEM_DB) -> dict:
    """Persist verdict ``Finding``s as first-class schema ``Finding`` nodes in sentry-system, through
    a ``collector_role`` ``driver`` (AS collector_user). The missing half of scan persistence: today
    the correlated GRAPH persists (``persist_graph``) but the Findings computed over it do NOT, so a
    scan's conclusions are not durably Cypher-queryable. Reuses the CERTIFIED
    ``system_store.write_batch`` (idempotent MERGE-on-NODE-KEY (scan_id, uid) — a re-persist MERGEs,
    never duplicates), nodes only — the Finding->evidence EDGE is a §2 schema decision (no
    Finding->CpgCall relationship exists), OUT OF SCOPE. Returns ``{"findings", "database"}``.

    THE WALL: a persisted ``Finding`` is the immutable verdict crossing outward (§0). This module
    writes the FACT the verdict already computed — it re-decides nothing, adds no judgement, and
    holds no admin credential nor any path to a verdict/canon/version store; it cannot widen the
    Wall. Every value written is the verdict's own output or a deterministic derivation of it."""
    nodes = [finding_to_node(f, commit_sha, reference_snapshot_id) for f in findings]
    system_store.write_batch(driver, {"nodes": nodes, "edges": []}, database=database)
    return {"findings": len(nodes), "database": database}
