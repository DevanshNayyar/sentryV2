"""G-CATALOG-C-SINK — C sink-catalog, captured-CPG both-polarity (catalog-breadth Phase 3).

Proves the sink-catalog machinery works for C purely by adding catalog data
(dispatch/catalog_data/c_sinks.py), using the SYMBOL-presence dangerous-function pattern (a bare
SinkSpec, no is_safe) — a CWE-676 "use of a potentially dangerous function": any reachable call to
the unbounded `strcpy` is a finding, while the bounded `strncpy` is a different, uncatalogued symbol.
c2cpg resolves the stdlib call to the bare name `strcpy`. Over committed c2cpg exports
(fixtures/c_sink_gold/), the VULNERABLE export (`strcpy(dst, src)`) FIRES reachable_dangerous_sink and
the SAFE export (`strncpy(dst, src, n)`) stays SILENT. Fail-closed (pytest.fail) until capture.sh ran.

Falsify: remove the C entry (SINKS drops `strcpy`) -> the vulnerable export goes SILENT (gate goes
RED for the right reason — the FIRE is attributable to THIS entry).
"""
from pathlib import Path

import pytest

from dispatch import driver

_FIX = Path(__file__).resolve().parents[1] / "fixtures" / "c_sink_gold"

_CASES = [
    ("dangerous-fn", "danger_vulnerable", "danger_safe"),
]
_IDS = [c[0] for c in _CASES]


def _fires(fixture: str) -> bool:
    gp = _FIX / f"{fixture}.graphson.json"
    if not gp.exists():
        pytest.fail(f"missing fixture {fixture}; run fixtures/c_sink_gold/capture.sh")
    findings = driver.findings_for_captured_cpg(str(gp), sbom=None)
    return any(f.finding_type == "reachable_dangerous_sink" for f in findings)


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_vulnerable_fires(label, vuln, safe):
    assert _fires(vuln) is True, f"{label}: vulnerable export did not FIRE"


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_safe_silent(label, vuln, safe):
    assert _fires(safe) is False, f"{label}: safe export wrongly FIRED"
