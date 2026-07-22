"""G-CATALOG-RUBY-SINK — Ruby sink-catalog, captured-CPG both-polarity (catalog-breadth Phase 3).

Proves the sink-catalog machinery works for Ruby purely by adding catalog data
(dispatch/catalog_data/ruby_sinks.py), REUSING the Java/JS weak-digest string-arg predicate unchanged
(_message_digest_is_safe: first string literal MD5/SHA-1 weak, SHA-256 safe). Ruby's `Digest.hexdigest`
takes the algorithm as its FIRST string argument, and rubysrc2cpg resolves BOTH `Digest.hexdigest('MD5',...)`
and `Digest.hexdigest('SHA256',...)` to the SAME stable symbol `digest.Digest.hexdigest` — so the two
polarities differ only in the arg the predicate judges (NOT symbol-presence: rubysrc2cpg has a stdlib
stub for `Digest::MD5` but not `Digest::SHA256`, and mislabels `Digest::SHA512` as SHA1, so a
`Digest::<ALGO>`-symbol design would give a VACUOUS negative — the safe symbol produces no candidate).
Over committed rubysrc2cpg exports (fixtures/ruby_sink_gold/), the VULNERABLE export
(`Digest.hexdigest('MD5', data)`) FIRES reachable_dangerous_sink and the SAFE export
(`Digest.hexdigest('SHA256', data)`) stays SILENT. Fail-closed (pytest.fail) until capture.sh ran.

Falsify: drop the is_safe predicate (SinkSpec always-dangerous) -> the safe SHA256 export wrongly FIRES
(gate goes RED). The negative genuinely discriminates: the safe call DOES produce the candidate
`digest.Digest.hexdigest`; it is silent only because the predicate judges 'SHA256' safe.
"""
from pathlib import Path

import pytest

from dispatch import driver

_FIX = Path(__file__).resolve().parents[1] / "fixtures" / "ruby_sink_gold"

_CASES = [
    ("weak-crypto", "crypto_vulnerable", "crypto_safe"),
]
_IDS = [c[0] for c in _CASES]


def _fires(fixture: str) -> bool:
    gp = _FIX / f"{fixture}.graphson.json"
    if not gp.exists():
        pytest.fail(f"missing fixture {fixture}; run fixtures/ruby_sink_gold/capture.sh")
    findings = driver.findings_for_captured_cpg(str(gp), sbom=None)
    return any(f.finding_type == "reachable_dangerous_sink" for f in findings)


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_vulnerable_fires(label, vuln, safe):
    assert _fires(vuln) is True, f"{label}: vulnerable export did not FIRE"


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_safe_silent(label, vuln, safe):
    assert _fires(safe) is False, f"{label}: safe export wrongly FIRED"
