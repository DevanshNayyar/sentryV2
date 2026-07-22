"""G-CANON-REFRESH-ROUNDTRIP-E2E — a scan's OSV advisories refresh into sentry-reference under
snapshot osv-<scan_id> AS reference_refresh_user, both polarities over committed osv-scanner
captures.

osv-scanner is a LIVE tool, NEUTRALIZED here (like drive_joern in the captured-CPG gates):
run_osv_scanner is patched to return a COPY of the committed osv_gold capture — never the fixture
itself, because refresh_canon unlinks a temp report it is handed. The faithful WRITE + the RBAC
path (reference_refresh_user) are what this gate certifies; the no-db unit already proves the
in-memory shape.

FIRE  (vuln.json, pyyaml 5.3.1 -> PYSEC-2021-142): OsvVuln lands under osv-<scan_id>.
SILENT(safe.json, pyyaml 6.0.1 -> empty results):  no OsvVuln under the snapshot.
A query pinned to the per-scan snapshot proves isolation from the 1-CVE gold seed already present.
"""
from pathlib import Path

import pytest

import canon_refresh

pytestmark = pytest.mark.neo4j

VULN = "fixtures/osv_gold/vuln.json"
SAFE = "fixtures/osv_gold/safe.json"


@pytest.fixture
def ref_driver():
    drv = canon_refresh.reference_refresh_driver_from_env()
    if drv is None:
        pytest.skip("sentry-reference backend not reachable")
    yield drv
    drv.close()


def _osv_count(drv, snapshot_id):
    with drv.session(database=canon_refresh.REFERENCE_DB) as s:
        return s.run("MATCH (v:OsvVuln {snapshot_id:$s}) RETURN count(v) AS n",
                     s=snapshot_id).single()["n"]


def _cleanup(drv, snapshot_id):
    with drv.session(database=canon_refresh.REFERENCE_DB) as s:
        s.run("MATCH (n {snapshot_id:$s}) DETACH DELETE n", s=snapshot_id)


def _capture_copy(tmp_path, src):
    dst = tmp_path / "osv.json"
    dst.write_text(Path(src).read_text())
    return str(dst)


def test_vuln_capture_fires(ref_driver, monkeypatch, tmp_path):
    scan_id = "canon-refresh-gate-vuln"
    snap = f"osv-{scan_id}"
    _cleanup(ref_driver, snap)
    try:
        monkeypatch.setattr(canon_refresh, "run_osv_scanner",
                            lambda *a, **k: _capture_copy(tmp_path, VULN))
        result = canon_refresh.refresh_canon(ref_driver, scan_id, "unused-sbom")
        assert result is not None and result["osv_vulns"] >= 1
        assert _osv_count(ref_driver, snap) >= 1   # FIRES: canon populated under the per-scan snapshot
    finally:
        _cleanup(ref_driver, snap)


def test_safe_capture_silent(ref_driver, monkeypatch, tmp_path):
    scan_id = "canon-refresh-gate-safe"
    snap = f"osv-{scan_id}"
    _cleanup(ref_driver, snap)
    try:
        monkeypatch.setattr(canon_refresh, "run_osv_scanner",
                            lambda *a, **k: _capture_copy(tmp_path, SAFE))
        result = canon_refresh.refresh_canon(ref_driver, scan_id, "unused-sbom")
        assert result is None or result["osv_vulns"] == 0   # SILENT
        assert _osv_count(ref_driver, snap) == 0
    finally:
        _cleanup(ref_driver, snap)
