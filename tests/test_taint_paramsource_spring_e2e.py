"""Gate G-TAINT-PARAMSRC-SPRING-E2E — param-source taint, captured-CPG both-polarity.

Closes the #1 coverage gap (spec/plan 2026-07-07): a taint SOURCE today must be a *call*
(getParameter / Map.get / …), so a modern framework endpoint that delivers user input as an
annotated METHOD PARAMETER (Spring @RequestParam) stays SILENT. This gate proves the engine now
seeds taint at an annotated handler parameter: the value flows through the existing FLOWS_TO
REACHING_DEF collapse into the sink's dangerous argument and FIRES reachable_tainted_sink — no new
verdict, no schema change (the source is anchored on the sink CALL, spec §5).

Over committed javasrc2cpg exports (fixtures/spring_paramsource_gold/, capture.sh prerequisite)
driven through the production no-DB path (project_graphson -> the REAL JoernCpgAdapter.normalize ->
correlate -> run_verdicts):

  * sqli_vulnerable: vuln(@RequestParam String id) -> jdbc.queryForObject("... '" + id + "'")  FIRES
    (the annotated param reaches the SQL-string argument, arg 1).
  * sqli_safe:       safe(@RequestParam String id) -> jdbc.queryForObject("... id=1")           SILENT
    (same annotated param + same sink, but the param never reaches the constant query — no flow).

The discriminator is FLOW (does the param reach the dangerous arg), identical to every taint gate;
the annotation gate makes the param a source in the first place (falsify: drop @RequestParam from
dispatch/catalog_data/param_sources.SOURCE_ANNOTATIONS -> the vulnerable side goes SILENT). Fail-
closed (pytest.fail) until capture.sh has produced the fixtures.
"""
from pathlib import Path

import pytest

from dispatch import driver

_FIX = Path(__file__).resolve().parents[1] / "fixtures" / "spring_paramsource_gold"

# (class label, vulnerable fixture, safe fixture)
_CASES = [
    ("sqli", "sqli_vulnerable.graphson.json", "sqli_safe.graphson.json"),
]
_IDS = [c[0] for c in _CASES]


def _fires(fixture: str) -> bool:
    gp = _FIX / fixture
    if not gp.exists():
        pytest.fail(f"missing fixture {fixture}; run fixtures/spring_paramsource_gold/capture.sh")
    findings = driver.findings_for_captured_cpg(str(gp), sbom=None)
    return any(f.finding_type == "reachable_tainted_sink" for f in findings)


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_vulnerable_fires(label, vuln, safe):
    assert _fires(vuln) is True, f"{label}: vulnerable @RequestParam export did not FIRE"


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_safe_silent(label, vuln, safe):
    assert _fires(safe) is False, f"{label}: safe @RequestParam export wrongly FIRED"
