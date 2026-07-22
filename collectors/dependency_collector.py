"""
Doc 9 — Dependency Collector + the Bridge.

Parses a CycloneDX SBOM -> Dependency nodes, and builds the package<->module bridge
(:Dependency)-[:EXPORTS_MODULE]->(:CpgModule) (Doc 1 L4, Doc 2 s5.4) from a per-
ecosystem translation table. The bridge is mandatory; without it the flagship join
returns zero rows. CRITICAL: this collector does NOT read a `vulnerabilities` array
from the SBOM — the CVE is earned via the reference join, not read off the input
(Doc 11 s3, don't grade your own homework).

Provenance: a component with evidence.identity.methods technique 'manifest-analysis'
is `declared`; a heuristic identification is `inferred`. scope 'optional' (dev-only)
is carried so such deps do not raise production findings.
"""
from __future__ import annotations

import json
from pathlib import Path

from framework import Collector, bridge_provenance

# per-ecosystem package-name -> import-name table (Doc 9). Minimal seed for the gold case.
PYPI_MODULE_MAP = {
    "pyyaml": ("yaml", True),   # (import_name, declared_by_metadata)
}


def _evidence_provenance(component: dict) -> tuple[str, float | None, str | None]:
    ev = component.get("evidence", {}).get("identity", {})
    methods = ev.get("methods", [])
    technique = methods[0].get("technique") if methods else None
    conf = ev.get("confidence")
    prov = "declared" if technique == "manifest-analysis" else "inferred"
    return prov, conf, technique


class DependencyCollector(Collector):
    def collect(self, sbom_path: Path | str) -> dict:
        # Coerce to Path at the boundary. The dispatch front door hands this a plain str
        # (dispatch/driver._resolve_sbom returns os.path.join(...)/args["sbom_path"]), and a
        # bare str has no .read_text() -> "'str' object has no attribute 'read_text'". Wrapping
        # Path() here (the idiom every peer collector already uses) makes the entry point accept
        # str OR Path from any caller, so that class of crash can't recur. See
        # docs/robustness/attributeerror-str-object-has-no-attribu-70025555.md.
        sbom_path = Path(sbom_path)
        # An SBOM is an OPTIONAL artifact: the scan front door synthesizes a conventional
        # <root>/sbom.json that most repos do not ship, so an ABSENT SBOM is HONEST ABSENCE (no
        # Dependency facts, no bridge — the SILENT polarity correlate() documents), never a fatal
        # scan crash. A present-but-corrupt SBOM still fails closed at json.loads below. This is
        # the same live-scan defect surface: once the str/Path coercion above stopped the
        # AttributeError, the absent conventional path surfaced as FileNotFoundError.
        if not sbom_path.is_file():
            return self.batch()
        sbom = json.loads(sbom_path.read_text())
        assert "vulnerabilities" not in sbom, \
            "SBOM must not carry a vulnerabilities array (don't grade your own homework)"

        for comp in sbom.get("components", []):
            purl = comp.get("purl")
            name = comp.get("name")
            version = comp.get("version")
            if not (purl and name and version):
                continue  # not a complete package fact (e.g. a syft file/dir SOURCE component,
                          # which carries no purl) — a Dependency needs purl+name+version; skip it
            prov, conf, technique = _evidence_provenance(comp)
            props = {
                "purl": purl, "name": name, "version": version,
                "scope": comp.get("scope", "required"), "provenance": prov,
            }
            if conf is not None:
                props["evidence_confidence"] = conf
            if technique is not None:
                props["evidence_technique"] = technique
            self.emit_node("Dependency", props)

            # THE BRIDGE. Connect this package to the in-code module it exports. The
            # CpgModule target is authored by the CPG adapter (Doc 8) and must ALREADY
            # exist in this scan partition — this collector does NOT author it, it only
            # draws the EXPORTS_MODULE edge to it. A dangling edge here means the module
            # was never imported in code -> correctly no bridge -> the package is not
            # reachable (the populate step asserts the target exists and verifies the
            # edge landed, Doc 4 §3). Endpoints are matched by FULL node key
            # (scan_id + identity) so the edge is PARTITION-SCOPED and never bridges
            # across scans — CpgModule('yaml') exists in every partition that imports it.
            key = comp["name"].lower()
            if key in PYPI_MODULE_MAP:
                import_name, declared = PYPI_MODULE_MAP[key]
                self.emit_edge("EXPORTS_MODULE",
                               "Dependency", {"scan_id": self.scan_id, "purl": purl},
                               "CpgModule", {"scan_id": self.scan_id, "import_name": import_name},
                               {"provenance": bridge_provenance(declared)})
        return self.batch()
