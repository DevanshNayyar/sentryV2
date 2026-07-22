"""G-CATALOG-CS-SINK — C# sink-catalog, captured-CPG both-polarity (catalog-breadth Phase 3).

Proves the sink-catalog machinery works for C# purely by adding catalog data
(dispatch/catalog_data/csharp_sinks.py), REUSING the Python/Ruby symbol-presence weak-hash pattern
(a bare SinkSpec, no is_safe) — because C# weak crypto, like Python's `hashlib.md5`, encodes the
broken algorithm IN THE TYPE SYMBOL (`MD5.Create()` vs `SHA256.Create()`), not in a string arg.
csharpsrc2cpg fully resolves the factory to `System.Security.Cryptography.MD5.Create`. Over committed
csharpsrc2cpg exports (fixtures/csharp_sink_gold/), the VULNERABLE export (`MD5.Create()`) FIRES
reachable_dangerous_sink and the SAFE export (`SHA256.Create()`) stays SILENT — the uncatalogued
SHA256 factory never matches. Fail-closed (pytest.fail) until capture.sh ran.

Falsify: remove the C# entry (SINKS drops the MD5.Create key) -> the vulnerable MD5 export goes
SILENT (gate goes RED for the right reason — the FIRE is attributable to THIS entry).
"""
from pathlib import Path

import pytest

from dispatch import driver

_FIX = Path(__file__).resolve().parents[1] / "fixtures" / "csharp_sink_gold"

_CASES = [
    ("weak-crypto", "crypto_vulnerable", "crypto_safe"),
]
_IDS = [c[0] for c in _CASES]


def _fires(fixture: str) -> bool:
    gp = _FIX / f"{fixture}.graphson.json"
    if not gp.exists():
        pytest.fail(f"missing fixture {fixture}; run fixtures/csharp_sink_gold/capture.sh")
    findings = driver.findings_for_captured_cpg(str(gp), sbom=None)
    return any(f.finding_type == "reachable_dangerous_sink" for f in findings)


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_vulnerable_fires(label, vuln, safe):
    assert _fires(vuln) is True, f"{label}: vulnerable export did not FIRE"


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_safe_silent(label, vuln, safe):
    assert _fires(safe) is False, f"{label}: safe export wrongly FIRED"
