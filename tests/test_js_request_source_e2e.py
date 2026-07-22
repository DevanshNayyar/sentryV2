"""G-TAINT-JS-REQSRC-E2E — request-derived fieldAccess sources (req.body.x / req.query.y) seed
taint into reachable_tainted_sink. Both polarity over committed jssrc CPG exports (no DB, no JVM)."""
from pathlib import Path

from dispatch import driver

_GOLD = Path(__file__).resolve().parents[1] / "fixtures" / "javascript_request_source_gold"


def _finding_types(name: str) -> set:
    graphson = _GOLD / f"{name}.graphson.json"
    return {f.finding_type for f in driver.findings_for_captured_cpg(str(graphson))}


def test_request_source_reaches_sink_fires():
    # req.body.cmd / req.query.region flow into child_process.exec -> reachable_tainted_sink FIRES
    assert "reachable_tainted_sink" in _finding_types("vulnerable")


def test_request_source_no_reach_silent():
    # req.body.cmd is read but never reaches the sink (exec gets a constant) -> SILENT
    assert "reachable_tainted_sink" not in _finding_types("safe")
