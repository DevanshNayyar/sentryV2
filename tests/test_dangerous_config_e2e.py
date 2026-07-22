"""G-VERDICT-CONFIG-E2E — the front door WIRES dangerous_config into the live scan (Seam A).

The dangerous_config verdict is registered + unit-gated in isolation (G-VERDICT-CONFIG), but the
front door does NOT run it: run_verdicts has no _VERDICT_BINDINGS['dangerous_config'], so a scan that
collects a dangerous, reachable ConfigItem produces no finding. This gate proves the WIRING —
run_verdicts over a scan graph fires dangerous_config — on BOTH axes the verdict must get right, with
reachability of the config RESOURCE derived by the FILE/SERVICE model (owner decision 2026-07-07,
plan docs/superpowers/plans/2026-07-07-gap2a-dangerous-config.md): a config resource is on a reachable
surface iff its file (CpgFile, matched by file_path) is FILE_IN_SERVICE a Service that
EXPOSES_ENDPOINT an Endpoint with exposure='exposed'. No schema change.

  * value axis:        DEBUG=True on a reachable (exposed-service) file FIRES; DEBUG=False SILENT.
  * reachability axis: DEBUG=True whose file is in an UNexposed service stays SILENT.

RED until dispatch/driver.py binds _run_dangerous_config into _VERDICT_BINDINGS (extract ConfigItem
facts + derive reachable resource_paths via the file/service walk + call dangerous_config.decide).
Falsify: unbind it -> the FIRE arm goes RED. No database.
"""
from __future__ import annotations

from dispatch import driver

_SCAN = "s-cfg"
_Z = "0" * 40


def _graph(value: str, exposed: bool):
    fam = "app.cfg"
    svc = "svc-web"
    ep_uid = f"{_SCAN}|EP|web"
    nodes = [
        {"label": "ConfigItem", "props": {
            "resource_path": f"{fam}#DEBUG", "key": "DEBUG", "value": value,
            "scan_id": _SCAN, "commit_sha": _Z, "provenance": "declared"}},
        {"label": "CpgFile", "props": {
            "uid": f"{_SCAN}|F|{fam}", "file_path": fam, "cpg_type": "FILE",
            "scan_id": _SCAN, "commit_sha": _Z, "provenance": "proven"}},
        {"label": "Service", "props": {
            "service_id": svc, "name": "web",
            "scan_id": _SCAN, "commit_sha": _Z, "provenance": "declared"}},
        {"label": "Endpoint", "props": {
            "uid": ep_uid, "service_id": svc, "kind": "http", "channel_id": "/",
            "exposure": "exposed" if exposed else "internal",
            "scan_id": _SCAN, "commit_sha": _Z, "provenance": "declared"}},
    ]
    edges = [
        {"type": "FILE_IN_SERVICE", "from": {"file_path": fam}, "to": {"service_id": svc},
         "props": {"provenance": "declared"}},
        {"type": "EXPOSES_ENDPOINT", "from": {"service_id": svc}, "to": {"uid": ep_uid},
         "props": {"provenance": "declared"}},
    ]
    return driver.GraphHandle(nodes=nodes, edges=edges)


def _types(findings):
    return {f.finding_type for f in findings}


def test_dangerous_config_fires_when_reachable():
    findings = driver.run_verdicts(_SCAN, _graph("True", exposed=True))
    assert "dangerous_config" in _types(findings), \
        "a dangerous config on a reachable (exposed-service) surface must FIRE when scan-driven"


def test_safe_value_stays_silent():
    findings = driver.run_verdicts(_SCAN, _graph("False", exposed=True))
    assert "dangerous_config" not in _types(findings), "a safe value (DEBUG=False) must stay SILENT"


def test_dangerous_but_unreachable_stays_silent():
    findings = driver.run_verdicts(_SCAN, _graph("True", exposed=False))
    assert "dangerous_config" not in _types(findings), \
        "a dangerous value whose file is in an UNexposed service must stay SILENT"
