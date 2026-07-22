"""G-DEP-OSV — OSV-Scanner -> reference vuln facts (INV-REACH-POS/NEG).

collectors/osv_scan.py::collect normalizes REAL osv-scanner JSON into canonical vuln reference facts.
Both polarities over real captures: the vulnerable target (pyyaml 5.3.1) yields the PYSEC-2021-142
vuln fact; the safe target (pyyaml 6.0.1) yields none. RED (ModuleNotFound) until built. No DB.
"""
from __future__ import annotations

from _deps_helpers import capture, id_present

import osv_scan  # built by dep.osv-scanner — RED until then

_KNOWN_VULN = "PYSEC-2021-142"


def test_osv_fires_on_vulnerable_dep():
    b = osv_scan.collect(capture("osv_gold", "vuln"))
    assert b["nodes"], "osv-scanner reported a vuln; the collector must emit a fact"
    assert id_present(b, _KNOWN_VULN), f"must capture {_KNOWN_VULN} for pyyaml 5.3.1"


def test_osv_silent_on_safe_dep():
    b = osv_scan.collect(capture("osv_gold", "safe"))
    assert not id_present(b, _KNOWN_VULN), "the patched dependency must not carry the vuln"


def test_osv_both_polarities_required():
    v = id_present(osv_scan.collect(capture("osv_gold", "vuln")), _KNOWN_VULN)
    s = id_present(osv_scan.collect(capture("osv_gold", "safe")), _KNOWN_VULN)
    assert v and not s, f"discrimination lost: vuln={v} safe={s}"
