"""G-CATALOG-RUBY-TAINT — Ruby taint, captured-CPG both-polarity (catalog-breadth Phase 4).

Proves the Java Tier-2 taint MACHINERY works for Ruby purely by adding catalog DATA to
dispatch/catalog_data/ruby_taint.py — no new verdict, no engine change. Command injection: tainted
input from `gets` flows into `system(cmd)` (dangerous_arg=1 — a free-standing Kernel call, so its first
positional arg is ARGUMENT_INDEX 1). rubysrc2cpg resolves both Kernel builtins to `__core.Kernel.gets`
and `__core.Kernel.system` (SPIKE-VERIFIED — the source must key on the resolved mfn `__core.Kernel.gets`,
NOT the bare regex callee `gets`). Over committed rubysrc2cpg exports (fixtures/ruby_taint_gold/) driven
through the production path (driver.findings_for_captured_cpg), the VULNERABLE export FIRES
reachable_tainted_sink and the SAFE export (a constant command; the source never reaches it) stays SILENT.
Fail-closed (pytest.fail) until capture.sh has produced the fixtures.

SIMPLIFIED-SOURCE NOTE (spike, blueprint §4/§5a): the source is single-level `gets` (stdin read — a real
attacker-controlled input for a CLI), chosen to produce a clean FLOWS_TO; realistic Rails `params[:x]`
multi-level sources need the separate collapse_flows engine task (out of scope). This gate certifies the
taint MACHINERY generalizes to Ruby.

Falsify: drop `__core.Kernel.system` from ruby_taint.SINKS -> the vulnerable export goes SILENT
(gate goes RED for the right reason).
"""
from pathlib import Path

import pytest

from dispatch import driver

_FIX = Path(__file__).resolve().parents[1] / "fixtures" / "ruby_taint_gold"

_CASES = [
    ("cmdi", "cmdi_vulnerable", "cmdi_safe"),
]
_IDS = [c[0] for c in _CASES]


def _fires(fixture: str) -> bool:
    gp = _FIX / f"{fixture}.graphson.json"
    if not gp.exists():
        pytest.fail(f"missing fixture {fixture}; run fixtures/ruby_taint_gold/capture.sh")
    findings = driver.findings_for_captured_cpg(str(gp), sbom=None)
    return any(f.finding_type == "reachable_tainted_sink" for f in findings)


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_vulnerable_fires(label, vuln, safe):
    assert _fires(vuln) is True, f"{label}: vulnerable export did not FIRE"


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_safe_silent(label, vuln, safe):
    assert _fires(safe) is False, f"{label}: safe export wrongly FIRED"
