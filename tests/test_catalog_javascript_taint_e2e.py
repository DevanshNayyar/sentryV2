"""G-CATALOG-JS-TAINT — JavaScript taint, captured-CPG both-polarity (catalog-breadth Phase 3).

Proves the Java Tier-2 taint MACHINERY (FLOWS_TO collapse + reachable_tainted_sink + the driver
binding) works for JavaScript purely by adding catalog DATA to dispatch/catalog_data/javascript_taint.py
— no new verdict, no engine change. Command injection: a tainted request value flows into
`child_process.exec(cmd)` (dangerous_arg=1 — a free-standing call, so its first positional argument is
ARGUMENT_INDEX 1). jssrc2cpg resolves the sink call's method_full_name to `child_process:exec` (candidate
head `child_process.exec`). Over committed jssrc2cpg exports (fixtures/javascript_taint_gold/) driven
through the production path (driver.findings_for_captured_cpg), the VULNERABLE export FIRES
reachable_tainted_sink and the SAFE export (a constant in the command arg; the source never reaches it)
stays SILENT. Fail-closed (pytest.fail) until capture.sh has produced the fixtures.

SIMPLIFIED-SOURCE NOTE (spike, blueprint §4/§5a): the source is written single-level `req.get('cmd')`
(a real Express header accessor, attacker-controlled) rather than the multi-level `req.query.cmd` chain,
consistent with the known collapse_flows gap for multi-level chains. This gate certifies the taint
MACHINERY generalizes to JavaScript, not realistic Express query coverage.

Falsify: drop `child_process.exec` from javascript_taint.SINKS -> the vulnerable export goes SILENT
(gate goes RED for the right reason).
"""
from pathlib import Path

import pytest

from dispatch import driver

_FIX = Path(__file__).resolve().parents[1] / "fixtures" / "javascript_taint_gold"

_CASES = [
    ("cmdi", "cmdi_vulnerable", "cmdi_safe"),
]
_IDS = [c[0] for c in _CASES]


def _fires(fixture: str) -> bool:
    gp = _FIX / f"{fixture}.graphson.json"
    if not gp.exists():
        pytest.fail(f"missing fixture {fixture}; run fixtures/javascript_taint_gold/capture.sh")
    findings = driver.findings_for_captured_cpg(str(gp), sbom=None)
    return any(f.finding_type == "reachable_tainted_sink" for f in findings)


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_vulnerable_fires(label, vuln, safe):
    assert _fires(vuln) is True, f"{label}: vulnerable export did not FIRE"


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_safe_silent(label, vuln, safe):
    assert _fires(safe) is False, f"{label}: safe export wrongly FIRED"
