"""
Doc 21 deps_container_iac — Syft SBOM collector (dep.syft-sbom unit).

Wraps Anchore Syft's CycloneDX SBOM output and NORMALIZES it to canonical Dependency
facts (Doc 1 L2, normalize-before-write). Syft is the *inventory* tool: it enumerates the
third-party packages a target declares/ships and records their purls. It does NOT decide
whether any package is vulnerable — that is the reference join's job at verdict time
(Doc 11 §3, don't grade your own homework). So this collector reads ONLY the component
inventory and, like the generic dependency_collector (Doc 9), refuses an SBOM that
carries a `vulnerabilities` array.

Every Dependency crosses framework.py::emit_node, so a record the schema does not allow
raises SchemaConformanceError and never becomes a write (the Wall, write side / I2). This
unit emits Dependency facts only; the package<->module bridge (EXPORTS_MODULE) belongs to
the CPG-aware dependency_collector (Doc 9) whose CpgModule target exists in-partition —
authoring a dangling bridge edge here would be out of scope and unresolvable.

Syft-specific shape: Syft records provenance in namespaced `properties`
(`syft:package:foundBy`, ...) rather than the generic CycloneDX `evidence.identity`
block. The honest provenance derivation (Doc 2 §2.5 spirit, and Dependency's allowed set
{declared, inferred, human}): a package cataloged from a *declared* manifest/lockfile is
`declared`; one recovered from a shipped *binary* is `inferred`. We read the cataloger; we
never guess a verdict.

Both polarities (§1.4) come from the committed real Syft captures under fixtures/syft_gold/:
  sbom.json      -> pkg:pypi/pyyaml@5.3.1  (the pinned-vulnerable target)
  sbom_safe.json -> pkg:pypi/pyyaml@6.0.1  (the patched target)
A collector that hardcoded or mangled the version would fail one polarity.
"""
from __future__ import annotations

import json
from pathlib import Path

from framework import Collector


def _syft_properties(comp: dict) -> dict:
    """Flatten a CycloneDX component's Syft `properties` list into a name->value dict.
    Syft repeats some names (e.g. syft:cpe23); last wins — we only read the unique
    foundBy, so the collision is harmless."""
    return {p.get("name"): p.get("value") for p in comp.get("properties", []) if p.get("name")}


def _provenance(comp: dict) -> tuple[str, str | None]:
    """Derive (provenance, evidence_technique) for a component, deterministically.

    Prefer the generic CycloneDX `evidence.identity` block when Syft emits it (newer
    Syft); otherwise fall back to Syft's namespaced `syft:package:foundBy` cataloger.
    A manifest/lockfile identification is `declared`; a binary-recovered one is
    `inferred`. Never `proven` — a package's presence is asserted by tooling, not proved
    by us, and Dependency does not allow proven anyway."""
    ev = comp.get("evidence", {}).get("identity", {})
    methods = ev.get("methods") or []
    if methods and methods[0].get("technique"):
        technique = methods[0]["technique"]
        return ("declared" if technique == "manifest-analysis" else "inferred"), technique
    found_by = (_syft_properties(comp).get("syft:package:foundBy") or "")
    if "binary" in found_by.lower():
        return "inferred", "binary-analysis"
    return "declared", "manifest-analysis"


def _ecosystem(purl: str) -> str | None:
    """The purl `type` — pkg:pypi/pyyaml@5.3.1 -> 'pypi' — the reference join's ecosystem
    key. None when the string is not a purl (defensive; Syft always emits pkg:...)."""
    if not purl.startswith("pkg:"):
        return None
    return purl[len("pkg:"):].split("/", 1)[0].split("@", 1)[0] or None


def _version(comp: dict, purl: str) -> str | None:
    """The component version. Prefer the explicit CycloneDX field; fall back to the purl's
    `@version` suffix so a purl-only component still keys correctly (version is a required
    Dependency property and the left side of the flagship version-range match)."""
    v = comp.get("version")
    if v:
        return v
    _, _, tail = purl.partition("@")
    return tail.split("?", 1)[0] or None


class SyftSbomCollector(Collector):
    def collect(self, sbom_path) -> dict:
        sbom = json.loads(Path(sbom_path).read_text())
        assert "vulnerabilities" not in sbom, \
            "Syft SBOM must not carry a vulnerabilities array (don't grade your own homework, Doc 11 §3)"

        for comp in sbom.get("components", []):
            purl = comp.get("purl")
            if not purl:
                continue  # non-package component (a file/OS entry Syft lists) — no purl to key on
            props = {
                "purl": purl,
                "name": comp.get("name"),
                "version": _version(comp, purl),
                "scope": comp.get("scope", "required"),
                "provenance": _provenance(comp)[0],
            }
            eco = _ecosystem(purl)
            if eco is not None:
                props["ecosystem"] = eco
            technique = _provenance(comp)[1]
            if technique is not None:
                props["evidence_technique"] = technique
            conf = comp.get("evidence", {}).get("identity", {}).get("confidence")
            if conf is not None:
                props["evidence_confidence"] = conf
            self.emit_node("Dependency", props)  # normalize-before-write; SchemaConformanceError guards it
        return self.batch()


def collect(sbom_path, *, scan_id: str = "syft-scan", commit_sha: str = "0" * 40,
            service_id: str | None = None) -> dict:
    """Parse a Syft CycloneDX SBOM at `sbom_path` into a framework batch of Dependency
    facts. scan_id/commit_sha are the partition keys framework.py stamps (Doc 2 §5); they
    default so the gate can call collect(path) with the capture alone."""
    return SyftSbomCollector(
        scan_id=scan_id, commit_sha=commit_sha, service_id=service_id
    ).collect(sbom_path)
