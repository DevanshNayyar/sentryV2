"""G-XSERVICE-REACHABLE-VULN-DEP-E2E — the flagship's CROSS-SERVICE twin fires LIVE (no-DB).

THE CROSS-SERVICE FLAGSHIP: ``xservice_reachable_vulnerable_dependency`` fires when a known-
vulnerable dependency's sink is reachable from an exposed EntryPoint via a path that CROSSES a
service boundary (the inferred ``CpgCall -CALLS_ENDPOINT-> Endpoint -ROUTES_TO-> handler`` hop the
correlator draws). Its cross-service reachability walk + weakest-edge cap are already gate-proven
(G-GRAPH-XSERVICE-REACH); this gate certifies the LIVE BINDING — that ``run_verdicts`` extracts the
scan graph's cross-service edges, computes ``vulnerable`` via the SAME reference join the flagship
uses, and runs the x-service ``decide()`` UNCHANGED. Follows the flagship binding (gap1) and reuses
its pinned reference fixture (no infra), exactly like the taint / flagship gates.

The two-service shadow is the vetted ``tests/_xsvc_helpers`` one (web's exposed handler makes one
outbound call; billing exposes an endpoint whose handler reaches ``yaml.load``), correlated by the
REAL ``Correlator`` so the boundary crossing is a real CALLS_ENDPOINT/ROUTES_TO pair — plus a bridged
vulnerable ``pyyaml`` dependency. Both-polarity, isolating each conjunct of CROSS-BOUNDARY-REACHABLE
∧ VULNERABLE:

  * crossing + vuln-version   — channels match (a real crossing) + pyyaml@5.3.1 -> FIRES.
  * no-crossing               — channels MISMATCH (no CALLS_ENDPOINT) + pyyaml@5.3.1 -> SILENT
                                (a same-service-only reach is the flagship's job, not this one).
  * patched-version           — channels match + pyyaml@6.0 (fixed) -> SILENT (not vulnerable).

RED until dispatch/driver.py binds ``_run_xservice_reachable_vulnerable_dependency`` into
``_VERDICT_BINDINGS`` (extract cross-service edges + reuse the flagship reference join for the
``vulnerable`` boolean + call the x-service decide()). Falsify: unbind it, break the crossing, or
drop the reference match -> the crossing arm goes SILENT (RED). No database.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import framework as fw
from correlate import Correlator

from dispatch import driver

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO / "tests"))
from _xsvc_helpers import _base_graph, SERVICE_BILLING  # noqa: E402  (vetted two-service shadow)

_REFERENCE = json.loads((_REPO / "fixtures" / "pyyaml_gold" / "reference_pin.json").read_text())
_XSERVICE = "xservice_reachable_vulnerable_dependency"
_CHANNEL = "grpc:billing.Charge"          # a recovered channel id shared by the matching pair


def _graph_with_vuln_dep(call_channel: str, endpoint_channel: str, dep_version: str):
    """The vetted two-service crossing shadow (correlated for real) + a bridged pyyaml Dependency
    (@dep_version) whose EXPORTS_MODULE points at the ``yaml`` module the billing sink lives in."""
    scan, commit = "xsvc-flagship-gate", "deadbeef"
    nodes, base_edges, inv = _base_graph(scan, commit, call_channel, endpoint_channel)
    corr = Correlator(scan, commit)
    corr.correlate(inv)                                     # draws CALLS_ENDPOINT/ROUTES_TO iff channels match
    c = fw.Collector(scan, commit, service_id=SERVICE_BILLING)
    c.emit_node("CpgModule", {"import_name": "yaml", "cpg_type": "IMPORT",
                              "language": "python", "provenance": "declared"})
    c.emit_node("Dependency", {"purl": f"pkg:pypi/pyyaml@{dep_version}", "name": "PyYAML",
                               "version": dep_version, "scope": "required", "provenance": "declared"})
    c.emit_edge("EXPORTS_MODULE",
                "Dependency", {"scan_id": scan, "purl": f"pkg:pypi/pyyaml@{dep_version}"},
                "CpgModule", {"scan_id": scan, "import_name": "yaml"}, {"provenance": "declared"})
    return scan, driver.correlate(nodes + c.nodes, base_edges + corr.edges + c.edges)


def _xservice_fires(call_channel: str, endpoint_channel: str, dep_version: str) -> bool:
    """Run the full verdict hub over the graph + the pinned reference; report the x-service finding."""
    scan, graph = _graph_with_vuln_dep(call_channel, endpoint_channel, dep_version)
    findings = driver.run_verdicts(scan, graph, reference=_REFERENCE)
    return any(f.finding_type == _XSERVICE for f in findings)


def test_crossing_vuln_version_fires():
    # a real boundary crossing (channels match) + pyyaml@5.3.1 (affected) -> the x-service twin FIRES.
    assert _xservice_fires(_CHANNEL, _CHANNEL, "5.3.1") is True, \
        "a vuln pyyaml reachable ACROSS a service boundary must FIRE xservice_reachable_vulnerable_dependency"


def test_no_crossing_silent():
    # channels MISMATCH -> no CALLS_ENDPOINT crossing -> SILENT (a same-service reach is not this verdict's job).
    assert _xservice_fires(_CHANNEL, "grpc:other.Path", "5.3.1") is False, \
        "no boundary crossing (channel mismatch) must stay SILENT — isolates cross-service reachability"


def test_patched_version_silent():
    # a real crossing but pyyaml@6.0 (fixed) -> not vulnerable -> SILENT (version is the discriminator).
    assert _xservice_fires(_CHANNEL, _CHANNEL, "6.0") is False, \
        "a patched pyyaml@6.0 reachable across a boundary must stay SILENT — isolates VULNERABLE"
