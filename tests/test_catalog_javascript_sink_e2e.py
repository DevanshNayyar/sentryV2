"""G-CATALOG-JS-SINK — JavaScript sink-catalog, captured-CPG both-polarity (catalog-breadth Phase 3).

Proves the sink-catalog machinery works for JavaScript purely by adding catalog data
(dispatch/catalog_data/javascript_sinks.py), REUSING the Java weak-digest predicate unchanged
(blueprint §3.1 — the predicate shape generalizes, only the FQN differs). Over committed jssrc2cpg
exports (fixtures/javascript_sink_gold/), the VULNERABLE export (`crypto.createHash('md5')`) FIRES
reachable_dangerous_sink and the SAFE export (`crypto.createHash('sha256')`) stays SILENT — the
discriminator is the algorithm string ARG, not the symbol (same as Java MessageDigest.getInstance).
Fail-closed (pytest.fail) until capture.sh has run.

Falsify: drop the is_safe predicate (mark createHash always-dangerous) -> the safe sha256 export
wrongly FIRES (goes RED).
"""
from pathlib import Path

import pytest

from dispatch import driver

_FIX = Path(__file__).resolve().parents[1] / "fixtures" / "javascript_sink_gold"

_CASES = [
    ("weak-crypto", "crypto_vulnerable", "crypto_safe"),
]
_IDS = [c[0] for c in _CASES]


def _fires(fixture: str) -> bool:
    gp = _FIX / f"{fixture}.graphson.json"
    if not gp.exists():
        pytest.fail(f"missing fixture {fixture}; run fixtures/javascript_sink_gold/capture.sh")
    findings = driver.findings_for_captured_cpg(str(gp), sbom=None)
    return any(f.finding_type == "reachable_dangerous_sink" for f in findings)


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_vulnerable_fires(label, vuln, safe):
    assert _fires(vuln) is True, f"{label}: vulnerable export did not FIRE"


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_safe_silent(label, vuln, safe):
    assert _fires(safe) is False, f"{label}: safe export wrongly FIRED"
