"""G-CATALOG-TS-REUSE — TypeScript sink-catalog REUSE, captured-CPG both-polarity (catalog-breadth Phase 3).

Proves the EXISTING JavaScript weak-crypto catalog entry generalizes to TypeScript with ZERO new data.
TypeScript's Node crypto call `crypto.createHash('md5')` is captured by the shared jssrc2cpg frontend
and resolves to the bare `crypto.createHash` — the SAME key the JavaScript entry
(dispatch/catalog_data/javascript_sinks.py) already carries, with the SAME string-arg predicate
(_message_digest_is_safe). Over committed jssrc2cpg exports of .ts sources (fixtures/typescript_reuse_gold/),
the VULNERABLE export (`createHash('md5')`) FIRES reachable_dangerous_sink and the SAFE export
(`createHash('sha256')`) stays SILENT — no TypeScript-specific catalog entry required.

This is a REUSE/VERIFICATION unit: the builder adds NO new *_sinks.py — the existing javascript entry
already fires. Falsify (RED-capability): remove `crypto.createHash` from the catalog -> the TypeScript
MD5 export goes SILENT, proving the FIRE is attributable to the reused JavaScript entry.
Fail-closed (pytest.fail) until capture.sh ran.
"""
from pathlib import Path

import pytest

from dispatch import driver

_FIX = Path(__file__).resolve().parents[1] / "fixtures" / "typescript_reuse_gold"

_CASES = [
    ("weak-crypto-reuse", "crypto_vulnerable", "crypto_safe"),
]
_IDS = [c[0] for c in _CASES]


def _fires(fixture: str) -> bool:
    gp = _FIX / f"{fixture}.graphson.json"
    if not gp.exists():
        pytest.fail(f"missing fixture {fixture}; run fixtures/typescript_reuse_gold/capture.sh")
    findings = driver.findings_for_captured_cpg(str(gp), sbom=None)
    return any(f.finding_type == "reachable_dangerous_sink" for f in findings)


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_vulnerable_fires(label, vuln, safe):
    assert _fires(vuln) is True, f"{label}: vulnerable export did not FIRE"


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_safe_silent(label, vuln, safe):
    assert _fires(safe) is False, f"{label}: safe export wrongly FIRED"
