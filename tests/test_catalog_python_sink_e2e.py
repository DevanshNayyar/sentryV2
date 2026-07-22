"""G-CATALOG-PY-SINK — Python sink-catalog, captured-CPG both-polarity (catalog-breadth Phase 2).

Proves the Java Tier-1 SINK-catalog machinery (reachable_dangerous_sink over an arg/symbol
predicate — NO taint flow) works for Python purely by adding catalog data
(dispatch/catalog_data/python_sinks.py). Over committed pythonsrc2cpg exports
(fixtures/python_sink_gold/), the VULNERABLE export (a reachable weak-hash call `hashlib.md5`)
FIRES reachable_dangerous_sink; the SAFE export (`hashlib.sha256`, an uncatalogued strong hash)
stays SILENT. Weak crypto in Python is symbol-presence (the algorithm IS the symbol, unlike Java's
MessageDigest.getInstance("MD5") string arg), so the entry is a bare SinkSpec(fqn="hashlib.md5")
with the default always-dangerous predicate. Fail-closed (pytest.fail) until capture.sh has run.

Falsify: point the catalog entry at hashlib.sha256 instead -> the vulnerable export goes RED (the
md5 call is no longer catalogued).
"""
from pathlib import Path

import pytest

from dispatch import driver

_FIX = Path(__file__).resolve().parents[1] / "fixtures" / "python_sink_gold"

_CASES = [
    ("weak-crypto", "crypto_vulnerable", "crypto_safe"),
]
_IDS = [c[0] for c in _CASES]


def _fires(fixture: str) -> bool:
    gp = _FIX / f"{fixture}.graphson.json"
    if not gp.exists():
        pytest.fail(f"missing fixture {fixture}; run fixtures/python_sink_gold/capture.sh")
    findings = driver.findings_for_captured_cpg(str(gp), sbom=None)
    return any(f.finding_type == "reachable_dangerous_sink" for f in findings)


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_vulnerable_fires(label, vuln, safe):
    assert _fires(vuln) is True, f"{label}: vulnerable export did not FIRE"


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_safe_silent(label, vuln, safe):
    assert _fires(safe) is False, f"{label}: safe export wrongly FIRED"
