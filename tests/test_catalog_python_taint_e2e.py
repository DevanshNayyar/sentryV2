"""G-CATALOG-PY-CMDI — Python taint, captured-CPG both-polarity (catalog-breadth Phase 1).

The narrow-first proof that the Java Tier-2 taint MACHINERY (FLOWS_TO collapse +
reachable_tainted_sink + the driver binding) works for a SECOND language purely by adding catalog
data — no new verdict, no engine change. Over committed pythonsrc2cpg exports
(fixtures/python_taint_gold/, capture.sh prerequisite) driven through the production path
(driver.findings_for_captured_cpg), the VULNERABLE export (a tainted request value flowing into
os.system's command arg) FIRES reachable_tainted_sink and the SAFE export (a constant in that arg;
the source never reaches it) stays SILENT. Fail-closed (pytest.fail) until capture.sh has produced
the fixtures.

SIMPLIFIED-SOURCE NOTE (spike, blueprint §4/§5a): the source is written single-level
`request.get("cmd")` because pythonsrc's DDG collapses one-level obj.method() calls into FLOWS_TO
but NOT the multi-level `request.args.get()` chain idiomatic to Flask/Django — a known
collectors/joern_adapter.collapse_flows gap tracked as a separate engine task. This gate therefore
certifies the Python taint machinery, NOT realistic Flask multi-level-source coverage.

Falsify: swap the catalog dangerous_arg (os.system 1 -> 0, the `os` receiver not the command) ->
the vulnerable export goes RED (taint no longer reaches the dangerous arg).
"""
from pathlib import Path

import pytest

from dispatch import driver

_FIX = Path(__file__).resolve().parents[1] / "fixtures" / "python_taint_gold"

# (class label, vulnerable fixture, safe fixture) — extended as Phase-2 Python taint classes land.
_CASES = [
    ("cmdi", "cmdi_vulnerable", "cmdi_safe"),
]
_IDS = [c[0] for c in _CASES]


def _fires(fixture: str) -> bool:
    gp = _FIX / f"{fixture}.graphson.json"
    if not gp.exists():
        pytest.fail(f"missing fixture {fixture}; run fixtures/python_taint_gold/capture.sh")
    findings = driver.findings_for_captured_cpg(str(gp), sbom=None)
    return any(f.finding_type == "reachable_tainted_sink" for f in findings)


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_vulnerable_fires(label, vuln, safe):
    assert _fires(vuln) is True, f"{label}: vulnerable export did not FIRE"


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_safe_silent(label, vuln, safe):
    assert _fires(safe) is False, f"{label}: safe export wrongly FIRED"
