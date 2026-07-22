"""G-CP-DISPATCH-FULL — L1 generalizes: right frontend per service, no phantom dispatch.

Over the diverse inventory, the router must route each service to the correct collectors
(per expected_dispatch) and dispatch nothing for a service that is not present. Both polarities:
  * FIRE: every expected (service -> collectors) mapping is present in the plan.
  * SILENT (no phantom dispatch): every task in the plan targets a real service from the inventory.
Falsify: route all services to one frontend -> the per-service assert goes RED; emit a task for a
non-existent service -> the no-phantom assert goes RED. No database.
RED until dispatch/router.py generalizes (cp.dispatch-full).
"""
from __future__ import annotations

import json
from pathlib import Path

from dispatch import inventory, router  # RED until built

_FIX = Path(__file__).resolve().parents[1] / "fixtures" / "diverse_polyrepo"
_EXP = json.loads((_FIX / "expected_inventory.json").read_text())


def _plan():
    return router.route(inventory.inventory(str(_FIX), scan_id="s-fulld"))


def test_each_service_routed_to_correct_collectors():
    by_service = {}
    for t in _plan():
        by_service.setdefault(t["service_id"], set()).add(t["collector"])
    for svc, expected in _EXP["expected_dispatch"].items():
        assert set(expected) <= by_service.get(svc, set()), f"{svc}: expected {expected}, got {by_service.get(svc)}"


def test_no_phantom_dispatch():
    real_services = {s["name"] for s in _EXP["services"]}
    for t in _plan():
        assert t["service_id"] in real_services, f"phantom dispatch for non-existent service {t['service_id']}"
