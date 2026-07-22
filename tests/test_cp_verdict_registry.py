"""G-CP-VERDICT-REGISTRY — every verdict is under the hub, each with both Cypher forms.

Extends the adopted verdict/registry.py (Seam B, Doc 23 §5.4): the front door drives
verdicts THROUGH the registry, so ALL verdicts must be registered, each exposing
COMPOSITE_READ_STRICT (zero inferred tolerance) + COMPOSITE_READ_PROVISIONAL (admits
inferred, weakest-edge confidence). Both polarities:
  * FIRE: the full expected finding-type set is registered and every entry's module exposes
    both non-empty form constants.
  * SILENT (loud reject): a malformed entry (missing a required field) is rejected, never
    silently accepted.
Falsify: make validate_entry accept-and-continue -> the malformed-entry assert goes RED;
un-register a verdict -> the coverage assert goes RED. No database.
"""
from __future__ import annotations

import importlib

import pytest

import registry  # verdict/registry.py (adopted; on pythonpath)

EXPECTED_FINDING_TYPES = {
    "reachable_vulnerable_dependency",
    "secret_reachable",
    "dangerous_config",
    "xservice_reachable_vulnerable_dependency",
    "reachable_dangerous_sink",
}


def test_all_verdicts_registered():
    assert EXPECTED_FINDING_TYPES <= set(registry.REGISTRY.keys()), (
        "every verdict must be registered under the hub; missing: "
        f"{EXPECTED_FINDING_TYPES - set(registry.REGISTRY.keys())}"
    )


def test_each_entry_exposes_both_forms():
    for finding_type, entry in registry.REGISTRY.items():
        mod = importlib.import_module(entry["module"])
        assert getattr(mod, "COMPOSITE_READ_STRICT", ""), f"{finding_type}: missing COMPOSITE_READ_STRICT"
        assert getattr(mod, "COMPOSITE_READ_PROVISIONAL", ""), f"{finding_type}: missing COMPOSITE_READ_PROVISIONAL"


def test_malformed_entry_is_rejected():
    with pytest.raises(Exception):
        registry.validate_entry("bad", {"module": "x"})  # missing required fields -> loud reject
