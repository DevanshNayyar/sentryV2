"""G-CP-DEGRADE — a frontend-less service degrades to a labeled Observation, never silently.

Over fixtures/unsupported_lang/ (a Haskell service, no CPG frontend), the pipeline must record a
labeled Observation (provenance 'inferred' — INV-OBS-NOPROVEN, Observations are never proven), NOT
drop it and NOT emit a phantom CpgMethod. Both polarities:
  * FIRE: the unsupported service yields >=1 Observation fact (provenance 'inferred').
  * SILENT (no over-emit): a SUPPORTED-language service (python, from diverse_polyrepo) yields NO
    degrade Observation — degradation only fires where mapping genuinely fails.
Falsify: emit an Observation for everything -> the supported-service assert goes RED; drop the
unsupported service silently -> the unsupported assert goes RED. No database.
RED until dispatch/driver.py::degrade_observations exists.
"""
from __future__ import annotations

import json
from pathlib import Path

from dispatch import driver, inventory  # RED until built

_ROOT = Path(__file__).resolve().parents[1]
_UNSUP = _ROOT / "fixtures" / "unsupported_lang"
_DIVERSE = _ROOT / "fixtures" / "diverse_polyrepo"


def test_unsupported_service_becomes_labeled_observation():
    inv = inventory.inventory(str(_UNSUP), scan_id="s-deg")
    obs = driver.degrade_observations(inv)
    assert obs, "an unsupported-language service must not be dropped silently"
    assert all(o["label"] == "Observation" for o in obs)
    assert all(o["props"]["provenance"] == "inferred" for o in obs), "Observations are never proven (INV-OBS-NOPROVEN)"
    assert not any(o["label"] == "CpgMethod" for o in obs), "no phantom CpgMethod for an unsupported service"


def test_supported_service_yields_no_degrade():
    inv = inventory.inventory(str(_DIVERSE), scan_id="s-deg2")
    obs = driver.degrade_observations(inv)
    assert obs == [], "a supported-language service must not produce a degrade Observation"
