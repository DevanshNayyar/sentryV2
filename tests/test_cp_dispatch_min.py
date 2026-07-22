"""G-CP-DISPATCH-MIN — L1 router selects the right collectors from the L0 facts.

The unit builds dispatch/router.py::route(Inventory) -> DispatchPlan (list of
CollectorTask {collector, service_id, args}). This is the ONE Wall-legal LLM seat: it
CHOOSES collectors from facts; it never emits a verdict. Both polarities:
  * FIRE: an Inventory with python + deps yields a plan containing a 'joern_adapter' task
    AND a 'dependency_collector' task.
  * SILENT (no over-dispatch): an Inventory with NO python yields NO 'joern_adapter' task.
Falsify: always-append joern_adapter -> the no-python assert goes RED.

The gate pins the required inclusion/exclusion, not the reasoning. No database.
RED (ModuleNotFoundError: dispatch) until dispatch/router.py exists.
"""
from __future__ import annotations

from dispatch import inventory, router  # RED until cp.inventory-min + cp.dispatch-min build them


def _inv(langs, deps):
    return inventory.Inventory(
        languages=[{"name": l, "provenance": "proven"} for l in langs],
        dependencies=[{"name": d, "service": "api", "provenance": "declared"} for d in deps],
        services=([{"name": "api", "primary_language": langs[0], "root_path": "services/api",
                    "provenance": "declared"}] if langs else []),
    )


def test_python_present_selects_joern_and_deps():
    plan = router.route(_inv(["python"], ["flask"]))
    chosen = {t["collector"] for t in plan}
    assert "joern_adapter" in chosen
    assert "dependency_collector" in chosen


def test_no_python_no_joern():
    plan = router.route(_inv([], []))
    assert "joern_adapter" not in {t["collector"] for t in plan}, "must not dispatch a Python frontend with no Python present"
