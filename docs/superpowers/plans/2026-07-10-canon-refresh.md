# Canon Refresh (Spec A) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Every `sentry scan` additively refreshes the OSV canon in `sentry-reference` (snapshot `osv-<scan_id>`) for the deps it found, via syft SBOM → osv-scanner → the existing `osv_scan` ingester, written AS `reference_refresh_user`.

**Architecture:** Two fail-silent, env-gated steps mirroring `_maybe_persist`: `_generate_sbom` (syft → `<root>/sbom.json`, feeding both the dep collector and osv-scanner) and `_maybe_refresh_canon` (osv-scanner → `osv_scan.collect(snapshot="osv-<scan_id>")` → `system_store.write_batch(database="sentry-reference")`). The in-memory verdict path is untouched; nothing here writes a Finding or decides a verdict.

**Tech Stack:** Python 3.14, Neo4j 5.26 (neo4j driver), syft, osv-scanner, pytest (`-m neo4j` marker).

## Global Constraints

- **No `schema.json` change, no `schema_version` bump** — every label/edge already exists.
- **Fail-silent, additive:** no step may raise into `scan()`; a scan still runs with zero infra (no-db gates/CI green).
- **Wall (§0):** writes only reference FACTS AS `reference_refresh_user`; never a Finding, never a verdict.
- **Gate registration + approval are the owner's acts (§2/§1)** — the build writes the test files and the `gate_registry.yaml` *snippet*, but does NOT register or approve.
- Env gates default **ON** (`SENTRY_REFRESH_CANON`), `0/false/no` disables. Bounded subprocess timeouts.
- Run gates via the venv: `.venv/bin/python -m pytest …`.
- Commits: no Claude attribution trailers.

## File Structure

- `collectors/sbom_generate.py` (NEW) — syft SBOM generation (LIVE tool wrapper).
- `collectors/canon_refresh.py` (NEW) — reference driver + osv-scanner run + write to sentry-reference.
- `dispatch/driver.py` (MODIFY) — `_resolve_sbom` calls `_generate_sbom`; add `_maybe_refresh_canon`; `ScanResult.canon_refreshed`.
- `dispatch/cli.py` (MODIFY) — emit `canon_refreshed`.
- `tests/test_sbom_generate.py` (NEW) — no-db unit.
- `tests/test_canon_refresh_unit.py` (NEW) — no-db unit (refresh_canon write shape).
- `tests/test_canon_refresh_wiring.py` (NEW) — no-db fail-silent/env-gate.
- `tests/test_canon_refresh_roundtrip_e2e.py` (NEW) — neo4j both-polarity gate `G-CANON-REFRESH-ROUNDTRIP-E2E`.

---

### Task 1: `collectors/sbom_generate.py` — syft SBOM generation

**Files:**
- Create: `collectors/sbom_generate.py`
- Test: `tests/test_sbom_generate.py`

**Interfaces:**
- Produces: `generate_sbom(root: str, *, timeout: int = 300) -> str | None` — returns `<root>/sbom.json`, generating with syft if absent; idempotent; fail-silent (`None` if syft missing / non-zero / timeout).

- [ ] **Step 1: Write the failing test**

```python
# tests/test_sbom_generate.py
import os
import sbom_generate


def test_existing_sbom_is_returned_without_running_syft(tmp_path, monkeypatch):
    dst = tmp_path / "sbom.json"
    dst.write_text("{}")
    monkeypatch.setattr(sbom_generate.subprocess, "run",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not run syft")))
    assert sbom_generate.generate_sbom(str(tmp_path)) == str(dst)


def test_syft_absent_returns_none(tmp_path, monkeypatch):
    monkeypatch.setattr(sbom_generate.shutil, "which", lambda _n: None)
    assert sbom_generate.generate_sbom(str(tmp_path)) is None


def test_syft_writes_file_returns_path(tmp_path, monkeypatch):
    dst = str(tmp_path / "sbom.json")
    monkeypatch.setattr(sbom_generate.shutil, "which", lambda _n: "/usr/bin/syft")

    class _R:
        returncode = 0

    def _fake_run(cmd, **k):
        open(dst, "w").write('{"bomFormat":"CycloneDX"}')  # syft "wrote" the file
        return _R()

    monkeypatch.setattr(sbom_generate.subprocess, "run", _fake_run)
    assert sbom_generate.generate_sbom(str(tmp_path)) == dst
```

