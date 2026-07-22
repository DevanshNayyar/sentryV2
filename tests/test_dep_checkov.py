"""G-DEP-CHECKOV — Checkov IaC -> ConfigItem facts (INV-REACH-POS/NEG).

collectors/checkov_scan.py::collect normalizes REAL checkov JSON (failed_checks) into canonical
config facts. Both polarities over real captures: CKV_AWS_53 (S3 block public ACLs) FAILS on the
public bucket (vuln) and is not failed on the locked-down bucket (safe). RED (ModuleNotFound) until
built. No DB.
"""
from __future__ import annotations

from _deps_helpers import capture, id_present

import checkov_scan  # built by dep.checkov — RED until then

_DISCRIMINATOR = "CKV_AWS_53"


def test_checkov_fires_on_dangerous_config():
    assert id_present(checkov_scan.collect(capture("checkov_gold", "vuln")), _DISCRIMINATOR)


def test_checkov_silent_on_safe_config():
    assert not id_present(checkov_scan.collect(capture("checkov_gold", "safe")), _DISCRIMINATOR)


def test_checkov_both_polarities_required():
    v = id_present(checkov_scan.collect(capture("checkov_gold", "vuln")), _DISCRIMINATOR)
    s = id_present(checkov_scan.collect(capture("checkov_gold", "safe")), _DISCRIMINATOR)
    assert v and not s, f"discrimination lost: vuln={v} safe={s}"
