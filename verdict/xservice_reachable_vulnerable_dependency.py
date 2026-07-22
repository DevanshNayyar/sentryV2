"""spine.verdict-xservice — the CROSS-SERVICE reachable-vulnerable-dependency verdict.

The flagship `reachable_vulnerable_dependency` proves a vulnerable sink is reachable from
an exposed entry point WITHIN one service. This query is its cross-service twin: it decides
FIRE/SILENT when the reaching path CROSSES A SERVICE BOUNDARY — an outbound client call in
service A whose recovered channel matched an Endpoint in service B (the correlator's
inferred `CALLS_ENDPOINT`), then `ROUTES_TO` B's handler, which reaches the vulnerable sink.

THE WALL (CLAUDE.md §0). This module is the DECIDER, above the Wall. FIRE/SILENT is the
output of a deterministic reachability walk over EMITTED facts — never a model judgement;
confidence/provenance are fixed functions of edge provenance (§0/§3). The only thing it
WRITES is a single `Finding` into `sentry-system` as `verdict_role` (`materialize`, the one
privileged write a composite verdict performs, Doc 2 §8 / INTERFACES I5). If the decision
felt like it needed prose reasoning, it belongs in `decide`, not in you.

THE CONJUNCTION — FIRE iff REACHABLE-ACROSS-THE-BOUNDARY ∧ VULNERABLE:
  REACHABLE-ACROSS-THE-BOUNDARY: an exposed EntryPoint reaches the vulnerable sink
    (`CpgMethod` whose short name == `sink_function` in module `sink_module`) via the
    standard ENTERS_AT / CONTAINS_CALL→RESOLVES_TO walk, where AT LEAST ONE hop crosses a
    service boundary through `CpgCall -CALLS_ENDPOINT-> Endpoint -ROUTES_TO-> CpgMethod`.
    Requiring the crossing is what makes this the *cross-service* verdict (a purely
    same-service path is `reachable_vulnerable_dependency`'s job) — and it is exactly what
    guarantees the cap below can never be `strict`.
  VULNERABLE: the dependency backing that sink module maps to an affected CVE in the pinned
    reference snapshot. That reference join is the flagship's established, gated job
    (`reachable_vulnerable_dependency` / `purl_match`); here it enters `decide` as a
    computed boolean so this unit is not re-deriving the CPE/purl match it does not own.

WEAKEST-EDGE CAP (INV-XSERVICE-CAP; Doc 2 §3, Doc 21 §7). The cross-service edge
`CALLS_ENDPOINT` is ALWAYS `inferred` in v2 (channel-id string match is heuristic —
`collectors/correlate.CALLS_ENDPOINT_PROVENANCE`). Because every boundary-crossing path
MUST traverse that edge, the weakest edge on any cross-service path is `inferred`, so
`confidence` is deterministically capped to `provisional` and can NEVER be `strict`. The
cap is NOT re-derived here: it reuses the flagship's `_min_provenance` + the identical
`strict iff weakest == 'proven'` rule (`reachable_vulnerable_dependency`).

IN-GRAPH TWIN. `decide` is the in-memory shadow of the deterministic verdict query (the
same "in-memory shadow" pattern the correlator fixture uses, collectors/correlate_fixture)
and is what the runnable no-db gate `G-GRAPH-XSERVICE-REACH` certifies both polarities of.
The full FIRE/SILENT proof over a POPULATED graph (a Cypher walk of the same boundary
crossing) is the neo4j-marked twin, which lands with the polyglot multi-service fixture in
`spine.template-fixture` (gate_registry G-GRAPH-XSERVICE-REACH; test_xservice_reach.py
`test_xservice_reach_graph_walk_crosses_boundary`).
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from typing import Optional

# Reuse the flagship verdict primitives — do NOT re-derive the weakest-edge cap or the
# deterministic uid. reachable_vulnerable_dependency already inserts collectors/ + verdict/
# onto sys.path at import; we mirror it so this module is importable bare from the tests
# (pytest.ini pythonpath = . collectors oracle verdict).
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "collectors"))
import reachable_vulnerable_dependency as rvd  # noqa: E402  (reuse _min_provenance + cap rule)
from correlate import CALLS_ENDPOINT_PROVENANCE  # noqa: E402  (the inferred cross-service seed)
from framework import synthesize_uid  # noqa: E402  (Doc 2 §5.3 deterministic uid; never random)

FINDING_TYPE = "xservice_reachable_vulnerable_dependency"
# Version-controlled query id stamped onto every Finding this query produces (schema
# Finding.verdict_query_version). Bump when the query's semantics change.
VERDICT_QUERY_VERSION = "xservice_reachable_vulnerable_dependency/v1"

# Physical names (Doc 3; dash-separated). The one write lands in sentry-system via the
# composite's `live` constituent, exactly as the flagship's materialize does.
SYSTEM_DB = os.environ.get("SENTRY_SYSTEM_DB", "sentry-system")

# The edge kinds that carry provenance ON a reaching path. Kept explicit so the cap is
# computed over the crossing edges the correlator drew, not over incidental edges.
_PATH_EDGE_TYPES = ("ENTERS_AT", "CONTAINS_CALL", "RESOLVES_TO", "CALLS_ENDPOINT", "ROUTES_TO")


# ---------------------------------------------------------------------------
# The two LITERAL query forms Doc 2 §3.2 (LOCKED) requires, named in the verdict hub
# (verdict/registry.py) so the front door drives THIS verdict through the registry, never
# ad hoc (Doc 23 §5.4 Seam B). Each is the graph-backed twin of `decide` below: a reaching
# path from an exposed EntryPoint to the sink that CROSSES a service boundary through the
# inferred `CpgCall -CALLS_ENDPOINT-> Endpoint -ROUTES_TO-> handler` hop (v2 canonical form:
# a single crossing; multi-crossing paths deferred with the polyglot fixture). Both forms
# RETURN the same row shape and differ ONLY in which provenance the reaching path admits.
#   PROVISIONAL — admits inferred edges; the crossing's CALLS_ENDPOINT is always inferred
#                 (collectors/correlate.CALLS_ENDPOINT_PROVENANCE), so a cross-service reach
#                 fires here and is capped to 'provisional' by the weakest edge.
#   STRICT      — zero inferred tolerance: `all(... proven)` over the whole path. Because the
#                 mandatory CALLS_ENDPOINT crossing is inferred, this form is STRUCTURALLY
#                 empty for any cross-service path — INV-XSERVICE-CAP written directly into
#                 the Cypher (a strict cross-service Finding can never exist).
# The executable in-graph both-polarity proof of these forms is the neo4j-marked twin that
# lands with the polyglot multi-service fixture (spine.template-fixture; test_xservice_reach
# .py); this unit certifies the no-db `decide` shadow + registration of the two forms.
COMPOSITE_READ_PROVISIONAL = """
USE `sentry-fabric`.live
MATCH rp = (e:EntryPoint {scan_id: $scan_id, exposure: 'exposed'})
           -[:ENTERS_AT]->(:CpgMethod {scan_id: $scan_id})
           (()-[:CONTAINS_CALL]->(:CpgCall {scan_id: $scan_id})
              -[:RESOLVES_TO]->(:CpgMethod {scan_id: $scan_id}))*
           -[:CONTAINS_CALL]->(:CpgCall {scan_id: $scan_id})
           -[:CALLS_ENDPOINT]->(:Endpoint {scan_id: $scan_id})
           -[:ROUTES_TO]->(:CpgMethod {scan_id: $scan_id})
           (()-[:CONTAINS_CALL]->(:CpgCall {scan_id: $scan_id})
              -[:RESOLVES_TO]->(:CpgMethod {scan_id: $scan_id}))*