- [ ] **Step 2: Run to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_sbom_generate.py -v`
Expected: FAIL (`ModuleNotFoundError: sbom_generate`).

- [ ] **Step 3: Write minimal implementation**

```python
# collectors/sbom_generate.py
"""Generate a CycloneDX SBOM for a repo via syft, so the dependency_collector AND osv-scanner
share ONE dependency source of truth. Wraps syft as a LIVE tool (like drive_joern): fail-silent,
bounded timeout, idempotent. Writes <root>/sbom.json (CycloneDX); returns the path or None."""
from __future__ import annotations

import os
import shutil
import subprocess

SBOM_NAME = "sbom.json"
SYFT_TIMEOUT = 300


def generate_sbom(root: str, *, timeout: int = SYFT_TIMEOUT) -> str | None:
    """Return <root>/sbom.json (CycloneDX), generating it with syft if absent. Idempotent (an
    existing file is returned as-is). Fail-silent: syft missing / non-zero / timeout -> None ->
    honest absence (no Dependency facts, no canon)."""
    dst = os.path.join(root, SBOM_NAME)
    if os.path.isfile(dst):
        return dst
    if shutil.which("syft") is None:
        return None
    try:
        r = subprocess.run(["syft", root, "-o", f"cyclonedx-json={dst}"],
                           capture_output=True, text=True, timeout=timeout)
    except Exception:
        return None
    if r.returncode != 0 or not os.path.isfile(dst):
        return None
    return dst
```

- [ ] **Step 4: Run to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_sbom_generate.py -v`
Expected: PASS (3 tests).

- [ ] **Step 5: Commit**

```bash
git add collectors/sbom_generate.py tests/test_sbom_generate.py
git commit -m "collectors: syft SBOM generation (sbom_generate), fail-silent LIVE-tool wrapper"
```

---

### Task 2: `collectors/canon_refresh.py` — osv-scanner run + write to sentry-reference

**Files:**
- Create: `collectors/canon_refresh.py`
- Test: `tests/test_canon_refresh_unit.py`

**Interfaces:**
- Consumes: `osv_scan.collect(json_path, *, snapshot_id)`, `system_store.write_batch(driver, batch, database)`.
- Produces:
  - `REFERENCE_DB = "sentry-reference"`
  - `reference_refresh_driver_from_env() -> driver | None`
  - `run_osv_scanner(sbom_path: str, *, timeout: int = 300) -> str | None` (path to JSON report; LIVE tool)
  - `refresh_canon(driver, scan_id: str, sbom_path: str) -> dict | None` (`{"osv_vulns","ranges","cves","snapshot_id"}`)

- [ ] **Step 1: Write the failing test**

```python
# tests/test_canon_refresh_unit.py
import canon_refresh


def test_refresh_canon_writes_under_per_scan_snapshot(monkeypatch):
    # neutralize the LIVE osv-scanner: hand refresh_canon the committed vuln capture directly
    monkeypatch.setattr(canon_refresh, "run_osv_scanner",
                        lambda *a, **k: "fixtures/osv_gold/vuln.json")

    captured = {}

    def _fake_write_batch(driver, batch, database):
        captured["database"] = database
        captured["labels"] = sorted({n.label for n in batch["nodes"]})

    monkeypatch.setattr(canon_refresh.system_store, "write_batch", _fake_write_batch)

    result = canon_refresh.refresh_canon(object(), "scan123", "unused")
    assert captured["database"] == "sentry-reference"
    assert "OsvVuln" in captured["labels"]
    assert result["snapshot_id"] == "osv-scan123"
    assert result["osv_vulns"] >= 1


def test_no_report_returns_none(monkeypatch):
    monkeypatch.setattr(canon_refresh, "run_osv_scanner", lambda *a, **k: None)
    assert canon_refresh.refresh_canon(object(), "scan123", "unused") is None
```

Note: `run_osv_scanner` is patched to return the fixture path; `refresh_canon` must therefore NOT unlink a path it did not create — see Step 3 (it only unlinks temp files produced by `run_osv_scanner`, and here `write_batch` is faked, so no unlink of the fixture occurs because we short-circuit unlink to temp only). To be safe the impl guards unlink to files under the system temp dir.

