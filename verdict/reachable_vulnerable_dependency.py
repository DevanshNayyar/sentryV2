"""Phase P5 — THE FLAGSHIP verdict: ``reachable_vulnerable_dependency``.

This is the MINIMAL deterministic verdict query (Doc 17 P5 / Doc 20 Stage 1): the
proof that the data plane carries the flagship signal. Control-plane Stage 1 slice 1
adds the two LITERAL query forms Doc 2 §3.2 (LOCKED) requires — ``COMPOSITE_READ_STRICT``
and ``COMPOSITE_READ_PROVISIONAL`` — registered in ``verdict/registry.py`` (the verdict
registry, Doc 20 §2). The rest of the library (severity from CVSS, edge materialization,
collector selection) remains later control-plane work.

THE WALL (CLAUDE.md §0). This module READS two physical graphs over the composite
``sentry-fabric`` and COMPUTES the conjunction; the only thing it WRITES is a single
``Finding`` into ``sentry-system`` as ``verdict_role`` (Doc 2 §8 — the one write a
composite verdict performs). The model never decides the verdict: FIRE/SILENT is the
output of Cypher over the graph, and confidence/provenance are deterministic functions
of edge provenance (§3). If you find yourself reasoning toward a verdict, it belongs in
this query, not in prose.

COMPUTE, DON'T STORE THE JOIN EDGE (the established precedent). Exactly as
``verdict/purl_match.py`` computes the ``MATCHES_PURL`` containment WITHOUT storing the
edge ("materializing MATCHES_PURL is the verdict's job at a later sprint", gate
G-GRAPH-PURL-MATCH), this minimal verdict COMPUTES the ``Dependency↔Cpe``
(``MATCHES_CPE``) and ``Finding↔Cwe`` (``IS_INSTANCE_OF``) joins across the composite
and persists ONLY the ``Finding``. Those two join edges cross from ``sentry-system`` to
``sentry-reference``; Neo4j cannot store a relationship spanning two databases, and the
``Cpe``/``Cwe`` endpoints do not exist in ``sentry-system`` (no system constraint, and
``verdict_role`` has no grant to mint them). Materializing them as graph edges therefore
belongs to the control-plane build (Doc 20 Stage 1 / Doc 4 §2), not to P5's minimal
proof. The P5 gate asserts the Finding (G-GRAPH-REACH), its snapshot pin (G-GRAPH-PIN),
the bridge (G-GRAPH-BRIDGE) and the privilege Wall (G-RBAC-WALL) — not a stored join
edge.

THE CONJUNCTION (schema ``flagship_path``):
  REACHABLE (sentry-system, one scan partition): an exposed ``EntryPoint`` reaches the
    vulnerable sink ``CpgMethod`` (``full_name == sink_fqn``, ``is_external``) via
    ``ENTERS_AT`` then 1+ ``CONTAINS_CALL``→``RESOLVES_TO`` hops (the R1 read shape,
    stores/system/read_queries.cypher), AND the sink's module is the one the vulnerable
    dependency exports through the ``EXPORTS_MODULE`` bridge.
  VULNERABLE (sentry-reference, pinned snapshot): the dependency's purl maps to a
    reference ``Cpe`` that a ``Cve`` ``AFFECTS``, and that ``Cve`` ``HAS_WEAKNESS`` a
    ``Cwe``. The purl→cpe map is the heuristic identifier mapping (no authoritative
    cpe23 is declared in the SBOM), so the ``MATCHES_CPE`` join is ``inferred`` (schema
    MATCHES_CPE; Doc 2 §2.5 names exact cpe23 equality ``proven`` — not the case here).
  FIRE iff REACHABLE ∧ VULNERABLE (and the dependency is not dev-only ``scope=optional``,
  Doc 1 dependency_scope). Otherwise SILENT. The FIRE/SILENT split is REACHABILITY:
  both gold partitions carry the SAME vulnerable pyyaml@5.3.1; the vulnerable code reaches
  ``yaml.load`` (FIRE), the patched code reaches ``yaml.safe_load`` — the sink is absent
  and unreachable — so no path (SILENT). This shadows the AST oracle (oracle/
  reachability_oracle.py) on the real graph.

CONFIDENCE / PROVENANCE (Doc 2 §3.1, weakest-edge cap; schema verdict_confidence):
  ``Finding.confidence = 'strict'`` iff EVERY reach-path edge is ``proven`` AND the
  joins (``EXPORTS_MODULE`` bridge, ``MATCHES_CPE``, ``IS_INSTANCE_OF``) are all
  ``proven``/``declared`` — Doc 2 §3.1's literal rule ("every edge on the path is
  proven (and the joins are proven/declared)"). Anything weaker is ``'provisional'``.
  ``Finding.provenance`` = the weakest value on the whole evidence chain. The gold
  reaching path carries a ``declared`` ``ENTERS_AT`` and the ``MATCHES_CPE`` join is
  ``inferred``, so the gold FIRE is deterministically ``provisional`` / weakest
  ``inferred`` — never a number a model picks. NOTE (contract reconciliation): the
  schema's verdict_confidence prose reads "every edge on the evidence path proven";
  taken over the WHOLE chain that would make ``strict`` structurally unfireable
  (``IS_INSTANCE_OF`` is ``declared`` by the fixed reference-spine rule, Doc 2 §2.5),
  so Doc 2 §3.1's joins-parenthetical is the operative reading. Checks compare by
  provenance STRENGTH, never by literal enum (Doc 18 seam C: v3 adds ``runtime``).

THE TWO FORMS (Doc 2 §3.2 LOCKED; gate G-VERDICT-STRICT-PROVISIONAL):
  STRICT — zero inferred-edge tolerance. The Cypher itself admits only fully-proven
  reach paths and a proven/declared bridge, and ``decide(form='strict')`` re-enforces
  the same predicate over the whole chain (defense in depth for the Python-computed
  ``MATCHES_CPE`` join): evidence below strict strength is a HARD SILENT, not a label.
  PROVISIONAL — today's approved query (``COMPOSITE_READ`` remains its alias): admits
  inferred edges and stamps confidence deterministically by the §3.1 rule, so
  strict-form FIRE ⟺ provisional-form FIRE with ``confidence='strict'``.
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from typing import Optional

# Reuse the verdict-layer primitives — do NOT re-derive purl parsing / version ordering.
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "collectors"))
import purl_match  # noqa: E402  (verdict-layer reuse: parse_purl + PEP 440 ordering)
from framework import synthesize_uid  # noqa: E402  (Doc 2 §5.3 deterministic uid; never random)

FINDING_TYPE = "reachable_vulnerable_dependency"
# Version-controlled query id stamped onto every Finding this query produces (schema
# Finding.verdict_query_version). Bump when the query's semantics change.
VERDICT_QUERY_VERSION = "reachable_vulnerable_dependency/v1"

# Physical names. The composite exposes the constituents as `live` (→ sentry-system)
# and `canon` (→ sentry-reference); 'system' is a reserved alias prefix (Doc 3 §4).
FABRIC_DB = os.environ.get("SENTRY_FABRIC_DB", "sentry-fabric")
SYSTEM_DB = os.environ.get("SENTRY_SYSTEM_DB", "sentry-system")

# The heuristic purl→cpe23 mapping is what backs MATCHES_CPE here (no declared cpe23 in
# the SBOM), so the join is 'inferred' (schema MATCHES_CPE). The classification step
# (this finding IS_INSTANCE_OF the Cve's structured CWE) confirms an NVD/MITRE mapping
# → 'declared' (Doc 2 §2.5 reference-spine rule).
MATCHES_CPE_PROVENANCE = "inferred"
IS_INSTANCE_OF_PROVENANCE = "declared"

# Provenance strength (Doc 2 §2.1: proven > declared > inferred; 'human' surfaced
# explicitly and treated as a cap floor). Used only to take the min along the path.
_STRENGTH = {"proven": 3, "declared": 2, "inferred": 1, "human": 0}


# ---------------------------------------------------------------------------
# The composite read, in the two LITERAL forms Doc 2 §3.2 requires. Each is ONE query
# over `sentry-fabric`: a CALL{USE …live} subquery for the system half (reachability +
# bridge + the dependency) and a CALL{USE …canon} subquery for the reference half
# (cpe→cve→cwe, pinned). The cross-store JOIN is computed in Python below (by value),
# exactly like purl_match — no stored edge, no relationship spanning two databases.
# Both forms RETURN the identical row shape; they differ ONLY in which provenance
# values the traversal admits (Doc 2 §3.2: "they differ only in which provenance
# values they admit").
# ---------------------------------------------------------------------------
# PROVISIONAL form — the approved P5 query, unchanged: admits inferred edges anywhere.
COMPOSITE_READ_PROVISIONAL = """
CALL () {
  USE `sentry-fabric`.live
  MATCH (d:Dependency {scan_id: $scan_id, purl: $purl})
        -[em:EXPORTS_MODULE]->(m:CpgModule {scan_id: $scan_id, import_name: $sink_module})
  OPTIONAL MATCH rp = (e:EntryPoint {scan_id: $scan_id, exposure: 'exposed'})
                      -[:ENTERS_AT]->(:CpgMethod {scan_id: $scan_id})
                      (()-[:CONTAINS_CALL]->(:CpgCall {scan_id: $scan_id})
                         -[:RESOLVES_TO]->(:CpgMethod {scan_id: $scan_id}))+
  WITH d, m, em, rp, last(nodes(rp)) AS sink
  WITH d, m, em,
       CASE WHEN sink IS NOT NULL AND sink.full_name = $sink_fqn AND sink.is_external
            THEN [r IN relationships(rp) | r.provenance] END AS reach_path
  RETURN d.purl AS purl, d.name AS dep_name, d.version AS dep_version,
         d.scope AS scope, d.commit_sha AS commit_sha,
         m.import_name AS module, em.provenance AS bridge_prov,
         collect(reach_path) AS reach_paths
}
CALL () {
  USE `sentry-fabric`.canon
  OPTIONAL MATCH (cpe:Cpe {snapshot_id: $snapshot_id})
                 <-[:AFFECTS]-(cve:Cve {snapshot_id: $snapshot_id})
                 -[:HAS_WEAKNESS]->(cwe:Cwe {snapshot_id: $snapshot_id})
  RETURN collect({cpe23: cpe.cpe23, product: cpe.product, vendor: cpe.vendor,
                  cve_id: cve.cve_id, cwe_id: cwe.cwe_id}) AS cpe_matches
}
RETURN purl, dep_name, dep_version, scope, commit_sha, module, bridge_prov,
       reach_paths, cpe_matches
