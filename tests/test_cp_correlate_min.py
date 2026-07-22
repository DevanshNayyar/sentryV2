"""G-CP-CORRELATE-MIN — L4 builds the Dependency->CpgModule bridge, both node kinds present,
AND binds the REAL collectors (Seam A, Doc 23 §5.4 — bind, don't reimplement).

The unit builds two dispatch/driver.py functions:
  * correlate(nodes, edges) -> GraphHandle (.nodes/.edges): wires collector output into one
    graph and adds the flagship bridge Dependency-[:EXPORTS_MODULE]->CpgModule (Doc 3 §3 —
    required BEFORE the reachability join).
  * collect_and_correlate(plan, ctx) -> GraphHandle: RUNS a DispatchPlan by invoking the
    EXISTING collectors (collectors/joern_adapter.py, dependency_collector.py, ...) under one
    scan_id, then correlates. Seam A: the front door orchestrates the built data plane — it
    must NOT reimplement a shadow pipeline that fabricates its own facts.

Both polarities on the bridge:
  * FIRE: a CpgMethod + CpgModule 'yaml' + a Dependency exporting 'yaml' -> BOTH node kinds,
    joined by an EXPORTS_MODULE edge.
  * SILENT: with the Dependency omitted, NO EXPORTS_MODULE edge (the bridge is not fabricated).
Both polarities on Seam-A binding (the shadow-pipeline guard):
  * FIRE: a plan with a joern task + a dep task -> the graph carries the SENTINEL nodes that
    ONLY the real collector modules emit (proves the nodes came FROM the collectors).
  * SILENT: a plan with NO joern task -> NO CpgMethod appears (the driver neither runs joern
    off-plan nor fabricates CPG facts).
Falsify: (bridge) emit it unconditionally -> the dependency-omitted assert goes RED;
         (binding) a shadow driver that fabricates its own CpgMethod facts -> the sentinel is
         absent -> the FIRE assert goes RED; a driver that runs joern regardless of the plan ->
         the SILENT assert goes RED. No database, no live Joern/syft (collectors are spied).
RED (ModuleNotFoundError: dispatch) until dispatch/driver.py::{correlate,collect_and_correlate} exist.
"""
from __future__ import annotations

import importlib

from dispatch import driver  # RED until cp.correlate-min builds it

_SCAN = "s-corr"

# Sentinel markers only the SPIED real-collector entry points emit. Their presence in the
# scan graph proves collect_and_correlate obtained its nodes FROM the real collector modules
# (Seam A), not from a hardcoded shadow pipeline.
_SENTINEL_CPG = "SPY.only.from.joern_adapter.normalize"
_SENTINEL_DEP = "spy-only-from-dependency-collector"


def _facts(with_dependency: bool):
    nodes = [
        {"label": "CpgMethod", "props": {"full_name": "yaml.load", "name": "load",
                                          "cpg_type": "METHOD", "scan_id": _SCAN, "provenance": "proven"}},
        {"label": "CpgModule", "props": {"name": "yaml", "scan_id": _SCAN, "provenance": "inferred"}},
    ]
    if with_dependency:
        nodes.append({"label": "Dependency", "props": {"name": "pyyaml", "module": "yaml",
                                                         "scan_id": _SCAN, "provenance": "declared"}})
    return nodes, []


def _labels(gh):
    return {n["label"] for n in gh.nodes}


def _has_bridge(gh):
    return any(e.get("type") == "EXPORTS_MODULE" for e in gh.edges)


def test_bridge_and_both_node_kinds_present():
    gh = driver.correlate(*_facts(with_dependency=True))
    assert {"CpgMethod", "Dependency"} <= _labels(gh)
    assert _has_bridge(gh), "Dependency exporting a present CpgModule must produce EXPORTS_MODULE"


def test_no_dependency_no_bridge():
    gh = driver.correlate(*_facts(with_dependency=False))
    assert not _has_bridge(gh), "bridge must not be fabricated without the dependency fact"


