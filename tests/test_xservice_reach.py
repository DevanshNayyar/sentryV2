"""G-GRAPH-XSERVICE-REACH — cross-service reachability through the REAL Correlator.

This is the immutable, falsifiable gate for `spine.correlate` (the core of the shared
G-GRAPH-XSERVICE-REACH gate; the cross-service verdict query and the polyglot Python+Go
in-graph fixture that complete it are spine.verdict-xservice / spine.template-fixture).

It drives the code under certification — `collectors/correlate.py::Correlator` — over a
two-service scan and walks the EMITTED edges exactly as the flagship verdict will:

    EntryPoint -ENTERS_AT-> CpgMethod -CONTAINS_CALL-> CpgCall
        -CALLS_ENDPOINT-> Endpoint -ROUTES_TO-> CpgMethod -CONTAINS_CALL-> ... -> yaml.load

Immutability (CLAUDE.md §1.5, Doc 12): the reachability walk, the sink identity, and the
both-polarity expectations live HERE in tests/ — a directory the builder/debugger may not
edit. The base two-service graph is built through framework.py by
collectors/correlate_fixture.build_correlated, but the OUTCOME this gate pins (FIRE on a
matching channel, SILENT on a mismatch, exactly one/zero CALLS_ENDPOINT edges, ROUTES_TO
proven, CALLS_ENDPOINT inferred, containment present/absent) is asserted here, so tampering
with either the correlator OR the fixture to force green turns this RED.

Both polarities are required (§1.4). The ONLY difference between the two runs is the
channel web's outbound call recovers: "POST /charge" (== billing's endpoint -> FIRE) vs
"POST /refund" (matches nothing -> SILENT). A matcher that always links would pass FIRE and
FAIL SILENT; a matcher that never links would pass SILENT and FAIL FIRE. Runs without a DB.
"""
from __future__ import annotations

import os

import pytest

import correlate
from correlate import Correlator, containment_provenance, routes_to_provenance
import correlate_fixture as cf
import framework as fw
import reachable_vulnerable_dependency as rvd

SYSTEM_DB = os.environ.get("SENTRY_SYSTEM_DB", "sentry-system")

# The gold-case cross-service sink, held here immutable to the builder: a reached
# CpgMethod whose short name is `load` resolved in module `yaml`.
_SINK_MODULE = "yaml"
_SINK_FUNCTION = "load"
SCAN, COMMIT = "xsvc-reach", "cafef00d"


def _reaches_sink(edges: list) -> tuple[bool, str | None]:
    """Immutable reachability walk (the gate's discrimination). Steps through the
    correlator's CALLS_ENDPOINT -> ROUTES_TO to cross the service boundary; returns
    (fired, sink_fullname). Sink = a reached CpgMethod short-named _SINK_FUNCTION in
    module _SINK_MODULE."""
    enters: set = set()
    contains: dict = {}
    resolves: dict = {}
    calls_ep: dict = {}
    routes: dict = {}
    for e in edges:
        if e.rtype == "ENTERS_AT":
            enters.add(e.to_key["full_name"])
        elif e.rtype == "CONTAINS_CALL":
            contains.setdefault(e.from_key["full_name"], []).append(e.to_key["uid"])
        elif e.rtype == "RESOLVES_TO":
            resolves[e.from_key["uid"]] = e.to_key["full_name"]
        elif e.rtype == "CALLS_ENDPOINT":
            calls_ep.setdefault(e.from_key["uid"], []).append(e.to_key["uid"])
        elif e.rtype == "ROUTES_TO":
            routes.setdefault(e.from_key["uid"], []).append(e.to_key["full_name"])
    seen: set = set()
    stack = list(enters)
    while stack:
        m = stack.pop()
        if m in seen:
            continue
        seen.add(m)
        if m.rsplit(".", 1)[-1] == _SINK_FUNCTION and _SINK_MODULE in m:
            return True, m
        for uid in contains.get(m, []):
            callee = resolves.get(uid)
            if callee:
                stack.append(callee)
            for ep_uid in calls_ep.get(uid, []):
                for handler in routes.get(ep_uid, []):
                    stack.append(handler)
    return False, None


def _built(polarity: str) -> dict:
    return cf.build_correlated(SCAN, COMMIT, polarity)


