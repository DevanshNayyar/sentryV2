"""Gates G-TAINT-{CMDI,PATH,REDIRECT,XSS,LDAP}-E2E — Tier-2 breadth, captured-CPG both-polarity.

Five more taint classes reusing the SAME engine as SQLi (FLOWS_TO collapse + reachable_tainted_sink
+ the driver binding) — each is just a source/sink/dangerous-arg signature in dispatch/taint_catalog.
Over committed javasrc2cpg exports (fixtures/java_tier2_gold/, capture.sh prerequisite) driven through
the production path, each VULNERABLE export (tainted request param into the injection argument) FIRES
reachable_tainted_sink and each SAFE export (a constant in the injection argument; the source does not
reach it) stays SILENT. Fail-closed (pytest.fail) until capture.sh has produced the fixtures.

  * cmd injection: Runtime.exec(cmd)           arg 1   |  exec("/bin/ls ...")         SILENT
  * path traversal: Paths.get(file)            arg 1   |  Paths.get("/fixed")         SILENT
  * open redirect: resp.sendRedirect(url)      arg 1   |  sendRedirect("/home")       SILENT
  * reflected XSS: out.write(q)                arg 1   |  out.write("static")         SILENT
  * LDAP injection: ctx.search(base, filter)   arg 2   |  search(base, "(uid=admin)") SILENT
"""
from pathlib import Path

import pytest

from dispatch import driver

_FIX = Path(__file__).resolve().parents[1] / "fixtures" / "java_tier2_gold"

# (class label, vulnerable fixture, safe fixture)
_CASES = [
    ("cmdi", "cmdi_vulnerable.graphson.json", "cmdi_safe.graphson.json"),
    ("path", "path_vulnerable.graphson.json", "path_safe.graphson.json"),
    ("redirect", "redirect_vulnerable.graphson.json", "redirect_safe.graphson.json"),
    ("xss", "xss_vulnerable.graphson.json", "xss_safe.graphson.json"),
    ("ldap", "ldap_vulnerable.graphson.json", "ldap_safe.graphson.json"),
]
_IDS = [c[0] for c in _CASES]


def _fires(fixture: str) -> bool:
    gp = _FIX / fixture
    if not gp.exists():
        pytest.fail(f"missing fixture {fixture}; run fixtures/java_tier2_gold/capture.sh")
    findings = driver.findings_for_captured_cpg(str(gp), sbom=None)
    return any(f.finding_type == "reachable_tainted_sink" for f in findings)


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_vulnerable_fires(label, vuln, safe):
    assert _fires(vuln) is True, f"{label}: vulnerable export did not FIRE"


@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_safe_silent(label, vuln, safe):
    assert _fires(safe) is False, f"{label}: safe export wrongly FIRED"
