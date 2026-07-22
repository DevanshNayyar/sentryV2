"""G-DEP-SYFT — Syft SBOM -> Dependency (INV-REACH-POS/NEG-flavored: correct purl extraction).

collectors/syft_sbom.py::collect parses a REAL Syft CycloneDX SBOM into Dependency facts (purl +
version), skipping non-package components. Both polarities over real captures: the vulnerable target
yields Dependency pkg:pypi/pyyaml@5.3.1, the safe target yields @6.0.1 — so a collector that mangled
or hardcoded the version fails one side. RED (ModuleNotFound) until built. No DB.
"""
from __future__ import annotations

from _deps_helpers import capture, id_present, label_nodes

import syft_sbom  # built by dep.syft-sbom — RED until then


def test_syft_extracts_vulnerable_purl():
    b = syft_sbom.collect(capture("syft_gold", "sbom"))
    deps = label_nodes(b, "Dependency")
    assert deps, "expected a Dependency from the SBOM"
    assert id_present(b, "pkg:pypi/pyyaml@5.3.1"), "must emit the exact purl for the pinned package"


def test_syft_extracts_safe_purl():
    b = syft_sbom.collect(capture("syft_gold", "sbom_safe"))
    assert id_present(b, "pkg:pypi/pyyaml@6.0.1"), "the patched SBOM must yield the patched purl"


def test_syft_both_polarities_distinguish_version():
    vuln = syft_sbom.collect(capture("syft_gold", "sbom"))
    safe = syft_sbom.collect(capture("syft_gold", "sbom_safe"))
    assert id_present(vuln, "pkg:pypi/pyyaml@5.3.1") and not id_present(vuln, "pkg:pypi/pyyaml@6.0.1")
    assert id_present(safe, "pkg:pypi/pyyaml@6.0.1") and not id_present(safe, "pkg:pypi/pyyaml@5.3.1")
