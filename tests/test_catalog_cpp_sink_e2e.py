"""G-CATALOG-CPP-SINK — C++ sink-catalog, captured-CPG both-polarity (catalog-breadth Phase 3).

Proves the sink-catalog machinery works for C++ purely by adding catalog data
(dispatch/catalog_data/cpp_sinks.py), using the SYMBOL-presence dangerous-function pattern (a bare
SinkSpec, no is_safe) — a CWE-676 unbounded format write: any reachable `sprintf` is a finding, while
the bounded `snprintf` is a different, uncatalogued symbol. The c2cpg frontend (shared with C) parses
the .cpp fixture; the stdlib call's namespace is unresolved (`<unresolvedNamespace>.sprintf`) so the
match resolves via the call-site regex callee `sprintf` (driver dual-signal candidate set). Over
committed c2cpg exports (fixtures/cpp_sink_gold/), the VULNERABLE export (`sprintf(...)`) FIRES
reachable_dangerous_sink and the SAFE export (`snprintf(...)`) stays SILENT. This is a DISTINCT sink
from catalog.c.sink (strcpy) — real added C/C++ coverage, not a duplicate. Fail-closed until capture.

Falsify: remove the C++ entry (SINKS drops `sprintf`) -> the vulnerable export goes SILENT (gate goes
RED for the right reason — the FIRE is attributable to THIS entry).
"""
from pathlib import Path

import pytest

from dispatch import driver

_FIX = Path(__file__).resolve().parents[1] / "fixtures" / "cpp_sink_gold"

_CASES = [
    ("dangerous-fn", "danger_vulnerable", "danger_safe"),
]
_IDS = [c[0] for c in _CASES]


def _fires(fixture: str) -> bool:
    gp = _FIX / f"{fixture}.graphson.json"
    if not gp.exists():
        pytest.fail(f"missing fixture {fixture}; run fixtures/cpp_sink_gold/capture.sh")
    findings = driver.findings_for_captured_cpg(str(gp), sbom=None)
    return any(f.finding_type == "reachable_dangerous_sink" for f in findings)


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_vulnerable_fires(label, vuln, safe):
    assert _fires(vuln) is True, f"{label}: vulnerable export did not FIRE"


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_safe_silent(label, vuln, safe):
    assert _fires(safe) is False, f"{label}: safe export wrongly FIRED"
