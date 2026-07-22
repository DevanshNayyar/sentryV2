"""G-NET-OPENGREP — Opengrep/Semgrep SAST -> Observation (INV-REACH-POS/NEG).

collectors/opengrep_core.py::collect normalizes REAL opengrep/semgrep JSON into canonical
Observation facts (the shallow-but-wide net; provenance=inferred, never 'proven' — INV-OBS-NOPROVEN).
Both polarities over real captures with the python-yaml-load rule: yaml.load() (vuln) yields one
Observation; yaml.safe_load() (safe) yields none. RED (ModuleNotFound) until built. No DB.
"""
from __future__ import annotations

from _deps_helpers import capture, id_present, label_nodes

import opengrep_core  # built by net.opengrep-core — RED until then


def test_opengrep_fires_on_dangerous_pattern():
    b = opengrep_core.collect(capture("semgrep_gold", "vuln"))
    obs = label_nodes(b, "Observation")
    assert obs, "a rule match must yield an Observation"
    assert id_present(b, "python-yaml-load"), "the Observation must carry the matched rule id"


def test_opengrep_silent_on_safe_code():
    b = opengrep_core.collect(capture("semgrep_gold", "safe"))
    assert not label_nodes(b, "Observation"), "safe_load() must not match -> no Observation"


def test_opengrep_observation_never_proven():
    """INV-OBS-NOPROVEN: the shallow net emits inferred/declared, never proven."""
    b = opengrep_core.collect(capture("semgrep_gold", "vuln"))
    for o in label_nodes(b, "Observation"):
        assert o.props.get("provenance") != "proven", "Observation must never claim proof"


def test_opengrep_both_polarities_required():
    v = bool(label_nodes(opengrep_core.collect(capture("semgrep_gold", "vuln")), "Observation"))
    s = bool(label_nodes(opengrep_core.collect(capture("semgrep_gold", "safe")), "Observation"))
    assert v and not s, f"discrimination lost: vuln={v} safe={s}"
