"""G-CATALOG-CS-TAINT — C# taint, captured-CPG both-polarity (catalog-breadth Phase 4).

Proves the Java Tier-2 taint MACHINERY works for C# purely by adding catalog DATA to
dispatch/catalog_data/csharp_taint.py — no new verdict, no engine change. Command injection: tainted
input from `Console.ReadLine()` flows into `Process.Start(input)` (dangerous_arg=1). csharpsrc2cpg fully
resolves the source to `System.Console.ReadLine` (SOURCE keys on that resolved mfn) but leaves the sink's
namespace unresolved (`<unresolvedNamespace>.Start`), so the SINK matches on the call-site regex callee
`Process.Start`. Over committed csharpsrc2cpg exports (fixtures/csharp_taint_gold/) driven through the
production path (driver.findings_for_captured_cpg), the VULNERABLE export FIRES reachable_tainted_sink and
the SAFE export (a constant command; the source never reaches it) stays SILENT. Fail-closed (pytest.fail)
until capture.sh has produced the fixtures.

SIMPLIFIED-SOURCE NOTE (spike, blueprint §4/§5a): the source is single-level `Console.ReadLine()` (a real
attacker-controlled stdin read), chosen to produce a clean FLOWS_TO; realistic ASP.NET `Request.Query[...]`
multi-level sources / method-parameter sources need the separate collapse_flows / param-source engine task
(out of scope). This gate certifies the taint MACHINERY generalizes to C#.

Falsify: drop `Process.Start` from csharp_taint.SINKS -> the vulnerable export goes SILENT (gate goes RED
for the right reason).
"""
from pathlib import Path

import pytest

from dispatch import driver

_FIX = Path(__file__).resolve().parents[1] / "fixtures" / "csharp_taint_gold"

_CASES = [
    ("cmdi", "cmdi_vulnerable", "cmdi_safe"),
]
_IDS = [c[0] for c in _CASES]


def _fires(fixture: str) -> bool:
    gp = _FIX / f"{fixture}.graphson.json"
    if not gp.exists():
        pytest.fail(f"missing fixture {fixture}; run fixtures/csharp_taint_gold/capture.sh")
    findings = driver.findings_for_captured_cpg(str(gp), sbom=None)
    return any(f.finding_type == "reachable_tainted_sink" for f in findings)


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_vulnerable_fires(label, vuln, safe):
    assert _fires(vuln) is True, f"{label}: vulnerable export did not FIRE"


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_safe_silent(label, vuln, safe):
    assert _fires(safe) is False, f"{label}: safe export wrongly FIRED"
