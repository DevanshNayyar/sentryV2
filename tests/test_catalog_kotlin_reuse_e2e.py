"""G-CATALOG-KT-REUSE — Kotlin sink-catalog REUSE, captured-CPG both-polarity (catalog-breadth Phase 3).

Proves the EXISTING Java weak-crypto catalog entry generalizes to Kotlin with ZERO new data. Kotlin
runs on the JVM and calls `java.security.MessageDigest.getInstance("MD5")`; kotlin2cpg resolves the
call's method_full_name to `java.security.MessageDigest.getInstance` — the SAME key the Java entry
(dispatch/catalog_data/java_sinks.py) already carries, with the SAME string-arg predicate
(_message_digest_is_safe: MD5/SHA-1 weak, SHA-256 safe). Over committed kotlin2cpg exports
(fixtures/kotlin_reuse_gold/), the VULNERABLE export (`getInstance("MD5")`) FIRES reachable_dangerous_sink
and the SAFE export (`getInstance("SHA-256")`) stays SILENT — no Kotlin-specific catalog entry required.

This is a REUSE/VERIFICATION unit: the builder adds NO new *_sinks.py — the existing java entry already
fires. Falsify (RED-capability): remove `java.security.MessageDigest.getInstance` from the catalog ->
the Kotlin MD5 export goes SILENT, proving the FIRE is attributable to the reused Java entry.
Fail-closed (pytest.fail) until capture.sh ran.
"""
from pathlib import Path

import pytest

from dispatch import driver

_FIX = Path(__file__).resolve().parents[1] / "fixtures" / "kotlin_reuse_gold"

_CASES = [
    ("weak-crypto-reuse", "crypto_vulnerable", "crypto_safe"),
]
_IDS = [c[0] for c in _CASES]


def _fires(fixture: str) -> bool:
    gp = _FIX / f"{fixture}.graphson.json"
    if not gp.exists():
        pytest.fail(f"missing fixture {fixture}; run fixtures/kotlin_reuse_gold/capture.sh")
    findings = driver.findings_for_captured_cpg(str(gp), sbom=None)
    return any(f.finding_type == "reachable_dangerous_sink" for f in findings)


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_vulnerable_fires(label, vuln, safe):
    assert _fires(vuln) is True, f"{label}: vulnerable export did not FIRE"


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_safe_silent(label, vuln, safe):
    assert _fires(safe) is False, f"{label}: safe export wrongly FIRED"