# ===========================================================================
# Headline: cross-service reachability, both polarities through the real correlator.
# ===========================================================================
def test_fire_reaches_sink_across_services():
    """Known-bad: matching channel -> exactly one CALLS_ENDPOINT -> the walk crosses into
    billing and reaches yaml.load."""
    built = _built("fire")
    assert built["counts"].get("CALLS_ENDPOINT", 0) == 1, \
        "a matching channel must draw exactly one CALLS_ENDPOINT edge"
    fired, sink = _reaches_sink(built["batch"]["edges"])
    assert fired, "known-bad must FIRE: the correlator failed to stitch the cross-service path"
    assert sink is not None and sink.rsplit(".", 1)[-1] == _SINK_FUNCTION and _SINK_MODULE in sink


def test_silent_stays_silent_on_channel_mismatch():
    """Known-safe: a non-matching channel -> ZERO CALLS_ENDPOINT -> the boundary cannot be
    crossed -> the sink is unreachable. This is the over-linking guard."""
    built = _built("silent")
    assert built["counts"].get("CALLS_ENDPOINT", 0) == 0, \
        "a non-matching channel must draw NO CALLS_ENDPOINT edge (over-linking)"
    fired, sink = _reaches_sink(built["batch"]["edges"])
    assert not fired, f"known-safe must stay SILENT, but reached sink {sink!r}"


def test_both_polarities_required():
    """Both sides together — a positive-only pass is a fail (§1.4)."""
    fire_fired, _ = _reaches_sink(_built("fire")["batch"]["edges"])
    silent_fired, _ = _reaches_sink(_built("silent")["batch"]["edges"])
    assert fire_fired and not silent_fired, (
        "cross-service discrimination lost: "
        f"fire_fired={fire_fired} silent_fired={silent_fired}")


# ===========================================================================
# ROUTES_TO — bound iff the endpoint has a handler; proven iff static, else inferred.
# (Load-bearing: without it the FIRE walk cannot continue into billing.)
# ===========================================================================
def test_routes_to_both_polarity_provenance():
    assert routes_to_provenance(True) == "proven"
    assert routes_to_provenance(False) == "inferred"
    corr = Correlator(SCAN, COMMIT)
    corr.correlate_routes([
        {"uid": "ep-static", "handler_full_name": "b.charge", "static_binding": True},
        {"uid": "ep-dyn", "handler_full_name": "b.dispatch", "static_binding": False},
    ])
    by_ep = {e.from_key["uid"]: e.props["provenance"] for e in corr.edges if e.rtype == "ROUTES_TO"}
    assert by_ep == {"ep-static": "proven", "ep-dyn": "inferred"}, \
        "ROUTES_TO provenance must be a fixed function of the static-binding fact"


# ===========================================================================
# CALLS_ENDPOINT — always inferred in v2 (the weakest-edge cap seed). The framework
# boundary rejects a 'declared' cross-service edge dressed up as a strong link.
# ===========================================================================
def test_calls_endpoint_is_inferred_in_v2():
    assert correlate.CALLS_ENDPOINT_PROVENANCE == "inferred"
    built = _built("fire")
    ce = [e for e in built["corr_edges"] if e.rtype == "CALLS_ENDPOINT"]
    assert ce and all(e.props["provenance"] == "inferred" for e in ce), \
        "every CALLS_ENDPOINT the correlator draws must be inferred (heuristic channel match)"


def test_calls_endpoint_edge_shape_rejects_declared():
    """The schema cap at the framework boundary: CALLS_ENDPOINT.provenance_allowed excludes
    'declared', so a channel-id match can never be minted as a strong (declared) link."""
    coll = fw.Collector(SCAN, COMMIT)
    with pytest.raises(fw.SchemaConformanceError):
        coll.emit_edge("CALLS_ENDPOINT",
                       "CpgCall", {"scan_id": SCAN, "uid": "c1"},
                       "Endpoint", {"scan_id": SCAN, "uid": "e1"},
                       {"channel_id": "POST /charge", "provenance": "declared"})


# ===========================================================================
# Containment — a file UNDER a service root is attributed (present); a file under NO
# root gets NO FILE_IN_SERVICE (absent). Every service maps to its image.
# ===========================================================================
def test_containment_provenance_rule():
    assert containment_provenance(True) == "declared"
    assert containment_provenance(False) == "inferred"


