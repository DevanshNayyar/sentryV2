"""G-CP-SCAN-E2E — the north star: docling v2.48.3 FIRES / v2.48.4 SILENT, no per-repo code.

The unit wires driver.scan(target) end-to-end behind `sentry scan`. The deterministic no-DB
form of the gate runs over the CAPTURED docling CPG exports (fixtures/docling_cpg/, produced by
capture.sh — a documented prerequisite) via driver.findings_for_captured_cpg(graphson, sbom).
Both polarities + the no-hand-code invariant:
  * FIRE: the vulnerable export yields a 'reachable_dangerous_sink' Finding.
  * SILENT: the patched export yields none.
  * NO PER-REPO HAND-CODE: dispatch/ and verdict/ contain no 'docling'/version literals.
Falsify: any docling-specific branch -> the no-hand-code assert goes RED; a symbol-only sink ->
the patched-SILENT assert goes RED.

The full clone+Joern end-to-end form is `test_scan_docling_full` (marked neo4j; run at acceptance).
RED until dispatch/driver.py::scan / findings_for_captured_cpg exist.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from dispatch import driver  # RED until cp.scan-e2e builds it

_REPO = Path(__file__).resolve().parents[1]
_FIX = _REPO / "fixtures" / "docling_cpg"
_VULN = _FIX / "vulnerable.graphson.json"
_PATCHED = _FIX / "patched.graphson.json"
_SBOM = {"docling-core": "2.48.3"}  # a generic SBOM row; NOT special-cased in code


def _require_capture():
    if not (_VULN.exists() and _PATCHED.exists()):
        pytest.fail("capture the docling_cpg fixture first: ./fixtures/docling_cpg/capture.sh "
                    "(never mark this gate green without the real export — CLAUDE.md §1.3)")


def _finding_types(findings):
    return {f.finding_type for f in findings}


def test_scan_docling_vulnerable_fires():
    _require_capture()
    findings = driver.findings_for_captured_cpg(str(_VULN), _SBOM)
    assert "reachable_dangerous_sink" in _finding_types(findings)


def test_scan_docling_patched_silent():
    _require_capture()
    findings = driver.findings_for_captured_cpg(str(_PATCHED), _SBOM)
    assert "reachable_dangerous_sink" not in _finding_types(findings)


def test_no_per_repo_hand_code():
    banned = re.compile(r"docling|2\.48\.[0-9]", re.IGNORECASE)
    for base in ("dispatch", "verdict"):
        for py in (_REPO / base).rglob("*.py"):
            text = py.read_text(encoding="utf-8", errors="ignore")
            assert not banned.search(text), f"per-repo hand-code found in {py}"
