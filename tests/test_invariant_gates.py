"""Doc 21 §8.4 universal-collector invariant gates — the four seam invariants land
here with a RUNNABLE both-polarity proof (CLAUDE.md §1.4). One side alone proves
nothing, so each invariant carries a known-bad that must FIRE and a known-safe that
must stay SILENT.

Two proof layers, per the schema draft.5 change_log:
  * NO-DB (runs everywhere, the gate): the new shapes ACCEPT a conformant record and
    REJECT a non-conformant one through collectors/framework.py (SchemaConformanceError),
    and the cross-service matcher / weakest-edge cap are exercised over no-db analogues
    of the correlator / verdict — exactly as tests/test_collectors.py::_reaches_sink is
    the in-memory analogue of the in-graph G-GRAPH-REACH.
  * IN-GRAPH (neo4j-marked, SKIPS until the dispatch layer + a polyglot multi-service
    fixture exist — spine.correlate / spine.verdict-xservice / spine.template-fixture):
    the same invariant as a Cypher sweep over a populated graph. These skip cleanly so
    the runnable subset is never turned red by missing infra (Doc 12 §2.2).

THE WALL (CLAUDE.md §0): every record here is a below-the-Wall FACT emitted via
collectors/framework.py; no test writes a Finding or decides a verdict. The
weakest-edge cap logic is REUSED from the real verdict module, never re-derived.
"""
import os

import pytest

import framework as fw
import reachable_vulnerable_dependency as rvd

SCAN, COMMIT = "xsvc-scan", "abc123"
SYSTEM_DB = os.environ.get("SENTRY_SYSTEM_DB", "sentry-system")


# ---------------------------------------------------------------------------
# Conformant record templates (framework.py auto-stamps scan_id + commit_sha).
# FIRE cases mutate ONE field of a copy so the polarity difference is isolated.
# ---------------------------------------------------------------------------
def _service():
    return {"service_id": "svc-billing", "name": "billing", "provenance": "declared"}


def _endpoint(channel_id="POST /charge", uid="ep-charge"):
    return {"service_id": "svc-billing", "uid": uid, "kind": "http",
            "channel_id": channel_id, "exposure": "exposed", "provenance": "declared"}


def _cpg_call(uid="call-1"):
    return {"uid": uid, "cpg_type": "CALL", "method_full_name": "requests.post",
            "dispatch": "DYNAMIC_DISPATCH", "provenance": "inferred",
            "code": "requests.post('/charge', json=body)"}


def _observation(provenance="inferred"):
    return {"uid": "obs-1", "kind": "suspected_sink", "provenance": provenance}


# ===========================================================================
# INV-PART-SERVICE — every service-layer node carries service_id.
# ===========================================================================
def test_part_service_both_polarity_through_framework():
    coll = fw.Collector(SCAN, COMMIT)

    # SILENT (known-safe): Service + Endpoint WITH service_id are accepted.
    coll.emit_node("Service", _service())
    coll.emit_node("Endpoint", _endpoint())
    assert {n.label for n in coll.nodes} == {"Service", "Endpoint"}
    assert all(n.props.get("service_id") for n in coll.nodes), \
        "accepted service-layer nodes must carry service_id"

    # FIRE (known-bad): drop service_id -> SchemaConformanceError (it is a required
    # node_key property of both Service and Endpoint).
    for label, base in (("Service", _service()), ("Endpoint", _endpoint())):
        bad = {k: v for k, v in base.items() if k != "service_id"}
        with pytest.raises(fw.SchemaConformanceError):
            fw.Collector(SCAN, COMMIT).emit_node(label, bad)


@pytest.mark.neo4j
def test_part_service_graph_sweep_no_service_layer_node_missing_service_id(neo4j_driver):
    """In-graph twin of INV-PART-SERVICE: no Service/Endpoint node in sentry-system
    lacks service_id. SKIPS until a multi-service fixture writes such nodes (the gold
    pyyaml partitions have none); non-vacuous once they exist."""
    with neo4j_driver.session(database=SYSTEM_DB) as s:
        present = s.run("MATCH (n) WHERE n:Service OR n:Endpoint RETURN count(n) AS v").single()["v"]
        if present == 0:
            pytest.skip("no Service/Endpoint nodes yet — deferred to spine.correlate / "
                        "spine.template-fixture (Doc 21 §8.5); INV-PART-SERVICE would be vacuous")
        violations = s.run(
            "MATCH (n) WHERE (n:Service OR n:Endpoint) AND n.service_id IS NULL "
            "RETURN count(n) AS v").single()["v"]
    assert violations == 0, "service-layer node(s) missing service_id"


