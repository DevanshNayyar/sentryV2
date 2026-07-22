"""G-CP-INVENTORY-FULL — L0 generalizes: exact multi-lang/multi-service inventory, no phantoms.

Over fixtures/diverse_polyrepo/ (frozen ground truth in expected_inventory.json), discovery must
find EXACTLY the languages + services + deps present. Set-equality is the both-polarity guard:
  * FIRE (nothing missing): the discovered sets contain every expected language/service/dep.
  * SILENT (no phantoms): the discovered sets contain NOTHING extra.
Falsify: hard-code an extra service/lang -> the set-equality assert goes RED. No database.
RED until dispatch/inventory.py generalizes (cp.inventory-full); before cp.inventory-min it is
RED at import.
"""
from __future__ import annotations

import json
from pathlib import Path

from dispatch import inventory  # RED until built

_FIX = Path(__file__).resolve().parents[1] / "fixtures" / "diverse_polyrepo"
_EXP = json.loads((_FIX / "expected_inventory.json").read_text())


def _inv():
    return inventory.inventory(str(_FIX), scan_id="s-full")


def test_exact_languages_no_phantoms():
    got = {lang["name"] for lang in _inv().languages}
    assert got == set(_EXP["languages"]), f"languages must equal ground truth exactly, got {got}"


def test_exact_services_no_phantoms():
    got = {s["name"] for s in _inv().services}
    exp = {s["name"] for s in _EXP["services"]}
    assert got == exp, f"services must equal ground truth exactly, got {got}"


def test_exact_dependencies_no_phantoms():
    got = {d["name"].lower() for d in _inv().dependencies}
    exp = {d["name"].lower() for d in _EXP["dependencies"]}
    assert got == exp, f"dependencies must equal ground truth exactly, got {got}"
