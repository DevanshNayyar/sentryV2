"""Gate G-TAINT-SQLI-E2E — SQLi taint, captured-CPG end-to-end (the CI-repeatable, no-Joern proof).

Over committed javasrc2cpg exports (fixtures/java_tier2_gold/, capture.sh prerequisite) driven
through the SAME production path a live scan uses (project_graphson -> JoernCpgAdapter.normalize ->
correlate -> run_verdicts), the VULNERABLE SQLi export (tainted request param concatenated into the
query string) FIRES reachable_tainted_sink; the SAFE export (parameterized, the value bound as a
JDBC parameter) stays SILENT. Exercises the FLOWS_TO collapse + the arg-position discriminator +
reachability together on real Joern output. Fail-closed (pytest.fail) until capture.sh has run.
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


def test_sqli_vulnerable_fires():
    assert _fires("sqli_vulnerable.graphson.json") is True


def test_sqli_safe_silent():
    assert _fires("sqli_safe.graphson.json") is False
