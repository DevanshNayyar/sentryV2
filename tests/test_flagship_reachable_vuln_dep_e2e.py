"""G-FLAGSHIP-REACHABLE-VULN-DEP-E2E — the flagship fires LIVE (no-DB, pinned reference fixture).

THE FLAGSHIP: ``reachable_vulnerable_dependency`` fires when a dependency whose VERSION is
known-vulnerable in the pinned reference canon has code that is actually REACHED from an entry
point (through the ``EXPORTS_MODULE`` bridge). Its ``decide()`` is already gate-proven at the
verdict level (tests/test_verdict_strict_provisional.py) and over the composite DB (P5,
G-GRAPH-REACH); this gate certifies the LIVE BINDING over a captured PyYAML CPG + an injected
reference fixture (no infra), exactly like the taint gates. The OSV loader that populates
``sentry-reference`` for real is a deferred follow-on (STARTER_PROMPTS.md #1).

THE DISCRIMINATOR IS VERSION — NOT a per-function catalog (that is the dangerous-sink verdict's
job). The flagship must work for ANY library, so the both-polarity split is driven by the
dependency VERSION and by REACHABILITY, isolating each conjunct of REACHABLE ∧ VULNERABLE:

  * vuln-version-USED   — pyyaml@5.3.1 (affected) + yaml.load reachable -> FIRES (both true).
  * patched-version     — pyyaml@6.0 (fixed) + the SAME reachable code -> SILENT (not vulnerable;
                          _match_cpe finds no affected cpe23 for 6.0). Isolates VULNERABLE.
  * vuln-version-UNUSED — pyyaml@5.3.1 (affected) but yaml is never imported/reached -> SILENT
                          (no bridge / unreached). Isolates REACHABLE.

The SBOM is passed as a PATH so the REAL ``DependencyCollector`` draws the ``EXPORTS_MODULE``
bridge; the reference is injected as the pinned ``reference_pin.json`` fixture. RED until
dispatch/driver.py (a) threads ``reference=`` through findings_for_captured_cpg -> run_verdicts and
(b) binds ``_run_reachable_vulnerable_dependency`` into ``_VERDICT_BINDINGS`` (auto-deriving the
sink from a reached external method in the vulnerable dependency's bridged module, building the
composite-read row, and calling ``reachable_vulnerable_dependency.decide()`` UNCHANGED). Falsify:
unbind it, drop the bridge, or drop the reference match -> the vuln-version-USED arm goes SILENT
(RED). No database.
"""
from pathlib import Path

import json

from dispatch import driver

_FIX = Path(__file__).resolve().parents[1] / "fixtures" / "pyyaml_gold"
_REFERENCE = json.loads((_FIX / "reference_pin.json").read_text())
_FLAGSHIP = "reachable_vulnerable_dependency"


def _fires(graphson: str, sbom: str) -> bool:
    """Run the live no-DB verdict hub over a captured CPG + a CycloneDX SBOM PATH + the pinned
    reference, and report whether the FLAGSHIP fired. Passing the SBOM as a PATH is what makes the
    real DependencyCollector draw the EXPORTS_MODULE bridge."""
    findings = driver.findings_for_captured_cpg(
        str(_FIX / graphson), sbom=str(_FIX / sbom), reference=_REFERENCE)
    return any(f.finding_type == _FLAGSHIP for f in findings)


def test_vulnerable_version_used_fires():
    # pyyaml@5.3.1 (affected) + yaml.load reachable -> the flagship FIRES.
    assert _fires("vulnerable.graphson.json", "sbom.json") is True, \
        "reachable pyyaml@5.3.1 must FIRE reachable_vulnerable_dependency"


def test_patched_version_silent():
    # SAME reachable code, but pyyaml@6.0 (fixed) -> not vulnerable -> SILENT (isolates VULNERABLE).
    assert _fires("vulnerable.graphson.json", "sbom_patched.json") is False, \
        "patched pyyaml@6.0 (same reachable code) must stay SILENT — version is the discriminator"


def test_vulnerable_version_unused_silent():
    # pyyaml@5.3.1 (affected) declared, but yaml is never used -> unreached -> SILENT (isolates REACHABLE).
    assert _fires("unused.graphson.json", "sbom.json") is False, \
        "an unused vulnerable dependency (no reachable code) must stay SILENT"