# --------------------------------------------------------------------------- Seam A binding
def _install_collector_spies(monkeypatch):
    """Replace the REAL collector entry points with sentinel-emitting spies.

    Patched on BOTH the source module AND the driver's own namespace (raising=False), so the
    gate is robust to import style (`import collectors.joern_adapter as ja` vs
    `from collectors.joern_adapter import JoernCpgAdapter`) and neutralizes any live tool
    (drive_joern / syft) so the gate stays hermetic (no JVM, no network, no DB)."""

    class _SpyAdapter:  # stands in for collectors.joern_adapter.JoernCpgAdapter
        def __init__(self, scan_id, commit_sha=None, service_id=None, *a, **k):
            self.scan_id = scan_id

        def normalize(self, export, entry_funcs=None, *a, **k):
            return {"nodes": [{"label": "CpgMethod",
                               "props": {"full_name": _SENTINEL_CPG, "name": "load",
                                         "cpg_type": "METHOD", "scan_id": self.scan_id,
                                         "provenance": "proven"}}],
                    "edges": []}

    class _SpyDep:  # stands in for collectors.dependency_collector.DependencyCollector
        def __init__(self, *a, **k):
            pass

        def collect(self, *a, **k):
            return {"nodes": [{"label": "Dependency",
                               "props": {"name": _SENTINEL_DEP, "module": "yaml",
                                         "scan_id": _SCAN, "provenance": "declared"}}],
                    "edges": []}

    def _neutralized(*a, **k):
        return {}  # a spied live tool must never actually run

    targets = [
        ("collectors.joern_adapter", "JoernCpgAdapter", _SpyAdapter),
        ("collectors.joern_adapter", "drive_joern", _neutralized),
        ("collectors.dependency_collector", "DependencyCollector", _SpyDep),
        ("collectors.syft_sbom", "collect", _neutralized),
    ]
    for mod_name, attr, val in targets:
        mod = importlib.import_module(mod_name)
        monkeypatch.setattr(mod, attr, val, raising=False)
        monkeypatch.setattr(driver, attr, val, raising=False)  # covers `from ... import`


def _plan(joern: bool, dep: bool):
    tasks = []
    if joern:
        tasks.append({"collector": "joern_adapter", "service_id": "svc", "args": {}})
    if dep:
        tasks.append({"collector": "dependency_collector", "service_id": "svc", "args": {}})
    return tasks


def test_collect_and_correlate_binds_real_collectors(tmp_path, monkeypatch):
    """FIRE: nodes in the scan graph must come FROM the real collector modules (Seam A)."""
    _install_collector_spies(monkeypatch)
    (tmp_path / "app.py").write_text("import yaml\n")
    ctx = driver.resolve_target(str(tmp_path), workdir=str(tmp_path))
    gh = driver.collect_and_correlate(_plan(joern=True, dep=True), ctx)
    cpg_fulls = {n["props"].get("full_name") for n in gh.nodes if n["label"] == "CpgMethod"}
    assert _SENTINEL_CPG in cpg_fulls, (
        "CpgMethod nodes must come FROM collectors.joern_adapter (Seam A) — a shadow pipeline "
        "that fabricates its own CPG facts would not carry the collector's sentinel output")
    dep_names = {n["props"].get("name") for n in gh.nodes if n["label"] == "Dependency"}
    assert _SENTINEL_DEP in dep_names, (
        "Dependency nodes must come FROM collectors.dependency_collector, not be fabricated")


def test_collect_and_correlate_does_not_over_collect(tmp_path, monkeypatch):
    """SILENT: no joern task in the plan -> no CpgMethod (no off-plan run, no fabrication)."""
    _install_collector_spies(monkeypatch)
    (tmp_path / "app.py").write_text("x = 1\n")
    ctx = driver.resolve_target(str(tmp_path), workdir=str(tmp_path))
    gh = driver.collect_and_correlate(_plan(joern=False, dep=True), ctx)
    cpg = [n for n in gh.nodes if n["label"] == "CpgMethod"]
    assert cpg == [], (
        "a plan with no joern task must yield no CpgMethod — the driver must not run joern "
        "off-plan nor fabricate CPG facts")
