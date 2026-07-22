"""G-DEP-GRYPE — Grype -> vuln facts (INV-REACH-POS/NEG).

collectors/grype_scan.py::collect normalizes REAL grype JSON into canonical vuln facts. Both
polarities over real captures: pyyaml 5.3.1 yields the GHSA-8q59-q68h-6hv4 match; 6.0.1 yields none.
RED (ModuleNotFound) until built. No DB.
"""
from __future__ import annotations

from _deps_helpers import capture, id_present

import grype_scan  # built by dep.grype — RED until then

_KNOWN_VULN = "GHSA-8q59-q68h-6hv4"


def test_grype_fires_on_vulnerable_dep():
    b = grype_scan.collect(capture("grype_gold", "vuln"))
    assert id_present(b, _KNOWN_VULN), f"must capture {_KNOWN_VULN} for pyyaml 5.3.1"


def test_grype_silent_on_safe_dep():
    assert not id_present(grype_scan.collect(capture("grype_gold", "safe")), _KNOWN_VULN)


def test_grype_both_polarities_required():
    v = id_present(grype_scan.collect(capture("grype_gold", "vuln")), _KNOWN_VULN)
    s = id_present(grype_scan.collect(capture("grype_gold", "safe")), _KNOWN_VULN)
    assert v and not s, f"discrimination lost: vuln={v} safe={s}"
