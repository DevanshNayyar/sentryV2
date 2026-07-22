"""G-FABRIC-FLAGSHIP-PURL-E2E — the composite flagship over sentry-fabric, both polarities.

The purl-native reachable_vulnerable_dependency executed AS verdict_user: reads this scan's deps +
EXPORTS_MODULE bridge from sentry-fabric.live join the OSV canon at osv-<scan_id> from .canon, and
materializes a Finding into sentry-system when (and only when) a REACHABLE dependency is in a
vulnerable OSV range. The Finding write is the DB-enforced Wall (verdict_role's one sanctioned
write); the reference range comes from the committed osv_gold capture (pyyaml [0,5.4)).

  FIRE   : pyyaml@5.3.1 (in [0,5.4)) + EXPORTS_MODULE bridge present -> Finding written.
  SILENT1: pyyaml@5.4   (== fixed, half-open excludes)               -> no Finding (patched).
  SILENT2: pyyaml@5.3.1 in range but NO bridge (module unused)       -> no Finding (unreachable).

Seeds AS the real writer roles (collector_user for system, reference_refresh_user for reference);
runs + writes the Finding AS verdict_user; cleans up its own partitions."""
import framework
import osv_scan
import system_store
import canon_refresh
import graph_persist
import reachable_vulnerable_dependency_purl as rvdp

import pytest

pytestmark = pytest.mark.neo4j

VULN_CAPTURE = "fixtures/osv_gold/vuln.json"  # pyyaml [0,5.4) affected range + PYSEC/GHSA/CVE
COMMIT = "0" * 40


@pytest.fixture
def drivers():
    coll = graph_persist.collector_driver_from_env()
    ref = canon_refresh.reference_refresh_driver_from_env()
    verd = rvdp.verdict_driver_from_env()
    if not (coll and ref and verd):
        for d in (coll, ref, verd):
            if d:
                d.close()
        pytest.skip("sentry stack not reachable (need collector/reference/verdict users)")
    yield coll, ref, verd
    for d in (coll, ref, verd):
        d.close()


def _seed_system(coll, scan_id, version, with_bridge):
    purl = f"pkg:pypi/pyyaml@{version}"
    nodes = [framework.Node(label="Dependency", props={
        "scan_id": scan_id, "commit_sha": COMMIT, "purl": purl, "name": "pyyaml",
        "version": version, "scope": "required", "provenance": "declared"})]
    edges = []
    if with_bridge:
        nodes.append(framework.Node(label="CpgModule", props={
            "scan_id": scan_id, "commit_sha": COMMIT, "import_name": "yaml", "provenance": "declared"}))
        edges.append(framework.Edge(
            rtype="EXPORTS_MODULE",
            from_label="Dependency", from_key={"scan_id": scan_id, "purl": purl},
            to_label="CpgModule", to_key={"scan_id": scan_id, "import_name": "yaml"},
            props={"scan_id": scan_id, "provenance": "declared"}))
    system_store.write_batch(coll, {"nodes": nodes, "edges": edges}, database="sentry-system")


def _seed_reference(ref, snapshot_id):
    batch = osv_scan.collect(VULN_CAPTURE, snapshot_id=snapshot_id)
    system_store.write_batch(ref, batch, database="sentry-reference")


def _finding_count(verd, scan_id):
    with verd.session(database="sentry-system") as s:
        return s.run("MATCH (f:Finding {scan_id: $sid, finding_type: 'reachable_vulnerable_dependency'}) "
                     "RETURN count(f) AS n", sid=scan_id).single()["n"]


def _cleanup(coll, ref, scan_id, snapshot_id):
    with coll.session(database="sentry-system") as s:
        s.run("MATCH (n {scan_id: $sid}) DETACH DELETE n", sid=scan_id)
    with ref.session(database="sentry-reference") as s:
        s.run("MATCH (n {snapshot_id: $snap}) DETACH DELETE n", snap=snapshot_id)


def _run_case(drivers, scan_id, version, with_bridge):
    coll, ref, verd = drivers
    snap = f"osv-{scan_id}"
    _cleanup(coll, ref, scan_id, snap)
    try:
        _seed_system(coll, scan_id, version, with_bridge)
        _seed_reference(ref, snap)
        rvdp.run_purl_verdict(verd, scan_id, snap)
        return _finding_count(verd, scan_id)
    finally:
        _cleanup(coll, ref, scan_id, snap)


def test_reachable_vulnerable_fires(drivers):
    n = _run_case(drivers, "fabric-flagship-fire", "5.3.1", with_bridge=True)
    assert n >= 1   # FIRE: reachable + in-range -> Finding written AS verdict_user


def test_patched_version_silent(drivers):
    n = _run_case(drivers, "fabric-flagship-patched", "5.4", with_bridge=True)
    assert n == 0   # SILENT: 5.4 == fixed boundary, half-open excludes it


def test_unreachable_silent(drivers):
    n = _run_case(drivers, "fabric-flagship-unreach", "5.3.1", with_bridge=False)
    assert n == 0   # SILENT: in range but module unused (no EXPORTS_MODULE bridge)