def test_file_in_service_both_polarity_present_and_absent():
    built = _built("fire")
    fis = {e.from_key["uid"] for e in built["corr_edges"] if e.rtype == "FILE_IN_SERVICE"}
    web_file = cf._uid(SCAN, "FILE", "services/web/app.py")
    billing_file = cf._uid(SCAN, "FILE", "services/billing/app.py")
    orphan_file = cf._uid(SCAN, "FILE", "libs/util.py")
    assert web_file in fis and billing_file in fis, "files under a service root must be attributed"
    assert orphan_file not in fis, \
        "a file under NO service root must get NO FILE_IN_SERVICE edge (honest absence)"
    assert built["counts"].get("FILE_IN_SERVICE") == 2


def test_service_in_image_maps_each_service():
    built = _built("fire")
    sii = {(e.from_key["service_id"], e.to_key["uid"]) for e in built["corr_edges"]
           if e.rtype == "SERVICE_IN_IMAGE"}
    assert (cf.SERVICE_WEB, cf._uid(SCAN, "IMAGE", "registry/web")) in sii
    assert (cf.SERVICE_BILLING, cf._uid(SCAN, "IMAGE", "registry/billing")) in sii
    assert built["counts"].get("SERVICE_IN_IMAGE") == 2


def test_file_in_service_never_crosses_a_sibling_root_boundary():
    """The _under() path-boundary guard: 'services/web' owns 'services/web/app.py' but must
    NOT claim a sibling like 'services/webhooks/x.py' by raw prefix."""
    corr = Correlator(SCAN, COMMIT)
    corr.correlate_containment(
        services=[{"service_id": "svc-web", "root_path": "services/web"}],
        images=[],
        files=[{"uid": "f-own", "file_path": "services/web/app.py"},
               {"uid": "f-sibling", "file_path": "services/webhooks/x.py"}])
    owned = {e.from_key["uid"] for e in corr.edges if e.rtype == "FILE_IN_SERVICE"}
    assert owned == {"f-own"}, "root_path match must respect the path boundary, not a substring"


# ===========================================================================
# Weakest-edge cap seed: the FIRE cross-service path's weakest edge is the inferred
# CALLS_ENDPOINT, so any Finding built on it is capped below strict (INV-XSERVICE-CAP).
# Reuses the REAL verdict cap logic — never re-derived.
# ===========================================================================
def test_cross_service_path_weakest_edge_is_inferred():
    built = _built("fire")
    # provenances along the reaching path, INCLUDING the correlator's two edges.
    edges = built["batch"]["edges"]
    on_path = [e.props["provenance"] for e in edges
               if e.rtype in ("ENTERS_AT", "CONTAINS_CALL", "RESOLVES_TO",
                              "CALLS_ENDPOINT", "ROUTES_TO")]
    assert "inferred" in on_path, "the CALLS_ENDPOINT edge must contribute an inferred link"
    weakest = rvd._min_provenance(on_path)
    assert weakest == "inferred", \
        "a cross-service path's weakest edge is the inferred CALLS_ENDPOINT"
    confidence = "strict" if weakest == "proven" else "provisional"
    assert confidence != "strict", \
        "a cross-service finding can never be strict (weakest-edge cap crosses the boundary)"


# ===========================================================================
# In-graph twin — the same reachability as a Cypher walk over a populated graph. SKIPS
# until the polyglot multi-service fixture writes CALLS_ENDPOINT + ROUTES_TO
# (spine.template-fixture); the full in-graph both-polarity proof is that unit's job.
# ===========================================================================
@pytest.mark.neo4j
def test_xservice_reach_graph_walk_crosses_boundary(neo4j_driver):
    """When cross-service edges exist, the EntryPoint -> ... -> CALLS_ENDPOINT -> Endpoint
    -> ROUTES_TO -> CpgMethod walk is traversable (non-vacuous). Deferred until a
    multi-service fixture lands; the FIRE/SILENT in-graph split is spine.template-fixture."""
    with neo4j_driver.session(database=SYSTEM_DB) as s:
        present = s.run("MATCH ()-[ce:CALLS_ENDPOINT]->() RETURN count(ce) AS v").single()["v"]
        if present == 0:
            pytest.skip("no CALLS_ENDPOINT edges yet — deferred to spine.template-fixture "
                        "(Doc 21 §8.5); cross-service reachability would be vacuous")
        crossing = s.run(
            "MATCH (:CpgCall)-[ce:CALLS_ENDPOINT]->(ep:Endpoint)-[:ROUTES_TO]->(:CpgMethod) "
            "WHERE ce.provenance = 'inferred' RETURN count(*) AS v").single()["v"]
    assert crossing > 0, "a CALLS_ENDPOINT edge exists but no traversable boundary crossing"


