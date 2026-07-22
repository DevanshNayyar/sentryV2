"""G-CATALOG-PY-TAINT — Python taint BREADTH, captured-CPG both-polarity (catalog-breadth Phase 2).

Extends the Phase-1 cmdi narrow proof (G-CATALOG-PY-CMDI) to more Python taint CLASSES, still purely
by adding catalog DATA to dispatch/catalog_data/python_taint.py — no new verdict, no engine change.
Two classes, one gate:
  * SQL injection — a tainted request value flows into `cursor.execute(q)` (dangerous_arg=1).
  * path traversal — a tainted request value flows into `open(p)` (dangerous_arg=1; `open` is a free
    function so its first positional argument is ARGUMENT_INDEX 1, not 0).
Over committed pythonsrc2cpg exports (fixtures/python_taint_breadth_gold/) driven through the
production path (driver.findings_for_captured_cpg), each VULNERABLE export FIRES reachable_tainted_sink
and each SAFE export (a constant in the dangerous arg; the source never reaches it) stays SILENT.
Fail-closed (pytest.fail) until capture.sh has produced the fixtures.

SIMPLIFIED-SOURCE NOTE (spike, blueprint §4/§5a): the source is written single-level `request.get(...)`
because pythonsrc's DDG collapses one-level obj.method() calls into FLOWS_TO but NOT the multi-level
`request.args.get()` Flask chain — a known collectors/joern_adapter.collapse_flows gap tracked as a
separate engine task. This gate certifies the taint-catalog MACHINERY generalizes to more classes, not
realistic Flask coverage. `cursor.execute` keys on the call-site regex callee (receiver-name dependent,
inherent to pythonsrc dynamic dispatch without type resolution).

Falsify: drop `cursor.execute` (or `open`) from python_taint.SINKS -> the matching vulnerable export
goes SILENT (gate goes RED for the right reason).
"""
from pathlib import Path

import pytest

from dispatch import driver

_FIX = Path(__file__).resolve().parents[1] / "fixtures" / "python_taint_breadth_gold"

_CASES = [
    ("sqli", "sqli_vulnerable", "sqli_safe"),
    ("path-traversal", "path_vulnerable", "path_safe"),
]
_IDS = [c[0] for c in _CASES]


def _fires(fixture: str) -> bool:
    gp = _FIX / f"{fixture}.graphson.json"
    if not gp.exists():
        pytest.fail(f"missing fixture {fixture}; run fixtures/python_taint_breadth_gold/capture.sh")
    findings = driver.findings_for_captured_cpg(str(gp), sbom=None)
    return any(f.finding_type == "reachable_tainted_sink" for f in findings)


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_vulnerable_fires(label, vuln, safe):
    assert _fires(vuln) is True, f"{label}: vulnerable export did not FIRE"


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_safe_silent(label, vuln, safe):
    assert _fires(safe) is False, f"{label}: safe export wrongly FIRED"