WITH rp, last(nodes(rp)) AS sink
WHERE sink.name = $sink_function AND sink.full_name CONTAINS $sink_module
RETURN sink.full_name AS sink_fqn,
       [r IN relationships(rp) | r.provenance] AS reach_path
"""

# STRICT differs by exactly the all-proven floor on the whole reaching path. Because the
# mandatory CALLS_ENDPOINT crossing is always inferred, this form returns zero rows for any
# cross-service path — INV-XSERVICE-CAP encoded directly in the Cypher.
COMPOSITE_READ_STRICT = """
USE `sentry-fabric`.live
MATCH rp = (e:EntryPoint {scan_id: $scan_id, exposure: 'exposed'})
           -[:ENTERS_AT]->(:CpgMethod {scan_id: $scan_id})
           (()-[:CONTAINS_CALL]->(:CpgCall {scan_id: $scan_id})
              -[:RESOLVES_TO]->(:CpgMethod {scan_id: $scan_id}))*
           -[:CONTAINS_CALL]->(:CpgCall {scan_id: $scan_id})
           -[:CALLS_ENDPOINT]->(:Endpoint {scan_id: $scan_id})
           -[:ROUTES_TO]->(:CpgMethod {scan_id: $scan_id})
           (()-[:CONTAINS_CALL]->(:CpgCall {scan_id: $scan_id})
              -[:RESOLVES_TO]->(:CpgMethod {scan_id: $scan_id}))*
WITH rp, last(nodes(rp)) AS sink
WHERE sink.name = $sink_function AND sink.full_name CONTAINS $sink_module
  AND all(r IN relationships(rp) WHERE r.provenance = 'proven')
RETURN sink.full_name AS sink_fqn,
       [r IN relationships(rp) | r.provenance] AS reach_path
