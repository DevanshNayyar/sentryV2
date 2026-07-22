"""Gate G-TAINT-INTERPROC-E2E — cross-method (interprocedural) taint, captured-CPG both-polarity.

The v2 taint capability was intraprocedural-only; real controller->service flows cross a method
boundary. This gate proves the §11 interprocedural stitch: a tainted request param computed in a
caller (`handle`) is passed as an argument to a callee (`run`) whose body reaches the sink.

Over committed 2-method javasrc captures (fixtures/java_tier2_gold/interproc_*), driven through the
production path, the VULNERABLE export (the caller passes a concatenated SQL string across the
boundary) FIRES reachable_tainted_sink via a cross-method `inferred` FLOWS_TO; the SAFE export (the
caller passes the raw value which the callee binds as a JDBC parameter — taint reaches arg 2, not
the query string arg 1) stays SILENT. The arg-position discriminator holds ACROSS the boundary.
Fail-closed (pytest.fail) until capture.sh has produced the fixtures.
"""
from pathlib import Path

import pytest

from dispatch import driver

_FIX = Path(__file__).resolve().parents[1] / "fixtures" / "java_tier2_gold"


def _fires(fixture: str) -> bool:
    gp = _FIX / fixture
    if not gp.exists():
        pytest.fail(f"missing fixture {fixture}; run fixtures/java_tier2_gold/capture.sh")
    findings = driver.findings_for_captured_cpg(str(gp), sbom=None)
    return any(f.finding_type == "reachable_tainted_sink" for f in findings)


def test_interproc_vulnerable_fires():
    assert _fires("interproc_vulnerable.graphson.json") is True


def test_interproc_safe_silent():
    assert _fires("interproc_safe.graphson.json") is False
