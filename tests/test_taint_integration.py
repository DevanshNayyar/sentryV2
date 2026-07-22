"""Gate G-TAINT-INTEGRATION — the Tier-2 taint units integrate into the scan front door.

The owner requirement: "make sure all units are able to integrate." run_verdicts (the front-door
verdict hub) already iterates the registry + driver bindings, so the taint verdict auto-wires; this
gate PROVES the whole chain end-to-end on a real captured CPG and that the graph the scan builds is
well-formed under the new schema edge:

  1. the front door (findings_for_captured_cpg -> run_verdicts) surfaces reachable_tainted_sink;
  2. the built scan graph carries at least one FLOWS_TO edge (so INV-FLOWS-TO is exercised, not
     vacuously satisfied) and check_invariants returns clean (no violation on the new edge).
"""
import json
from pathlib import Path

import pytest

from collectors.joern_adapter import JoernCpgAdapter, project_graphson
from dispatch import driver

_FIX = Path(__file__).resolve().parents[1] / "fixtures" / "java_tier2_gold"


def _build_graph(fixture: str):
    gp = _FIX / fixture
    if not gp.exists():
        pytest.fail(f"missing fixture {fixture}; run fixtures/java_tier2_gold/capture.sh")
    doc = json.loads(gp.read_text())
    export = project_graphson(doc) if driver._is_raw_graphson(doc) else doc
    scan_id = driver._scan_id(str(gp), driver._NO_COMMIT)
    batch = JoernCpgAdapter(scan_id, driver._NO_COMMIT).normalize(export, [])
    graph = driver.correlate(batch.get("nodes", []), batch.get("edges", []))
    return scan_id, graph


def test_front_door_drives_taint_verdict():
    findings = driver.findings_for_captured_cpg(str(_FIX / "sqli_vulnerable.graphson.json"), sbom=None)
    assert any(f.finding_type == "reachable_tainted_sink" for f in findings), \
        "front door did not drive reachable_tainted_sink"


def test_flows_to_present_and_invariants_clean():
    scan_id, graph = _build_graph("sqli_vulnerable.graphson.json")
    n_flows = sum(1 for e in graph.edges if e.get("type") == "FLOWS_TO")
    assert n_flows >= 1, "no FLOWS_TO edge in the built scan graph — INV-FLOWS-TO would be vacuous"
    violations = driver.check_invariants(graph, scan_id)
    assert violations == [], f"check_invariants not clean: {violations}"
