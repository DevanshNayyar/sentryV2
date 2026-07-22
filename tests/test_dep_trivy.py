"""G-DEP-TRIVY / dep.trivy — Trivy IaC misconfig -> ConfigItem facts (INV-REACH-POS/NEG).

collectors/trivy_scan.py::collect normalizes REAL trivy misconfig JSON into canonical config facts.
Both polarities over real captures of a public-S3 (vuln) vs locked-down (safe) terraform: the
public-access-block misconfig AWS-0086 FAILS on vuln and is absent on safe (both configs trip some
generic checks, so the DISCRIMINATING id is what matters). RED (ModuleNotFound) until built. No DB.
"""
from __future__ import annotations

from _deps_helpers import capture, id_present

import trivy_scan  # built by dep.trivy — RED until then

_DISCRIMINATOR = "AWS-0086"   # S3 block public ACLs — fails on the public bucket only


def test_trivy_fires_on_dangerous_config():
    assert id_present(trivy_scan.collect(capture("trivy_gold", "vuln")), _DISCRIMINATOR)


def test_trivy_silent_on_safe_config():
    assert not id_present(trivy_scan.collect(capture("trivy_gold", "safe")), _DISCRIMINATOR)


def test_trivy_both_polarities_required():
    v = id_present(trivy_scan.collect(capture("trivy_gold", "vuln")), _DISCRIMINATOR)
    s = id_present(trivy_scan.collect(capture("trivy_gold", "safe")), _DISCRIMINATOR)
    assert v and not s, f"discrimination lost: vuln={v} safe={s}"