"""

# Back-compat alias: approved callers (graph gates, populate scripts) keep working.
COMPOSITE_READ = COMPOSITE_READ_PROVISIONAL

# STRICT form — zero inferred-edge tolerance IN THE TRAVERSAL: only fully-proven
# reach paths survive the CASE, and the bridge itself must be proven/declared. The
# Python-computed MATCHES_CPE join provenance is enforced in decide(form='strict')
# (the join is computed by value, so its provenance cannot be filtered in Cypher).
COMPOSITE_READ_STRICT = """
CALL () {
  USE `sentry-fabric`.live
  MATCH (d:Dependency {scan_id: $scan_id, purl: $purl})
        -[em:EXPORTS_MODULE]->(m:CpgModule {scan_id: $scan_id, import_name: $sink_module})
  WHERE em.provenance IN ['proven', 'declared']
  OPTIONAL MATCH rp = (e:EntryPoint {scan_id: $scan_id, exposure: 'exposed'})
                      -[:ENTERS_AT]->(:CpgMethod {scan_id: $scan_id})
                      (()-[:CONTAINS_CALL]->(:CpgCall {scan_id: $scan_id})
                         -[:RESOLVES_TO]->(:CpgMethod {scan_id: $scan_id}))+
  WITH d, m, em, rp, last(nodes(rp)) AS sink
  WITH d, m, em,
       CASE WHEN sink IS NOT NULL AND sink.full_name = $sink_fqn AND sink.is_external
                 AND all(r IN relationships(rp) WHERE r.provenance = 'proven')
            THEN [r IN relationships(rp) | r.provenance] END AS reach_path
  RETURN d.purl AS purl, d.name AS dep_name, d.version AS dep_version,
         d.scope AS scope, d.commit_sha AS commit_sha,
         m.import_name AS module, em.provenance AS bridge_prov,
         collect(reach_path) AS reach_paths
}
CALL () {
  USE `sentry-fabric`.canon
  OPTIONAL MATCH (cpe:Cpe {snapshot_id: $snapshot_id})
                 <-[:AFFECTS]-(cve:Cve {snapshot_id: $snapshot_id})
                 -[:HAS_WEAKNESS]->(cwe:Cwe {snapshot_id: $snapshot_id})
  RETURN collect({cpe23: cpe.cpe23, product: cpe.product, vendor: cpe.vendor,
                  cve_id: cve.cve_id, cwe_id: cwe.cwe_id}) AS cpe_matches
}
RETURN purl, dep_name, dep_version, scope, commit_sha, module, bridge_prov,
       reach_paths, cpe_matches