# ===========================================================================
# INV-XSERVICE-PROV — channel-id match draws a CALLS_ENDPOINT edge iff channels
# match; the edge is inferred in v2.
# ===========================================================================
def _correlate(coll, outbound_calls, endpoints):
    """No-db analogue of the Doc 21 §7 channel-id matcher (the real one is
    spine.correlate): draw a CALLS_ENDPOINT edge from a CpgCall to an Endpoint iff the
    call's RECOVERED channel_id equals the Endpoint's channel_id, stamping the matched
    channel on the (inferred) edge. `outbound_calls` = [(call_props, recovered_channel)].
    channel_id is NOT a CpgCall property (it is recovered from the call's literal arg),
    so it is a matcher input, never written onto the node (normalize-before-write,
    CLAUDE.md §4). Returns the count of CALLS_ENDPOINT edges emitted."""
    ep_by_channel = {}
    for ep in endpoints:
        ep_by_channel.setdefault(ep["channel_id"], []).append(ep)
    drawn = 0
    for call_props, channel in outbound_calls:
        for ep in ep_by_channel.get(channel, []):
            coll.emit_edge(
                "CALLS_ENDPOINT",
                "CpgCall", {"scan_id": SCAN, "uid": call_props["uid"]},
                "Endpoint", {"scan_id": SCAN, "uid": ep["uid"]},
                {"channel_id": channel, "provenance": "inferred"})
            drawn += 1
    return drawn


def test_xservice_prov_both_polarity_channel_match():
    coll = fw.Collector(SCAN, COMMIT)
    # Conformant endpoint + outbound call nodes first (they too must be schema-legal).
    ep = coll.emit_node("Endpoint", _endpoint(channel_id="POST /charge"))
    match_call = coll.emit_node("CpgCall", _cpg_call(uid="call-match"))
    miss_call = coll.emit_node("CpgCall", _cpg_call(uid="call-miss"))

    # FIRE (known-bad channel present): a call whose recovered channel MATCHES the
    # endpoint draws exactly one CALLS_ENDPOINT edge, accepted as inferred.
    drawn = _correlate(coll, [(match_call, "POST /charge")], [ep])
    assert drawn == 1, "a matching channel_id must draw exactly one CALLS_ENDPOINT edge"
    edges = [e for e in coll.edges if e.rtype == "CALLS_ENDPOINT"]
    assert len(edges) == 1
    assert edges[0].props["channel_id"] == "POST /charge"
    assert edges[0].props["provenance"] == "inferred", \
        "the cross-service edge is inferred in v2 (heuristic channel-id match)"

    # SILENT (known-safe): a call whose channel matches NO endpoint draws no edge.
    coll2 = fw.Collector(SCAN, COMMIT)
    drawn_silent = _correlate(coll2, [(miss_call, "GET /does-not-exist")], [ep])
    assert drawn_silent == 0, "a non-matching channel must draw NO CALLS_ENDPOINT edge"
    assert [e for e in coll2.edges if e.rtype == "CALLS_ENDPOINT"] == []


def test_xservice_prov_edge_shape_rejects_declared_provenance():
    """The v2 inferred-only cap at the framework boundary: CALLS_ENDPOINT's
    provenance_allowed excludes 'declared', so a channel-id match dressed up as a
    'declared' (strong) link is rejected. Complements the match/no-match polarity above
    with the shape rejection that keeps the heuristic honest."""
    coll = fw.Collector(SCAN, COMMIT)
    ep = coll.emit_node("Endpoint", _endpoint())
    call = coll.emit_node("CpgCall", _cpg_call())
    with pytest.raises(fw.SchemaConformanceError):
        coll.emit_edge(
            "CALLS_ENDPOINT",
            "CpgCall", {"scan_id": SCAN, "uid": call["uid"]},
            "Endpoint", {"scan_id": SCAN, "uid": ep["uid"]},
            {"channel_id": "POST /charge", "provenance": "declared"})


@pytest.mark.neo4j
def test_xservice_prov_graph_over_and_under_linking(neo4j_driver):
    """In-graph twin of INV-XSERVICE-PROV: every stored CALLS_ENDPOINT matches its
    Endpoint's channel_id and is inferred (over-linking guard). SKIPS until the
    correlator writes cross-service edges (Doc 21 §8.5)."""
    with neo4j_driver.session(database=SYSTEM_DB) as s:
        present = s.run("MATCH ()-[ce:CALLS_ENDPOINT]->() RETURN count(ce) AS v").single()["v"]
        if present == 0:
            pytest.skip("no CALLS_ENDPOINT edges yet — deferred to spine.correlate "
                        "(Doc 21 §8.5); INV-XSERVICE-PROV would be vacuous")
        violations = s.run(
            "MATCH (:CpgCall)-[ce:CALLS_ENDPOINT]->(ep:Endpoint) "
            "WHERE ce.channel_id <> ep.channel_id OR ce.provenance <> 'inferred' "
            "RETURN count(ce) AS v").single()["v"]
    assert violations == 0, "CALLS_ENDPOINT edge(s) mislinked or not inferred (over-linking)"


# ===========================================================================
# INV-XSERVICE-CAP — any Finding whose evidence path includes a CALLS_ENDPOINT
# edge has confidence != 'strict' (the weakest-edge cap crosses the boundary).
# ===========================================================================
def _confidence(path_provenances):
    """The verdict's deterministic weakest-edge cap (Doc 2 §3), REUSING the real
    verdict logic — never re-derived: strict iff every edge is proven, else provisional.
    This is exactly the rule reachable_vulnerable_dependency.decide applies."""
    weakest = rvd._min_provenance(list(path_provenances))
    return "strict" if weakest == "proven" else "provisional"


