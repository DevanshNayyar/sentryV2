"""G-VERDICT-CONFIG — dangerous config on a reachable surface (INV-REACH-POS/NEG).

The unit builds verdict/dangerous_config.py::decide — a deterministic query that FIRES iff a
ConfigItem FACT is dangerous BY THE VERDICT'S POLICY (the Wall: the collector records key/value; the
verdict, not the collector, judges danger) AND its resource is on a reachable surface. Both polarities
(§1.4), across the two independent axes the verdict must get right:

  * value axis: DEBUG=True on a reachable surface FIRES; DEBUG=False on the SAME surface stays SILENT
    (safe value) — so a decide() keyed only on the key name would wrongly fire.
  * reachability axis: DEBUG=True on an UNreachable resource stays SILENT — so a decide() that ignored
    reachability would wrongly fire.

The collector never judges danger (Doc 20); this gate proves the verdict does. RED (ModuleNotFound)
until the verdict module exists. Runs without a database.
"""
from __future__ import annotations

import dangerous_config  # built by verdict.dangerous-config — RED (ModuleNotFound) until then

_REACHABLE = {"app.cfg#DEBUG"}                       # resource_paths on a reachable surface

_DANGEROUS = {"resource_path": "app.cfg#DEBUG", "key": "DEBUG", "value": "True",
              "provenance": "declared"}
_SAFE_VALUE = {"resource_path": "app.cfg#DEBUG", "key": "DEBUG", "value": "False",
               "provenance": "declared"}
_DANGEROUS_UNREACHABLE = {"resource_path": "vendor.cfg#DEBUG", "key": "DEBUG", "value": "True",
                          "provenance": "declared"}


def test_config_fires_dangerous_value_on_reachable_surface():
    r = dangerous_config.decide([_DANGEROUS], _REACHABLE)
    assert r.fired, "a dangerous config value on a reachable surface must FIRE"


def test_config_silent_on_safe_value():
    r = dangerous_config.decide([_SAFE_VALUE], _REACHABLE)
    assert not r.fired, "a safe value (DEBUG=False) on the same surface must stay SILENT"


def test_config_silent_when_unreachable():
    r = dangerous_config.decide([_DANGEROUS_UNREACHABLE], _REACHABLE)
    assert not r.fired, "a dangerous value on an unreachable resource must stay SILENT"


def test_config_both_polarities_required():
    fire = dangerous_config.decide([_DANGEROUS], _REACHABLE).fired
    safe = dangerous_config.decide([_SAFE_VALUE], _REACHABLE).fired
    unreached = dangerous_config.decide([_DANGEROUS_UNREACHABLE], _REACHABLE).fired
    assert fire and not safe and not unreached, (
        f"discrimination lost: fire={fire} safe={safe} unreached={unreached}")
