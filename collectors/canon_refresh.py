"""Scan-driven OSV canon refresh: run osv-scanner on the scan's SBOM, normalize its advisories
through the CERTIFIED osv_scan ingester, and write them into sentry-reference under a per-scan
snapshot (osv-<scan_id>) AS reference_refresh_user (canon's ONLY writer, Doc 3 s7).

ADDITIVE + fail-silent (mirrors collectors/graph_persist.py): the in-memory verdict path never
depends on it. Decides no verdict and writes no Finding — it lands REFERENCE FACT (what OSV knows),
never a verdict (what it means); the dependency<->advisory join stays the verdict's job (Spec B,
verdict_role over sentry-fabric). This module holds no admin credential and no path to a
verdict/system store; it cannot widen the Wall."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile

import osv_scan
import system_store

REFERENCE_DB = "sentry-reference"
OSV_TIMEOUT = 300  # bounded: a slow/offline OSV never adds scan latency (fail-silent -> None)
_TMP = tempfile.gettempdir()


def reference_refresh_driver_from_env():
    """A reference_refresh_role Neo4j driver from env (NEO4J_URI / REFERENCE_REFRESH_USER /
    REFERENCE_REFRESH_PASSWORD, dev defaults matching infra/init), or None if the neo4j package is
    absent OR the backend is parked. Identity = reference_refresh_user (WRITE on sentry-reference
    only, Doc 3 s7) — never admin, never the narrator. This is what makes the refresh ADDITIVE:
    it writes when the backend is UP and silently skips when it is parked."""
    try:
        from neo4j import GraphDatabase
    except Exception:
        return None
    uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
    user = os.environ.get("REFERENCE_REFRESH_USER", "reference_refresh_user")
    password = os.environ.get("REFERENCE_REFRESH_PASSWORD", "reference_refresh_pw_changeme")
    try:
        drv = GraphDatabase.driver(uri, auth=(user, password))
        drv.verify_connectivity()
        return drv
    except Exception:
        return None


def run_osv_scanner(sbom_path: str, *, timeout: int = OSV_TIMEOUT) -> str | None:
    """Run osv-scanner on a CycloneDX SBOM; return a path to its JSON report (or None). LIVE tool
    (neutralized in the gate, like drive_joern). osv-scanner EXITS 1 WHEN IT FINDS VULNS (0 = none),
    so a non-zero rc is NOT a failure — we parse stdout as JSON regardless and only treat
    unparseable/empty output as failure. The report is a temp file the caller owns.

    osv-scanner (v2) recognizes a CycloneDX SBOM by FILENAME CONVENTION (``*.cdx.json``) and rejects
    other names ("Invalid SBOM filename"); ``--sbom`` is deprecated in favor of ``-L``. So the
    conventional ``<root>/sbom.json`` (which feeds the dependency collector unchanged) is STAGED
    under a ``bom.cdx.json`` temp name for the scan, leaving the original untouched."""
    if shutil.which("osv-scanner") is None or not os.path.isfile(sbom_path):
        return None
    staged_dir = tempfile.mkdtemp()
    staged = os.path.join(staged_dir, "bom.cdx.json")
    try:
        shutil.copyfile(sbom_path, staged)
        r = subprocess.run(["osv-scanner", "--format", "json", "-L", staged],
                           capture_output=True, text=True, timeout=timeout)
    except Exception:
        return None
    finally:
        try:
            os.unlink(staged)
            os.rmdir(staged_dir)
        except OSError:
            pass
    out = (r.stdout or "").strip()
    if not out:
        return None
    try:
        json.loads(out)  # validate; osv-scanner rc=1 (vulns found) still yields valid JSON
    except Exception:
        return None
    fd, path = tempfile.mkstemp(suffix=".osv.json")
    with os.fdopen(fd, "w") as f:
        f.write(out)
    return path


def refresh_canon(driver, scan_id: str, sbom_path: str) -> dict | None:
    """Land the scan's OSV advisories in sentry-reference under snapshot osv-<scan_id>. Returns
    {"osv_vulns","ranges","cves","snapshot_id"} or None (no report / nothing to write). Idempotent:
    write_batch MERGEs on NODE KEY, so a re-scan MERGEs and never duplicates."""
    report = run_osv_scanner(sbom_path)
    if report is None:
        return None
    snapshot_id = f"osv-{scan_id}"
    batch = osv_scan.collect(report, snapshot_id=snapshot_id)
    if os.path.dirname(report) == _TMP:   # only remove a temp file WE created, never a fixture
        try:
            os.unlink(report)
        except OSError:
            pass
    system_store.write_batch(driver, batch, database=REFERENCE_DB)
    counts = {"osv_vulns": 0, "ranges": 0, "cves": 0}
    for n in batch["nodes"]:
        if n.label == "OsvVuln":
            counts["osv_vulns"] += 1
        elif n.label == "AffectedRange":
            counts["ranges"] += 1
        elif n.label == "Cve":
            counts["cves"] += 1
    counts["snapshot_id"] = snapshot_id
    return counts
