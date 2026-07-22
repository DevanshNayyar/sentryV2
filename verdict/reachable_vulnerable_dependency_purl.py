"""THE COMPOSITE FLAGSHIP (purl-native): reachable_vulnerable_dependency over the OSV canon.

The S8 executor that turns a live scan's data into a Finding over `sentry-fabric`. Where
`verdict/reachable_vulnerable_dependency.py` joins the CPE spine (the P5 gold seed:
Cpe/AFFECTS/HAS_WEAKNESS/Cwe), this joins the PURL-NATIVE path — the schema's PROVEN PRIMARY
(`MATCHES_PURL`, gated by G-GRAPH-PURL-MATCH) — which is what the canon-refresh loader
(collectors/canon_refresh.py, Spec A) actually populates (OsvVuln/AffectedRange @ osv-<scan_id>).

THE WALL (CLAUDE.md §0). READS `sentry-fabric.live` (system) + `sentry-fabric.canon` (reference)
and COMPUTES the conjunction; the ONE thing it WRITES is a single `Finding` into `sentry-system` AS
`verdict_role`. FIRE/SILENT is `purl_match` (version-range containment) + reachability — deterministic
Cypher/Python, never prose. The cross-store purl join is COMPUTED, never stored: Neo4j cannot hold a
relationship spanning two databases (`Dependency` in system, `AffectedRange` in reference), so
`MATCHES_PURL` stays a computed predicate (the established precedent, purl_match / G-GRAPH-PURL-MATCH).

THE CONJUNCTION:
  VULNERABLE (canon, pinned osv-<scan_id>): the dep's purl version is in an OSV `AffectedRange`
    `[introduced, fixed)` — `purl_match.join` (PEP 440 ordering; the half-open upper bound is the
    backported-fix false-positive guard).
  REACHABLE (live): the vulnerable dependency's module is imported/used — the `EXPORTS_MODULE`
    bridge (`Dependency→CpgModule`) exists in the scan partition. Module-level reachability: the
    library is actually used, not merely declared — the discriminator that keeps an unused pinned
    dependency SILENT. (Full entrypoint→sink-function reachability needs a per-CVE sink catalog OSV
    does not provide; that remains the CPE/P5 path's stronger claim.)
  FIRE iff REACHABLE ∧ VULNERABLE ∧ not dev-only (`scope != 'optional'`). Confidence is
  `provisional` (module-level reach, not a fully-proven path); provenance is the weakest of the
  bridge and the purl match.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "collectors"))
import purl_match  # noqa: E402  (the gated purl-native containment predicate)
# Reuse the flagship's result shape, DB names, Finding writer, uid + provenance helpers — do NOT
# re-derive them; only the .canon join differs (OSV purl-native vs CPE spine).
import reachable_vulnerable_dependency as _rvd  # noqa: E402
from reachable_vulnerable_dependency import (  # noqa: E402
    VerdictResult, FABRIC_DB, SYSTEM_DB, WRITE_FINDING, _min_provenance)
from framework import synthesize_uid  # noqa: E402

FINDING_TYPE = _rvd.FINDING_TYPE  # same finding KIND; the query version below distinguishes it
VERDICT_QUERY_VERSION = "reachable_vulnerable_dependency_purl/v1"

# ONE composite read over sentry-fabric: the system half (deps + module-reachability) and the
# reference half (OSV affected ranges @ the pinned snapshot). Both halves return collections; the
# cross-store join is computed by value in decide_purl (purl_match), exactly like the CPE flagship.
COMPOSITE_READ_PURL = """
CALL () {
  USE `sentry-fabric`.live
  MATCH (d:Dependency {scan_id: $scan_id})
  OPTIONAL MATCH (d)-[em:EXPORTS_MODULE]->(m:CpgModule {scan_id: $scan_id})
  RETURN collect({purl: d.purl, ecosystem: d.ecosystem, name: d.name, version: d.version,
                  scope: d.scope, commit_sha: d.commit_sha,
                  reachable: m IS NOT NULL, bridge_prov: em.provenance}) AS deps
}
CALL () {
  USE `sentry-fabric`.canon
  MATCH (osv:OsvVuln {snapshot_id: $snapshot_id})-[:AFFECTS_RANGE]->(ar:AffectedRange {snapshot_id: $snapshot_id})
  OPTIONAL MATCH (osv)-[:ALIASES_CVE]->(cve:Cve {snapshot_id: $snapshot_id})
  WITH osv, ar, collect(DISTINCT cve.cve_id) AS cve_ids
  RETURN collect({osv_id: osv.osv_id, uid: ar.uid, ecosystem: ar.ecosystem, package: ar.package,
                  introduced: ar.introduced, fixed: ar.fixed, cve_ids: cve_ids}) AS ranges
}
RETURN deps, ranges
"""


def decide_purl(deps: list[dict], ranges: list[dict], scan_id: str,
                snapshot_id: str) -> list[VerdictResult]:
    """Pure: join deps against OSV ranges (purl_match), gate by module-reachability, and produce a
    VerdictResult per in-range dependency (fired iff reachable + not dev-only). No DB."""
    dep_by_purl = {d.get("purl"): d for d in deps}
    results: list[VerdictResult] = []
    seen: set = set()
    for pm in purl_match.join(deps, ranges):
        key = (pm.purl, pm.osv_id, pm.range_uid)
        if key in seen:
            continue
        seen.add(key)
        d = dep_by_purl.get(pm.purl, {})
        reachable = bool(d.get("reachable"))
        dev_only = d.get("scope") == "optional"
        vulnerable = not dev_only
        cve = pm.cve_ids[0] if pm.cve_ids else None
        reasons = [
            f"reachable={reachable} (EXPORTS_MODULE bridge {'present' if reachable else 'absent'})",
            f"vulnerable={vulnerable} (purl in OSV AffectedRange {pm.osv_id}, scope={d.get('scope')!r})",
        ]
        if not (reachable and vulnerable):
            results.append(VerdictResult(
                scan_id=scan_id, fired=False, reachable=reachable, vulnerable=vulnerable,
                reference_snapshot_id=snapshot_id, cve_id=cve, reasons=tuple(reasons)))
            continue
        bridge_prov = d.get("bridge_prov") or "inferred"
        provenance = _min_provenance([bridge_prov, pm.provenance])
        confidence = "provisional"  # module-level reachability, not a fully-proven path
        reasons.append(f"weakest_edge={provenance} (bridge={bridge_prov}, "
                       f"matches_purl={pm.provenance}) -> confidence={confidence}")
        uid = synthesize_uid(scan_id, "FINDING", pm.purl, 0, 0,
                             f"{FINDING_TYPE}|{pm.osv_id}|{snapshot_id}")
        results.append(VerdictResult(
            scan_id=scan_id, fired=True, reachable=True, vulnerable=True,
            confidence=confidence, provenance=provenance, reference_snapshot_id=snapshot_id,
            cve_id=cve, uid=uid, commit_sha=d.get("commit_sha"), reasons=tuple(reasons)))
    return results


def evaluate_purl(driver, scan_id: str, snapshot_id: str) -> list[VerdictResult]:
    """Read the composite (over sentry-fabric) and decide. NO write."""
    with driver.session(database=FABRIC_DB) as s:
        rec = s.run(COMPOSITE_READ_PURL, scan_id=scan_id, snapshot_id=snapshot_id).single()
    if rec is None:
        return []
    return decide_purl(list(rec["deps"] or []), list(rec["ranges"] or []), scan_id, snapshot_id)


def materialize(driver, result: VerdictResult) -> None:
    """Write the ONE Finding into sentry-system AS verdict_role (driver authenticated as
    verdict_user). Idempotent MERGE-on-NODE-KEY. SILENT writes nothing."""
    if not result.fired:
        return
    with driver.session(database=SYSTEM_DB) as s:
        s.execute_write(lambda tx: tx.run(
            WRITE_FINDING,
            scan_id=result.scan_id, uid=result.uid, commit_sha=result.commit_sha,
            finding_type=result.finding_type, verdict_query_version=VERDICT_QUERY_VERSION,
            reference_snapshot_id=result.reference_snapshot_id,
            confidence=result.confidence, provenance=result.provenance,
        ).consume())


def run_purl_verdict(driver, scan_id: str, snapshot_id: str) -> list[VerdictResult]:
    """Evaluate then materialize every FIRING result (the production path). Returns all results
    (fired and not) for the caller/log; only fired ones write a Finding."""
    results = evaluate_purl(driver, scan_id, snapshot_id)
    for r in results:
        materialize(driver, r)
    return results


def verdict_driver_from_env():
    """A `verdict_role` Neo4j driver from env (NEO4J_URI / VERDICT_USER / VERDICT_PASSWORD, dev
    defaults matching infra/init), or None if neo4j is absent OR the backend is parked. Identity =
    verdict_user — the ONLY role that may write a Finding (+ read the composite); never admin, never
    the narrator (Doc 3 §7). This is what makes the composite flagship ADDITIVE: it runs when the
    stack is UP and silently skips when parked."""
    try:
        from neo4j import GraphDatabase
    except Exception:
        return None
    uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
    user = os.environ.get("VERDICT_USER", "verdict_user")
    password = os.environ.get("VERDICT_PASSWORD", "verdict_pw_changeme")
    try:
        drv = GraphDatabase.driver(uri, auth=(user, password))
        drv.verify_connectivity()
        return drv
    except Exception:
        return None