"""

VERDICT_FORMS = ("strict", "provisional")

# Materialize the ONE write: the Finding into sentry-system (live), as verdict_role.
# MERGE-on-NODE-KEY (scan_id, uid) so re-running the verdict is idempotent.
WRITE_FINDING = """
MERGE (f:Finding {scan_id: $scan_id, uid: $uid})
SET f.commit_sha = $commit_sha,
    f.finding_type = $finding_type,
    f.verdict_query_version = $verdict_query_version,
    f.reference_snapshot_id = $reference_snapshot_id,
    f.confidence = $confidence,
    f.provenance = $provenance
"""


# ---------------------------------------------------------------------------
# Pure verdict logic (no DB; unit-testable in isolation).
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class VerdictResult:
    scan_id: str
    fired: bool
    reachable: bool
    vulnerable: bool
    finding_type: str = FINDING_TYPE
    confidence: Optional[str] = None       # set only when fired
    provenance: Optional[str] = None       # weakest edge on the evidence path
    reference_snapshot_id: Optional[str] = None
    cve_id: Optional[str] = None
    cwe_id: Optional[str] = None
    cpe23: Optional[str] = None
    sink_fqn: Optional[str] = None
    uid: Optional[str] = None
    commit_sha: Optional[str] = None
    reasons: tuple[str, ...] = field(default_factory=tuple)  # objective, for the gate


def _min_provenance(values: list[str]) -> str:
    """The weakest provenance (Doc 2 §3.1 min_strength). Empty -> 'proven' (no cap)."""
    if not values:
        return "proven"
    return min(values, key=lambda v: _STRENGTH.get(v, 0))


def _at_least(value: str, floor: str) -> bool:
    """Strength-order comparison (Doc 18 seam C: compare by strength, never by literal
    enum membership, so v3's 'runtime' value slots into the order without edits here)."""
    return _STRENGTH.get(value, 0) >= _STRENGTH[floor]


def _cpe_version(cpe23: Optional[str]) -> Optional[str]:
    """Extract the version field from a cpe:2.3 string (index 5)."""
    if not cpe23:
        return None
    parts = cpe23.split(":")
    return parts[5] if len(parts) > 5 else None


def _versions_equal(a: Optional[str], b: Optional[str]) -> bool:
    """PEP 440 equality where possible (reuse the packaging.Version purl_match uses);
    fall back to exact string equality for non-orderable strings."""
    if a is None or b is None:
        return False
    try:
        from packaging.version import Version
        return Version(a) == Version(b)
    except Exception:
        return a == b


def _match_cpe(dep_name: str, dep_version: Optional[str], cpe_matches: list[dict]) -> Optional[dict]:
    """The heuristic purl→cpe identifier match: cpe product == purl name (normalized)
    AND the cpe's version equals the dependency version. Returns the matched record
    (with cve_id/cwe_id) or None. Deterministic; no inference about WHICH cwe."""
    name = purl_match._norm_name(dep_name)
    for rec in cpe_matches:
        if rec.get("cve_id") is None or rec.get("cwe_id") is None:
            continue
        product = purl_match._norm_name(rec.get("product"))
        vendor = purl_match._norm_name(rec.get("vendor"))
        if name not in (product, vendor):
            continue
        if _versions_equal(dep_version, _cpe_version(rec.get("cpe23"))):
            return rec
    return None


def decide(row: dict, scan_id: str, sink_fqn: str, snapshot_id: str,
           form: str = "provisional") -> VerdictResult:
    """Turn one composite-read row into a verdict. Pure; the Wall's 'reasoning that
    belongs in the query' lives here, deterministically — never in prose.

    ``form`` selects the Doc 2 §3.2 query form. 'provisional' (the default — every
    approved caller's behavior, unchanged) admits inferred edges and labels the result
    by the §3.1 rule. 'strict' re-enforces the strict predicate over the WHOLE evidence
    chain — evidence below strict strength is a hard SILENT, never a fired-but-labelled
    result. Defense in depth: COMPOSITE_READ_STRICT already filters path/bridge in
    Cypher, but the MATCHES_CPE join is computed here by value, so its provenance can
    only be enforced here."""
    if form not in VERDICT_FORMS:
        raise ValueError(f"unknown verdict form {form!r}: must be one of {VERDICT_FORMS}")
    reasons: list[str] = []

    # purl from the row (fall back to node props), parsed via the shared helper.
    purl = row.get("purl") or ""
    eco, name, ver = purl_match.parse_purl(purl)
    dep_name = row.get("dep_name") or name
    dep_version = row.get("dep_version") or ver

    # REACHABLE: at least one path reached the sink (collect() dropped non-matching/None).
    # Strict form: only fully-proven paths count (Doc 2 §3.2 "fires only when the path
    # is fully proven") — re-filtered here even though the strict Cypher already did.
    all_paths = [p for p in (row.get("reach_paths") or []) if p]
    if form == "strict":
        reach_paths = [p for p in all_paths if all(_at_least(v, "proven") for v in p)]
        if len(reach_paths) < len(all_paths):
            reasons.append(
                f"strict form: {len(all_paths) - len(reach_paths)} reaching path(s) "
                f"dropped (not fully proven)")
    else:
        reach_paths = all_paths
    reachable = len(reach_paths) > 0
    reasons.append(f"reachable={reachable} (paths_to_sink={len(reach_paths)})")

    # VULNERABLE: purl maps to an affected Cpe in the pinned snapshot, and not dev-only.
    scope = row.get("scope")
    cpe_matches = row.get("cpe_matches") or []
    matched = _match_cpe(dep_name, dep_version, cpe_matches)
    dev_only = scope == "optional"
    vulnerable = matched is not None and not dev_only
    reasons.append(
        f"vulnerable={vulnerable} (cpe_match={'yes' if matched else 'no'}, scope={scope!r})")

    # The joins' provenance. MATCHES_CPE is per-record where the record declares it
    # (Doc 2 §2.5: an authoritative declared cpe23 makes the match 'proven'); the
    # heuristic purl→cpe mapping default stays 'inferred'.
    bridge_prov = row.get("bridge_prov") or "inferred"
    matches_cpe_prov = (matched or {}).get("cpe_prov", MATCHES_CPE_PROVENANCE)
    join_provs = [bridge_prov, matches_cpe_prov, IS_INSTANCE_OF_PROVENANCE]

    # Strict form: a join below 'declared' strength (i.e. inferred/human) is a HARD
    # SILENT — zero inferred-edge tolerance over the whole chain (Doc 2 §3.1/§3.2).
    if form == "strict" and vulnerable:
        weak_joins = [v for v in join_provs if not _at_least(v, "declared")]
        if weak_joins:
            vulnerable = False
            reasons.append(
                f"strict form: join provenance below declared strength {weak_joins} "
                f"(bridge={bridge_prov}, matches_cpe={matches_cpe_prov}, "
                f"is_instance_of={IS_INSTANCE_OF_PROVENANCE}) -> hard SILENT")

    fired = reachable and vulnerable
    if not fired:
        return VerdictResult(
            scan_id=scan_id, fired=False, reachable=reachable, vulnerable=vulnerable,
            reference_snapshot_id=snapshot_id, sink_fqn=sink_fqn,
            cve_id=(matched or {}).get("cve_id"), cwe_id=(matched or {}).get("cwe_id"),
            cpe23=(matched or {}).get("cpe23"), reasons=tuple(reasons))

    # Weakest-edge cap over the BEST reaching path + the bridge + the two joins.
    # most-confident reaching path = the one whose weakest edge is strongest
    best_reach = max((_min_provenance(p) for p in reach_paths),
                     key=lambda v: _STRENGTH.get(v, 0))
    weakest = _min_provenance([best_reach] + join_provs)
    # Doc 2 §3.1 literal rule: strict iff the path is fully proven AND every join is at
    # least declared. (Strength-ordered, never literal-enum — Doc 18 seam C.)
    confidence = ("strict"
                  if _at_least(best_reach, "proven")
                  and all(_at_least(v, "declared") for v in join_provs)
                  else "provisional")
    reasons.append(
        f"weakest_edge={weakest} (reach={best_reach}, bridge={bridge_prov}, "
        f"matches_cpe={matches_cpe_prov}, is_instance_of={IS_INSTANCE_OF_PROVENANCE}) "
        f"-> confidence={confidence}")

    uid = synthesize_uid(scan_id, "FINDING", purl, 0, 0,
                         f"{FINDING_TYPE}|{sink_fqn}|{snapshot_id}")
    return VerdictResult(
        scan_id=scan_id, fired=True, reachable=True, vulnerable=True,
        confidence=confidence, provenance=weakest, reference_snapshot_id=snapshot_id,
        cve_id=matched["cve_id"], cwe_id=matched["cwe_id"], cpe23=matched["cpe23"],
        sink_fqn=sink_fqn, uid=uid, commit_sha=row.get("commit_sha"),
        reasons=tuple(reasons))


# ---------------------------------------------------------------------------
# DB orchestration: read over the composite, decide, (optionally) materialize.
# ---------------------------------------------------------------------------
def evaluate(driver, scan_id: str, purl: str, sink_fqn: str, snapshot_id: str,
             form: str = "provisional") -> VerdictResult:
    """Read the composite and compute the verdict. NO write (the Wall: read+compute is
    separate from the one privileged write). ``sink_fqn`` e.g. 'yaml.load'; its module
    (prefix before '.') must be the one the dependency bridges to. ``form`` dispatches
    to the matching Doc 2 §3.2 query form (default: provisional, the approved P5 path)."""
    if form not in VERDICT_FORMS:
        raise ValueError(f"unknown verdict form {form!r}: must be one of {VERDICT_FORMS}")
    query = COMPOSITE_READ_STRICT if form == "strict" else COMPOSITE_READ_PROVISIONAL
    sink_module = sink_fqn.split(".")[0]
    with driver.session(database=FABRIC_DB) as s:
        rec = s.run(query, scan_id=scan_id, purl=purl, sink_fqn=sink_fqn,
                    sink_module=sink_module, snapshot_id=snapshot_id).single()
    if rec is None:
        # No Dependency/bridge in this partition (for the strict form: no bridge at
        # proven/declared strength) — nothing to decide (a setup gap, not a silent
        # 'safe'); the gate's non-vacuity guard catches this loudly.
        return VerdictResult(scan_id=scan_id, fired=False, reachable=False, vulnerable=False,
                             reference_snapshot_id=snapshot_id, sink_fqn=sink_fqn,
                             reasons=("no Dependency+EXPORTS_MODULE bridge in partition "
                                      f"(form={form})",))
    return decide(dict(rec), scan_id, sink_fqn, snapshot_id, form=form)


def materialize(driver, result: VerdictResult) -> None:
    """Write the ONE Finding into sentry-system as verdict_role (the caller's driver is
    authenticated as verdict_user). Idempotent MERGE-on-NODE-KEY. SILENT writes nothing."""
    if not result.fired:
        return
    with driver.session(database=SYSTEM_DB) as s:
        s.execute_write(
            lambda tx: tx.run(
                WRITE_FINDING,
                scan_id=result.scan_id, uid=result.uid, commit_sha=result.commit_sha,
                finding_type=result.finding_type,
                verdict_query_version=VERDICT_QUERY_VERSION,
                reference_snapshot_id=result.reference_snapshot_id,
                confidence=result.confidence, provenance=result.provenance,
            ).consume())


def run_verdict(driver, scan_id: str, purl: str, sink_fqn: str, snapshot_id: str,
                form: str = "provisional") -> VerdictResult:
    """Evaluate then materialize (the production path the populate step runs). FIRE
    writes a Finding; SILENT writes nothing."""
    result = evaluate(driver, scan_id, purl, sink_fqn, snapshot_id, form=form)
    materialize(driver, result)
    return result