"""


# ---------------------------------------------------------------------------
# Pure verdict logic (no DB; unit-testable in isolation). This is the in-memory shadow
# the runnable gate drives; the DB write is `materialize` below.
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class XVerdictResult:
    fired: bool
    reachable: bool                        # reachable ACROSS a service boundary
    vulnerable: bool
    finding_type: str = FINDING_TYPE
    confidence: Optional[str] = None       # set only when fired; never 'strict' (INV-XSERVICE-CAP)
    provenance: Optional[str] = None       # weakest edge on the best reaching path
    sink_fqn: Optional[str] = None
    crossed_boundary: bool = False         # a CALLS_ENDPOINT hop was on the reaching path
    reasons: tuple[str, ...] = field(default_factory=tuple)  # objective, for the gate


def _is_sink(method_full_name: str, sink_module: str, sink_function: str) -> bool:
    """Sink identity, mirroring the immutable gate walk: a reached CpgMethod whose short
    name (after the last '.') is `sink_function`, resolved in module `sink_module`."""
    return (method_full_name.rsplit(".", 1)[-1] == sink_function
            and sink_module in method_full_name)


def _index_edges(edges: list) -> tuple[list, dict, dict, dict, dict]:
    """Index the emitted correlator+adapter edges into the adjacency the walk needs,
    carrying each edge's provenance for the weakest-edge cap. Same edge shape the gate's
    _reaches_sink reads (e.rtype / e.from_key / e.to_key / e.props)."""
    enters: list = []          # [(method_full_name, prov)]  exposed entry -> method
    contains: dict = {}        # method_full_name -> [(call_uid, prov)]
    resolves: dict = {}        # call_uid -> (callee_full_name, prov)     (same-service hop)
    calls_ep: dict = {}        # call_uid -> [(endpoint_uid, prov)]       (boundary out)
    routes: dict = {}          # endpoint_uid -> [(handler_full_name, prov)]  (boundary in)
    for e in edges:
        prov = e.props.get("provenance")
        if e.rtype == "ENTERS_AT":
            enters.append((e.to_key["full_name"], prov))
        elif e.rtype == "CONTAINS_CALL":
            contains.setdefault(e.from_key["full_name"], []).append((e.to_key["uid"], prov))
        elif e.rtype == "RESOLVES_TO":
            resolves[e.from_key["uid"]] = (e.to_key["full_name"], prov)
        elif e.rtype == "CALLS_ENDPOINT":
            calls_ep.setdefault(e.from_key["uid"], []).append((e.to_key["uid"], prov))
        elif e.rtype == "ROUTES_TO":
            routes.setdefault(e.from_key["uid"], []).append((e.to_key["full_name"], prov))
    return enters, contains, resolves, calls_ep, routes


def _cross_service_paths(edges: list, sink_module: str, sink_function: str) -> list[tuple[str, list]]:
    """Enumerate reaching paths from every exposed EntryPoint to the sink that CROSS at
    least one service boundary (a CALLS_ENDPOINT hop). Returns [(sink_fqn, [edge_prov,...])].

    Simple-path DFS (a method is not revisited within one path) so it terminates on cyclic
    call graphs; the boundary crossing is the CpgCall -CALLS_ENDPOINT-> Endpoint -ROUTES_TO->
    CpgMethod step, transparently continued by the same ENTERS_AT/CONTAINS_CALL/RESOLVES_TO
    walk (Doc 21 §7). Only paths with `crossed=True` are recorded — a purely same-service
    path is not a cross-service finding (that is reachable_vulnerable_dependency's job)."""
    enters, contains, resolves, calls_ep, routes = _index_edges(edges)
    found: list[tuple[str, list]] = []

    def visit(method: str, provs: list, on_path: frozenset, crossed: bool) -> None:
        if _is_sink(method, sink_module, sink_function):
            if crossed:                       # only a boundary-crossing reach counts here
                found.append((method, provs))
            return
        if method in on_path:                 # simple paths only -> terminates on cycles
            return
        on_path = on_path | {method}
        for call_uid, cprov in contains.get(method, []):
            # same-service hop: the call resolves to a callee method in the same service.
            if call_uid in resolves:
                callee, rprov = resolves[call_uid]
                visit(callee, provs + [cprov, rprov], on_path, crossed)
            # cross-service hop: the call matched an Endpoint (CALLS_ENDPOINT, always
            # inferred) which ROUTES_TO the handler in the target service.
            for ep_uid, ceprov in calls_ep.get(call_uid, []):
                for handler, rtprov in routes.get(ep_uid, []):
                    visit(handler, provs + [cprov, ceprov, rtprov], on_path, True)

    for method, eprov in enters:
        visit(method, [eprov], frozenset(), False)
    return found


def decide(edges: list, sink_module: str, sink_function: str,
           vulnerable: bool = True) -> XVerdictResult:
    """The cross-service verdict. Pure and deterministic — the reasoning the Wall says
    'belongs in the query' lives here.

    edges:         the emitted correlator+adapter edges (INTERFACES I2/I4 shape).
    sink_module,
    sink_function: the vulnerable sink identity (e.g. 'yaml' + 'load').
    vulnerable:    whether the dependency backing the sink is vulnerable in the pinned
                   snapshot — the flagship's established reference join, passed in as a
                   computed boolean so this unit does not re-derive the CPE/purl match.

    FIRE iff the sink is reachable ACROSS a service boundary AND vulnerable. When fired the
    confidence is capped to 'provisional' by the weakest edge on the reaching path — which
    always includes the inferred CALLS_ENDPOINT, so a cross-service finding can never be
    'strict' (INV-XSERVICE-CAP), reusing the flagship cap, never re-derived.
    """
    reasons: list[str] = []
    vulnerable = bool(vulnerable)

    paths = _cross_service_paths(edges, sink_module, sink_function)
    reachable = len(paths) > 0
    sink_fqn = paths[0][0] if reachable else None
    reasons.append(
        f"reachable_across_boundary={reachable} (cross-service paths_to_sink={len(paths)})")

    fired = reachable and vulnerable
    reasons.append(f"vulnerable={vulnerable}")
    if not fired:
        reasons.append("SILENT: cross-service REACHABLE ∧ VULNERABLE not satisfied")
        return XVerdictResult(
            fired=False, reachable=reachable, vulnerable=vulnerable,
            sink_fqn=sink_fqn, crossed_boundary=reachable, reasons=tuple(reasons))

    # Weakest-edge cap over the BEST reaching path (the one whose weakest edge is
    # strongest), mirroring reachable_vulnerable_dependency exactly. Every recorded path
    # crossed the boundary, so it contains the inferred CALLS_ENDPOINT and its weakest is
    # at most 'inferred' -> confidence is structurally never 'strict'.
    per_path_weakest = [rvd._min_provenance(provs) for _, provs in paths]
    weakest = max(per_path_weakest, key=lambda v: rvd._STRENGTH.get(v, 0))
    confidence = "strict" if weakest == "proven" else "provisional"
    reasons.append(
        f"weakest_edge={weakest} (per-path weakest strengths, best wins; the crossing's "
        f"CALLS_ENDPOINT is {CALLS_ENDPOINT_PROVENANCE}) -> confidence={confidence}")

    return XVerdictResult(
        fired=True, reachable=True, vulnerable=True,
        confidence=confidence, provenance=weakest, sink_fqn=sink_fqn,
        crossed_boundary=True, reasons=tuple(reasons))


# ---------------------------------------------------------------------------
# The one privileged write (the Wall's write side, INTERFACES I5): materialize the ONE
# Finding into sentry-system as verdict_role. Idempotent MERGE-on-NODE-KEY. A near-verbatim
# mirror of reachable_vulnerable_dependency.materialize (which G-GRAPH-REACH certifies),
# differing only in finding_type / verdict_query_version. NOT exercised by this unit's
# runnable no-db gate; the in-graph both-polarity proof is spine.template-fixture (see the
# neo4j-marked twin in tests/test_xservice_reach.py).
# ---------------------------------------------------------------------------
WRITE_FINDING = rvd.WRITE_FINDING  # identical Finding write shape (MERGE on scan_id+uid)


def finding_uid(scan_id: str, sink_fqn: str, reference_snapshot_id: str) -> str:
    """Deterministic Finding uid (Doc 2 §5.3), stable across re-scans so materialize is
    idempotent. Distinct namespace from the same-service flagship via FINDING_TYPE."""
    return synthesize_uid(scan_id, "FINDING", sink_fqn, 0, 0,
                          f"{FINDING_TYPE}|{sink_fqn}|{reference_snapshot_id}")


def materialize(driver, result: XVerdictResult, *, scan_id: str, commit_sha: Optional[str],
                reference_snapshot_id: str) -> Optional[str]:
    """Write the ONE cross-service Finding into sentry-system as verdict_role (the caller's
    driver must be authenticated as verdict_user — the Wall enforces the privilege). SILENT
    writes nothing. Returns the Finding uid on write, else None."""
    if not result.fired:
        return None
    uid = finding_uid(scan_id, result.sink_fqn or "", reference_snapshot_id)
    with driver.session(database=SYSTEM_DB) as s:
        s.execute_write(
            lambda tx: tx.run(
                WRITE_FINDING,
                scan_id=scan_id, uid=uid, commit_sha=commit_sha,
                finding_type=result.finding_type,
                verdict_query_version=VERDICT_QUERY_VERSION,
                reference_snapshot_id=reference_snapshot_id,
                confidence=result.confidence, provenance=result.provenance,
            ).consume())
    return uid