- [ ] **Step 2: Run to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_canon_refresh_unit.py -v`
Expected: FAIL (`ModuleNotFoundError: canon_refresh`).

- [ ] **Step 3: Write minimal implementation**

```python
# collectors/canon_refresh.py
"""Scan-driven OSV canon refresh: run osv-scanner on the scan's SBOM, normalize its advisories
through the CERTIFIED osv_scan ingester, and write them into sentry-reference under a per-scan
snapshot (osv-<scan_id>) AS reference_refresh_user (canon's ONLY writer, Doc 3 §7).

ADDITIVE + fail-silent (mirrors collectors/graph_persist.py): the in-memory verdict path never
depends on it. Decides no verdict and writes no Finding — it lands REFERENCE FACT (what OSV knows),
never a verdict (what it means); the dependency<->advisory join stays the verdict's job (Spec B)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile

import osv_scan
import system_store

REFERENCE_DB = "sentry-reference"
OSV_TIMEOUT = 300
_TMP = tempfile.gettempdir()


def reference_refresh_driver_from_env():
    """A reference_refresh_role Neo4j driver from env (NEO4J_URI / REFERENCE_REFRESH_USER /
    REFERENCE_REFRESH_PASSWORD, dev defaults matching infra/init), or None if neo4j is absent /
    the backend is parked. Identity = reference_refresh_user (WRITE on sentry-reference only)."""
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
    unparseable/empty output as failure."""
    if shutil.which("osv-scanner") is None or not os.path.isfile(sbom_path):
        return None
    try:
        r = subprocess.run(["osv-scanner", "--format", "json", "--sbom", sbom_path],
                           capture_output=True, text=True, timeout=timeout)
    except Exception:
        return None
    out = (r.stdout or "").strip()
    if not out:
        return None
    try:
        json.loads(out)
    except Exception:
        return None
    fd, path = tempfile.mkstemp(suffix=".osv.json")
    with os.fdopen(fd, "w") as f:
        f.write(out)
    return path


def refresh_canon(driver, scan_id: str, sbom_path: str) -> dict | None:
    """Land the scan's OSV advisories in sentry-reference under snapshot osv-<scan_id>. Returns
    {"osv_vulns","ranges","cves","snapshot_id"} or None (no report / nothing to write)."""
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
```

- [ ] **Step 4: Run to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_canon_refresh_unit.py -v`
Expected: PASS (2 tests).

- [ ] **Step 5: Commit**

```bash
git add collectors/canon_refresh.py tests/test_canon_refresh_unit.py
git commit -m "collectors: canon_refresh (osv-scanner -> osv_scan -> sentry-reference AS reference_refresh_user)"
```

---

### Task 3: Wire into `driver` + `cli` (SBOM generation + `_maybe_refresh_canon`)

**Files:**
- Modify: `dispatch/driver.py` (`_resolve_sbom` ~245; `ScanResult` ~1171; `scan` ~1288; add `_maybe_refresh_canon` next to `_maybe_persist` ~1297)
- Modify: `dispatch/cli.py` (~54, JSON output)
- Test: `tests/test_canon_refresh_wiring.py`

**Interfaces:**
- Consumes: `sbom_generate.generate_sbom`, `canon_refresh.reference_refresh_driver_from_env`, `canon_refresh.refresh_canon`.
- Produces: `driver._maybe_refresh_canon(ctx) -> dict | None`; `ScanResult.canon_refreshed`.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_canon_refresh_wiring.py
"""Fail-silent + env-gate contract for driver._maybe_refresh_canon (scan -> sentry-reference)."""
import driver
import canon_refresh
import sbom_generate


class _Ctx:
    root = "/nonexistent/repo"
    scan_id = "wiretest"


def _boom(*_a, **_k):
    raise AssertionError("must not be reached")


def test_env_gate_off_skips_before_sbom(monkeypatch):
    monkeypatch.setenv("SENTRY_REFRESH_CANON", "0")
    monkeypatch.setattr(sbom_generate, "generate_sbom", _boom)
    assert driver._maybe_refresh_canon(_Ctx()) is None


