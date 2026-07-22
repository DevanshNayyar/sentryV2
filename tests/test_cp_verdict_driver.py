"""G-CP-VERDICT-DRIVER — the front door runs EXISTING verdicts over the scan graph (Seam A).

The unit builds dispatch/driver.py::run_verdicts(scan_id, graph) -> list[Finding], iterating the
registry and running each verdict over the graph the scan produced (Doc 23 §5.4 Seam A). The
composition guarantee: an EXISTING verdict (secret_reachable) FIRES when scan-DRIVEN, not only
when hand-fed by its own unit gate. Both polarities:
  * FIRE: a graph with a secret in a method reachable from an exposed entry point yields a
    Finding of finding_type 'secret_reachable'.
  * SILENT: the SAME secret in an isolated (unreached) method yields no such Finding.
Falsify: hard-code the expected finding -> the isolated-secret SILENT assert goes RED. No database.
RED until dispatch/driver.py::run_verdicts exists.
"""
from __future__ import annotations

from dispatch import driver  # RED until cp.verdict-driver builds run_verdicts

_SCAN = "s-drv"
_LEAK = "app.load_creds"


def _graph(reachable: bool):
    nodes = [
        {"label": "CpgMethod", "props": {"full_name": "app.handler", "name": "handler",
                                          "cpg_type": "METHOD", "scan_id": _SCAN, "provenance": "proven"}},
        {"label": "CpgMethod", "props": {"full_name": _LEAK, "name": "load_creds",
                                          "cpg_type": "METHOD", "scan_id": _SCAN, "provenance": "proven"}},
        {"label": "EntryPoint", "props": {"uid": f"{_SCAN}|EP|app.handler", "kind": "http",
                                           "method_full_name": "app.handler", "exposure": "exposed",
                                           "scan_id": _SCAN, "provenance": "declared"}},
        {"label": "Secret", "props": {"fingerprint": "sha256:dead", "location": "app/config.py:5",
                                       "kind": "aws_access_key", "method_full_name": _LEAK,
                                       "scan_id": _SCAN, "provenance": "proven"}},
    ]
    edges = [{"type": "ENTERS_AT", "from": {"uid": f"{_SCAN}|EP|app.handler"},
              "to": {"full_name": "app.handler"}, "props": {"provenance": "declared"}}]
    if reachable:
        edges.append({"type": "CONTAINS_CALL", "from": {"full_name": "app.handler"},
                      "to": {"full_name": _LEAK}, "props": {"provenance": "proven"}})
    return driver.GraphHandle(nodes=nodes, edges=edges)


def _types(findings):
    return {f.finding_type for f in findings}


def test_existing_secret_verdict_fires_when_scan_driven():
    findings = driver.run_verdicts(_SCAN, _graph(reachable=True))
    assert "secret_reachable" in _types(findings), "an existing verdict must fire when scan-driven, not only hand-fed"


def test_isolated_secret_stays_silent():
    findings = driver.run_verdicts(_SCAN, _graph(reachable=False))
    assert "secret_reachable" not in _types(findings)
