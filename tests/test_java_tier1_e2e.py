"""Gate G-JAVA-T1-E2E (registered in gate_registry.yaml) — Java Tier-1 captured-CPG end-to-end.

The CI-repeatable (no-Joern) counterpart to the live VulnerableApp scan: over committed
javasrc2cpg captures (fixtures/java_tier1_gold/, produced by capture.sh — a documented
prerequisite), the VULNERABLE export of each Tier-1 class FIRES `reachable_dangerous_sink` and the
SAFE export stays SILENT. Drives the SAME production path the live scan does
(`project_graphson -> JoernCpgAdapter.normalize -> correlate -> run_verdicts`), so this exercises
Unit 0's fqn-candidate resolution, the arg/sibling predicates, AND reachability together on real
Joern output — not synthetic dicts.

  * weak crypto:     AES/ECB + MD5            FIRE  |  AES/GCM + SHA-256              SILENT
  * XXE:             parse, no setFeature     FIRE  |  parse + disallow-doctype-decl  SILENT
  * insecure deser:  enableDefaultTyping()    FIRE  |  plain readValue               SILENT

Falsify: a symbol-only catalog / a predicate that ignores the argument or siblings turns a SAFE
export's SILENT assert RED; dropping Unit 0's method_full_name candidate turns a VULNERABLE
export's FIRE assert RED (the instance/chained Java sinks stop resolving).

Fail-closed: if capture.sh has not produced a fixture, pytest.fail (never silently green — §1.3).

Run: .venv/bin/python -m pytest tests/test_java_tier1_e2e.py -v
"""
from __future__ import annotations

from pathlib import Path

import pytest

from dispatch import driver

_FIX = Path(__file__).resolve().parents[1] / "fixtures" / "java_tier1_gold"

# (unit label, vulnerable fixture, safe fixture)
_CASES = [
    ("weak-crypto", "crypto_vulnerable.graphson.json", "crypto_safe.graphson.json"),
    ("xxe", "xxe_vulnerable.graphson.json", "xxe_safe.graphson.json"),
    ("insecure-deser", "deser_vulnerable.graphson.json", "deser_safe.graphson.json"),
]
_IDS = [c[0] for c in _CASES]


def _fires(fixture: str) -> bool:
    path = _FIX / fixture
    if not path.exists():
        pytest.fail(f"capture the java_tier1_gold fixtures first: ./fixtures/java_tier1_gold/capture.sh "
                    f"(missing {fixture}; never mark this gate green without the real export — §1.3)")
    findings = driver.findings_for_captured_cpg(str(path))
    return "reachable_dangerous_sink" in {f.finding_type for f in findings}


@pytest.mark.parametrize("unit,vuln,safe", _CASES, ids=_IDS)
def test_vulnerable_capture_fires(unit, vuln, safe):
    assert _fires(vuln), f"{unit}: the vulnerable capture must FIRE reachable_dangerous_sink"


@pytest.mark.parametrize("unit,vuln,safe", _CASES, ids=_IDS)
def test_safe_capture_silent(unit, vuln, safe):
    assert not _fires(safe), f"{unit}: the safe capture must stay SILENT"
