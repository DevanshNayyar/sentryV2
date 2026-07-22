"""G-NET-RULEPACKS — per-language rule packs behind the opengrep emit path (INV-REACH-POS/NEG).

collectors/opengrep_rulepacks.py::rules_for(language) returns the registered rule pack for a
language (the per-language breadth that opengrep-core runs). Both polarities: a supported language
(python) has a non-empty rule pack; an unregistered language has none — so a stub that returned the
same rules for everything fails. RED (ModuleNotFound) until built. No DB.
"""
from __future__ import annotations

import opengrep_rulepacks  # built by net.rulepacks — RED until then


def test_rulepack_present_for_supported_language():
    rules = opengrep_rulepacks.rules_for("python")
    assert rules, "python must have a registered rule pack"


def test_rulepack_absent_for_unregistered_language():
    assert not opengrep_rulepacks.rules_for("cobol"), "an unregistered language must have no pack"


def test_rulepacks_both_polarities_required():
    py = bool(opengrep_rulepacks.rules_for("python"))
    unknown = bool(opengrep_rulepacks.rules_for("cobol"))
    assert py and not unknown, f"discrimination lost: python={py} cobol={unknown}"