# ===========================================================================
# spine.verdict-xservice (UNIT 6) — the cross-service VERDICT QUERY (the DECIDER,
# above the Wall). These cases drive the REAL query
# `verdict/xservice_reachable_vulnerable_dependency.py`, which does NOT exist until
# spine.verdict-xservice is built — so they FAIL (RED) until then, which is the
# gate-first contract. The import is lazy (inside the tests), so this file still
# COLLECTS and the unit-5/correlator cases above stay green in the meantime.
#
# What the verdict query must satisfy (the immutable contract):
#   decide(edges, sink_module, sink_function, vulnerable=True) -> a result with
#     .fired (bool), .confidence ('strict'|'provisional'|None), .provenance, .sink_fqn
#   - FIRE   : reachable across the service boundary AND vulnerable -> fired, and the
#              confidence is CAPPED to 'provisional' (never 'strict'), because the
#              cross-service path's weakest edge is the inferred CALLS_ENDPOINT
#              (INV-XSERVICE-CAP; reuse the real weakest-edge cap, do not re-derive).
#   - SILENT : channel mismatch (no CALLS_ENDPOINT, boundary uncrossable) -> not fired.
#   - SILENT : reachable but NOT vulnerable -> not fired (the REACHABLE ∧ VULNERABLE
#              conjunction, mirroring verdict/reachable_vulnerable_dependency.py).
# Falsifiable: a query that fails to cross the boundary fails FIRE; one that mis-caps
# a cross-service path to 'strict' fails the cap; one that ignores vulnerability fails
# the not-vulnerable case. Both polarities required (CLAUDE.md §1.4).
# ===========================================================================
def _load_xverdict():
    """Lazy import of the cross-service verdict query (built by spine.verdict-xservice).
    Kept inside the tests so this gate file collects — and the unit-5 cases stay
    green — before the module exists; the cases below just go RED until it does."""
    import xservice_reachable_vulnerable_dependency as xv  # noqa: E402
    return xv


def test_xverdict_fires_across_services_and_caps_provisional():
    xv = _load_xverdict()
    r = xv.decide(_built("fire")["batch"]["edges"], _SINK_MODULE, _SINK_FUNCTION,
                  vulnerable=True)
    assert r.fired, "known-bad must FIRE: cross-service reachable vulnerable dependency"
    assert r.confidence == "provisional", (
        "a cross-service finding is capped below strict — weakest edge is the "
        f"inferred CALLS_ENDPOINT (got {r.confidence!r})")
    assert r.confidence != "strict"


def test_xverdict_silent_on_channel_mismatch():
    xv = _load_xverdict()
    r = xv.decide(_built("silent")["batch"]["edges"], _SINK_MODULE, _SINK_FUNCTION,
                  vulnerable=True)
    assert not r.fired, "known-safe must stay SILENT (sink unreachable across the boundary)"


def test_xverdict_silent_when_not_vulnerable():
    xv = _load_xverdict()
    r = xv.decide(_built("fire")["batch"]["edges"], _SINK_MODULE, _SINK_FUNCTION,
                  vulnerable=False)
    assert not r.fired, "reachable-but-not-vulnerable must stay SILENT (REACHABLE ∧ VULNERABLE)"


def test_xverdict_both_polarities_required():
    xv = _load_xverdict()
    fire = xv.decide(_built("fire")["batch"]["edges"], _SINK_MODULE, _SINK_FUNCTION, vulnerable=True)
    silent = xv.decide(_built("silent")["batch"]["edges"], _SINK_MODULE, _SINK_FUNCTION, vulnerable=True)
    assert fire.fired and not silent.fired, (
        "cross-service verdict discrimination lost: "
        f"fire={fire.fired} silent={silent.fired}")