def test_no_sbom_skips(monkeypatch):
    monkeypatch.setenv("SENTRY_REFRESH_CANON", "1")
    monkeypatch.setattr(sbom_generate, "generate_sbom", lambda *_a, **_k: None)
    monkeypatch.setattr(canon_refresh, "reference_refresh_driver_from_env", _boom)
    assert driver._maybe_refresh_canon(_Ctx()) is None


def test_backend_parked_skips(monkeypatch):
    monkeypatch.setenv("SENTRY_REFRESH_CANON", "1")
    monkeypatch.setattr(sbom_generate, "generate_sbom", lambda *_a, **_k: "/tmp/sbom.json")
    monkeypatch.setattr(canon_refresh, "reference_refresh_driver_from_env", lambda: None)
    assert driver._maybe_refresh_canon(_Ctx()) is None


def test_refresh_error_never_fails_scan(monkeypatch):
    monkeypatch.setenv("SENTRY_REFRESH_CANON", "1")
    monkeypatch.setattr(sbom_generate, "generate_sbom", lambda *_a, **_k: "/tmp/sbom.json")

    class _Drv:
        closed = False

        def close(self):
            self.closed = True

    drv = _Drv()
    monkeypatch.setattr(canon_refresh, "reference_refresh_driver_from_env", lambda: drv)
    monkeypatch.setattr(canon_refresh, "refresh_canon",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    assert driver._maybe_refresh_canon(_Ctx()) is None
    assert drv.closed is True
```

- [ ] **Step 2: Run to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_canon_refresh_wiring.py -v`
Expected: FAIL (`AttributeError: module 'driver' has no attribute '_maybe_refresh_canon'`).

- [ ] **Step 3: Implement — edit `dispatch/driver.py`**

3a. `_resolve_sbom` (replace the body) — generate the SBOM when no explicit arg:

```python
def _resolve_sbom(ctx: ScanContext, args: dict):
    """The SBOM the dependency_collector parses. When no explicit sbom_path is supplied, generate
    one with syft (the documented raw-tool run) so real repos get :Dependency facts AND osv-scanner
    input; fail-silent -> conventional path (honest absence)."""
    if args.get("sbom_path"):
        return args["sbom_path"]
    import sbom_generate
    return sbom_generate.generate_sbom(ctx.root) or os.path.join(ctx.root, "sbom.json")
```

3b. `ScanResult` — add the field after `persisted`:

```python
    canon_refreshed: dict | None = None  # {"osv_vulns","ranges","cves","snapshot_id"} iff the OSV
                                         # canon was refreshed into sentry-reference this scan; None
                                         # when disabled/parked (ADDITIVE — never gates the verdict).
```

3c. `_maybe_refresh_canon` — add immediately after `_maybe_persist`:

```python
def _maybe_refresh_canon(ctx) -> dict | None:
    """Refresh the OSV canon for this scan's deps into sentry-reference (snapshot osv-<scan_id>),
    ADDITIVE + fail-silent (mirrors _maybe_persist): never fails a scan, never gates a verdict
    (§0). Skipped when SENTRY_REFRESH_CANON is 0/false/no. Writes AS reference_refresh_user."""
    if os.environ.get("SENTRY_REFRESH_CANON", "1").lower() in ("0", "false", "no"):
        return None
    try:
        import sbom_generate
        import canon_refresh
        sbom = sbom_generate.generate_sbom(ctx.root)
        if sbom is None:
            return None
        drv = canon_refresh.reference_refresh_driver_from_env()
        if drv is None:
            return None
        try:
            return canon_refresh.refresh_canon(drv, ctx.scan_id, sbom)
        finally:
            drv.close()
    except Exception as exc:  # best-effort: log to stderr, never fail the scan
        import sys
        print(f"sentry: canon refresh skipped ({exc.__class__.__name__}: {exc})", file=sys.stderr)
        return None
```

3d. `scan()` — compute + thread the field (edit the `return ScanResult(...)` block):

```python
    persisted = _maybe_persist(graph)          # land the graph in sentry-system if reachable
    canon_refreshed = _maybe_refresh_canon(ctx) # refresh the OSV canon in sentry-reference if reachable
    return ScanResult(
        scan_id=ctx.scan_id, commit_sha=ctx.commit_sha,
        findings=tuple(findings), node_count=len(graph.nodes), edge_count=len(graph.edges),
        graph=graph, persisted=persisted, canon_refreshed=canon_refreshed)
```

3e. `dispatch/cli.py` — add to the JSON dict (after `"persisted": result.persisted,`):

```python
            "canon_refreshed": result.canon_refreshed,  # {"osv_vulns",...} iff canon refreshed
```

- [ ] **Step 4: Run to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_canon_refresh_wiring.py -v`
Expected: PASS (4 tests).

- [ ] **Step 5: Commit**

```bash
git add dispatch/driver.py dispatch/cli.py tests/test_canon_refresh_wiring.py
git commit -m "driver: wire syft SBOM generation + _maybe_refresh_canon (fail-silent, SENTRY_REFRESH_CANON)"
```

---

### Task 4: Neo4j both-polarity round-trip gate `G-CANON-REFRESH-ROUNDTRIP-E2E`

**Files:**
- Test: `tests/test_canon_refresh_roundtrip_e2e.py`
- Fixtures reused: `fixtures/osv_gold/vuln.json` (pyyaml 5.3.1 → PYSEC-2021-142) + `fixtures/osv_gold/safe.json` (pyyaml 6.0.1 → empty)

**Interfaces:**
- Consumes: `canon_refresh.refresh_canon`, `canon_refresh.reference_refresh_driver_from_env`, `canon_refresh.REFERENCE_DB`.

- [ ] **Step 1: Write the gate (both polarities)**

```python
# tests/test_canon_refresh_roundtrip_e2e.py
"""G-CANON-REFRESH-ROUNDTRIP-E2E — a scan's OSV advisories refresh into sentry-reference under
snapshot osv-<scan_id> AS reference_refresh_user, both polarities over committed osv-scanner
captures. osv-scanner is a LIVE tool, NEUTRALIZED here (like drive_joern): run_osv_scanner is
patched to return a COPY of the committed capture (never the fixture itself — refresh_canon may
unlink its input)."""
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
    monkeypatch.setattr(canon_refresh, "run_osv_scanner",
                        lambda *a, **k: _capture_copy(tmp_path, VULN))
    result = canon_refresh.refresh_canon(ref_driver, scan_id, "unused-sbom")
    assert result is not None and result["osv_vulns"] >= 1
    assert _osv_count(ref_driver, snap) >= 1   # FIRES: canon populated under the per-scan snapshot
    _cleanup(ref_driver, snap)


def test_safe_capture_silent(ref_driver, monkeypatch, tmp_path):
    scan_id = "canon-refresh-gate-safe"
    snap = f"osv-{scan_id}"
    _cleanup(ref_driver, snap)
    monkeypatch.setattr(canon_refresh, "run_osv_scanner",
                        lambda *a, **k: _capture_copy(tmp_path, SAFE))
    result = canon_refresh.refresh_canon(ref_driver, scan_id, "unused-sbom")
    assert result is None or result["osv_vulns"] == 0   # SILENT
    assert _osv_count(ref_driver, snap) == 0
    _cleanup(ref_driver, snap)
```

- [ ] **Step 2: Run the gate (Neo4j must be up)**

Run: `docker compose -f infra/docker-compose.yml up -d && .venv/bin/python -m pytest tests/test_canon_refresh_roundtrip_e2e.py -v`
Expected: PASS (2 tests) — vuln FIRES, safe SILENT.

- [ ] **Step 3: Falsify (prove it can go RED)**

Temporarily break the write in `canon_refresh.refresh_canon` (e.g. change `database=REFERENCE_DB` to a bogus db, or `snapshot_id = f"WRONG-{scan_id}"`), re-run: `test_vuln_capture_fires` must FAIL (`_osv_count == 0`). Restore via Edit (NOT `git checkout` — the file is committed but restore the exact edit), clear pycache (`find . -name __pycache__ -type d -exec rm -rf {} +`), re-run: PASS.

- [ ] **Step 4: Commit + write the registry snippet (for the owner)**

```bash
git add tests/test_canon_refresh_roundtrip_e2e.py
git commit -m "test: G-CANON-REFRESH-ROUNDTRIP-E2E both-polarity gate (vuln FIRES / safe SILENT) AS reference_refresh_user"
```

Write `scratchpad/canon_refresh_registry_snippet.yaml` for the owner to append to `gate_registry.yaml` (owner registers, §2):

```yaml
  - id: G-CANON-REFRESH-ROUNDTRIP-E2E
    selector: 'tests/test_canon_refresh_roundtrip_e2e.py'
    runs_without_db: false
    marker: neo4j
    covers: [<owner picks the reference-partition invariant, e.g. INV-PART-REF>]
    asserts: >
      A scan's OSV advisories refresh into sentry-reference under snapshot osv-<scan_id> AS
      reference_refresh_user, both polarities over committed osv-scanner captures (osv_gold
      vuln.json FIRES: OsvVuln present under the snapshot; safe.json SILENT: none).
    pass_when: "vuln capture writes >=1 OsvVuln under osv-<scan_id> AND safe capture writes 0"
```

---

### Task 5: Regression + live end-to-end demonstration

**Files:** none (verification only)

- [ ] **Step 1: Full no-DB suite stays green**

Run: `find . -name __pycache__ -type d -exec rm -rf {} + ; .venv/bin/python -m pytest -m "not neo4j" -q`
Expected: all pass (the pre-existing count + the new no-db tests), zero regressions. Paste the tail.

- [ ] **Step 2: Live end-to-end — a real scan populates the canon**

```bash
mkdir -p scratchpad/vulndemo && printf 'pyyaml==5.3.1\n' > scratchpad/vulndemo/requirements.txt
SENTRY_REFRESH_CANON=1 ./sentry scan scratchpad/vulndemo | python -c "import sys,json; d=json.load(sys.stdin); print('scan_id',d['scan_id']); print('canon_refreshed',d['canon_refreshed'])"
```
Expected: `canon_refreshed` is non-null with `osv_vulns >= 1` and `snapshot_id == osv-<scan_id>`.

- [ ] **Step 3: Query the canon back (proves it landed)**

```bash
SID=<scan_id from step 2>
docker exec sentry-neo4j cypher-shell -u reference_refresh_user -p reference_refresh_pw_changeme -d sentry-reference --format plain \
  "MATCH (v:OsvVuln {snapshot_id:'osv-$SID'})-[:ALIASES_CVE]->(c:Cve) RETURN v.osv_id, c.cve_id;"
```
Expected: rows including the PyYAML advisory + its CVE alias, under `osv-<scan_id>`.

- [ ] **Step 4: Report to owner**

Summarize: files added, gates (no-db counts + the neo4j gate green + falsified), the live scan's `scan_id` / `canon_refreshed`, and the registry snippet path. STOP for the owner to register `G-CANON-REFRESH-ROUNDTRIP-E2E` + approve (§1/§2). Note what Spec B unblocks next (`G-GRAPH-PURL-MATCH`).

## Self-Review

- **Spec coverage:** §3 data flow → Tasks 1+3; §4 components → Tasks 1 (sbom_generate), 2 (canon_refresh), 3 (driver/cli); §6 config (SENTRY_REFRESH_CANON default-on, timeouts) → Tasks 1/2/3; §7 error handling → Tasks 1/2/3 fail-silent tests; §8 testing → Tasks 2/3 (no-db) + 4 (neo4j both-polarity) + 5 (regression + live); "unblocks G-GRAPH-PURL-MATCH" noted in Task 5. Covered.
- **Placeholders:** none — all code is complete. The only deferred value is the `covers:` invariant in the registry snippet, deliberately left for the owner (registration is the owner's act).
- **Type consistency:** `generate_sbom`, `run_osv_scanner`, `refresh_canon`, `reference_refresh_driver_from_env`, `REFERENCE_DB`, `_maybe_refresh_canon`, `ScanResult.canon_refreshed` used consistently across tasks.
- **Build-time verifications (from spec §9):** confirm `syft <root> -o cyclonedx-json=<path>` and `osv-scanner --format json --sbom <file>` flags against installed versions; confirm `system_store.node_key` returns keys for OsvVuln/AffectedRange/Cve (schema-driven — expected). If a flag differs, adjust the single subprocess line; the design is unaffected.