def _cap_violation(confidence, path_edges):
    """INV-XSERVICE-CAP predicate: a Finding VIOLATES the cap iff it claims 'strict'
    while its evidence path includes a CALLS_ENDPOINT edge. `path_edges` = [(etype, prov)]."""
    has_xservice = any(etype == "CALLS_ENDPOINT" for etype, _ in path_edges)
    return confidence == "strict" and has_xservice


def test_xservice_cap_both_polarity_weakest_edge():
    # SILENT (legitimately uncapped): an all-proven SAME-service path is 'strict' and,
    # having no cross-service edge, is not a violation.
    same_service = [("ENTERS_AT", "proven"), ("CONTAINS_CALL", "proven"),
                    ("RESOLVES_TO", "proven")]
    assert _confidence(p for _, p in same_service) == "strict"
    assert not _cap_violation("strict", same_service)

    # SOUNDNESS: a path THROUGH the cross-service edge can never COMPUTE 'strict'
    # (CALLS_ENDPOINT is inferred in v2), so the real verdict never mints a violation.
    xservice = [("ENTERS_AT", "proven"), ("CONTAINS_CALL", "proven"),
                ("CALLS_ENDPOINT", "inferred"),      # the v2 heuristic edge
                ("ROUTES_TO", "proven"), ("RESOLVES_TO", "proven")]
    capped = _confidence(p for _, p in xservice)
    assert capped == "provisional" and capped != "strict", \
        "a cross-service path must be capped below strict (weakest edge is inferred)"
    assert not _cap_violation(capped, xservice), \
        "the real cap computation can never produce a strict cross-service finding"

    # FIRE (non-vacuity: the invariant CAN go red): a hand-forged strict cross-service
    # Finding is caught by the cap detector — proves the check discriminates.
    assert _cap_violation("strict", xservice), \
        "a strict finding over a CALLS_ENDPOINT path MUST be flagged as a cap violation"


@pytest.mark.neo4j
def test_xservice_cap_graph_no_strict_finding_over_cross_service_path(neo4j_driver):
    """In-graph twin of INV-XSERVICE-CAP: no persisted Finding is 'strict' while a
    CALLS_ENDPOINT edge exists in its scan partition. SKIPS until spine.verdict-xservice
    materializes a cross-service Finding (Doc 21 §8.5)."""
    with neo4j_driver.session(database=SYSTEM_DB) as s:
        xs = s.run("MATCH ()-[ce:CALLS_ENDPOINT]->() RETURN count(ce) AS v").single()["v"]
        if xs == 0:
            pytest.skip("no cross-service Finding path yet — deferred to "
                        "spine.verdict-xservice (Doc 21 §8.5); INV-XSERVICE-CAP would be vacuous")
        violations = s.run(
            "MATCH (f:Finding) WHERE f.confidence = 'strict' AND EXISTS { "
            "  MATCH ()-[ce:CALLS_ENDPOINT {scan_id: f.scan_id}]->() } "
            "RETURN count(f) AS v").single()["v"]
    assert violations == 0, "a Finding is 'strict' in a partition holding a CALLS_ENDPOINT edge"


# ===========================================================================
# INV-OBS-NOPROVEN — no Observation carries provenance='proven'.
# ===========================================================================
def test_obs_noproven_both_polarity_through_framework():
    # SILENT (known-safe): Observation with a weaker provenance is accepted.
    for prov in ("inferred", "declared", "human"):
        n = fw.Collector(SCAN, COMMIT).emit_node("Observation", _observation(prov))
        assert n["provenance"] == prov

    # FIRE (known-bad): provenance='proven' -> SchemaConformanceError (the escape-hatch
    # never claims proof; Observation.provenance_allowed excludes 'proven').
    with pytest.raises(fw.SchemaConformanceError):
        fw.Collector(SCAN, COMMIT).emit_node("Observation", _observation("proven"))


@pytest.mark.neo4j
def test_obs_noproven_graph_sweep(neo4j_driver):
    """In-graph twin of INV-OBS-NOPROVEN: no Observation node in sentry-system carries
    provenance='proven'. SKIPS until a fixture writes Observation nodes (Doc 21 §8.5).
    Note: the DB provenance-existence constraint + the enum sweep already back this;
    this is the targeted defense-in-depth check the schema invariant names."""
    with neo4j_driver.session(database=SYSTEM_DB) as s:
        present = s.run("MATCH (o:Observation) RETURN count(o) AS v").single()["v"]
        if present == 0:
            pytest.skip("no Observation nodes yet — deferred to the breadth-net / fleet "
                        "collectors (Doc 21 §8.5); INV-OBS-NOPROVEN would be vacuous")
        violations = s.run(
            "MATCH (o:Observation) WHERE o.provenance = 'proven' RETURN count(o) AS v").single()["v"]
    assert violations == 0, "an Observation claims provenance='proven' (escape-hatch must never)"