# ===========================================================================
# spine.template-fixture (UNIT 7) — THE proving slice: a Python<->Go 2-service fixture.
# Reuses the verified unit-6 decide() over the fixture's emitted edges, so the always-on
# no-db gate objectively certifies BOTH polarities ACROSS A LANGUAGE boundary; a read-only
# neo4j-marked twin confirms the crossing is traversable in-graph once populated. RED until
# spine.template-fixture builds the fixture (lazy import keeps units 5/6 green meanwhile).
#
# Contract (built by spine.template-fixture — all NON-protected paths):
#   collectors/template_fixture.py exposes:
#     build(polarity)      -> {"batch": {"edges": [...]}, ...}  a 2-service scan built through
#                             framework.py with the REAL Correlator run over it. polarity
#                             'fire'  = the outbound call's channel matches the endpoint and
#                                       the handler reaches yaml.load ACROSS the boundary;
#                             'silent'= patched (safe sink) or unlinked (channel mismatch).
#     service_languages()  -> set[str]  primary_language of the two services; MUST include
#                             BOTH 'python' and 'go' (this is what makes it the polyglot slice).
#     FIRE_SCAN            -> str        scan_id the populate script writes for the twin.
#     populate(driver)     -> None       (script/CLI) write the FIRE 2-service scan incl. the
#                             correlator's CALLS_ENDPOINT/ROUTES_TO crossing to sentry-system.
# ===========================================================================
def _load_template_fixture():
    import template_fixture as tf  # built by spine.template-fixture (Python+Go 2-service)
    return tf


def test_polyglot_fire_reaches_vuln_dep_across_language_boundary():
    tf, xv = _load_template_fixture(), _load_xverdict()
    r = xv.decide(tf.build("fire")["batch"]["edges"], _SINK_MODULE, _SINK_FUNCTION, vulnerable=True)
    assert r.fired, "polyglot known-bad must FIRE across the Python<->Go boundary"
    assert r.confidence == "provisional", "cross-service finding stays capped below strict"


def test_polyglot_silent_on_patched_or_unlinked():
    tf, xv = _load_template_fixture(), _load_xverdict()
    r = xv.decide(tf.build("silent")["batch"]["edges"], _SINK_MODULE, _SINK_FUNCTION, vulnerable=True)
    assert not r.fired, "polyglot known-safe (patched/unlinked) must stay SILENT"


def test_polyglot_both_polarities_and_crosses_python_go():
    tf, xv = _load_template_fixture(), _load_xverdict()
    fire = xv.decide(tf.build("fire")["batch"]["edges"], _SINK_MODULE, _SINK_FUNCTION, vulnerable=True)
    silent = xv.decide(tf.build("silent")["batch"]["edges"], _SINK_MODULE, _SINK_FUNCTION, vulnerable=True)
    assert fire.fired and not silent.fired, (
        f"polyglot discrimination lost: fire={fire.fired} silent={silent.fired}")
    langs = set(tf.service_languages())
    assert {"python", "go"} <= langs, (
        f"THE proving slice must cross a Python<->Go boundary; got languages {langs}")


@pytest.mark.neo4j
def test_polyglot_fixture_crossing_is_in_graph(neo4j_driver):
    """Defense-in-depth twin: once the fixture's populate script has run, FIRE_SCAN's
    cross-service crossing is traversable in-graph (non-vacuous). READ-ONLY; SKIPS until
    populated (the no-db cases above are the always-on fleet-objective proof)."""
    tf = _load_template_fixture()
    with neo4j_driver.session(database=SYSTEM_DB) as s:
        crossing = s.run(
            "MATCH (:CpgCall {scan_id:$sc})-[ce:CALLS_ENDPOINT]->(:Endpoint)"
            "-[:ROUTES_TO]->(:CpgMethod) WHERE ce.provenance='inferred' "
            "RETURN count(*) AS v", sc=tf.FIRE_SCAN).single()["v"]
    if crossing == 0:
        pytest.skip("FIRE_SCAN not populated yet — run template_fixture's populate script")
    assert crossing > 0
