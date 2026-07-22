"""
Doc 21 deps_container_iac — Anchore Grype vuln-scanner collector (dep.grype unit).

Wraps Anchore Grype's JSON output and NORMALIZES it to canonical REFERENCE vuln facts
(Doc 1 L2, normalize-before-write). Grype is architecturally the same kind of tool as
osv-scanner (dep.osv-scanner, its sibling): it takes a scan target, matches the packages
it finds against a vulnerability database, and reports the advisories that apply. Those
advisories are *reference* knowledge (the vuln catalog), NOT a product verdict about this
codebase: this collector records "Grype's DB knows advisory GHSA-… (aliasing CVE-Z) affects
ecosystem/package in range Y". Whether THIS scan's Dependency actually falls in that range —
and whether the vulnerable code is reachable — is the verdict layer's job (verdict/purl_match.py
+ the reachability query), COMPUTED across the Wall at verdict time. This collector never
writes a Finding and never decides a verdict (CLAUDE.md §0), and — exactly like osv_scan — it
does not "grade its own homework" by joining the advisory to the concrete scanned artifact
(Doc 11 §3): it emits ONLY the structured-spine catalog facts derived from each match's
`vulnerability` record. The concrete Dependency (the scanned package) is the inventory
collectors' job (syft_sbom, Doc 9); the match itself is the verdict's.

Because it is a vuln-catalog collector it emits the SAME canonical reference shape as osv_scan
(matches stores/reference/load_osv.cypher, Doc 5 §2), and reuses osv_scan's identity/source
derivation so a Grype-collected snapshot and an OSV-collected/Cypher-loaded one MERGE to the
same node when the advisory + range coincide (Doc 2 §5.3 deterministic identity):
  OsvVuln        {snapshot_id, osv_id}    one per advisory record (GHSA-8q59-…)
  AffectedRange  {snapshot_id, uid}       one per affected package version-range
  Cve            {snapshot_id, cve_id}    one per CVE alias (from relatedVulnerabilities)
  (OsvVuln)-[:AFFECTS_RANGE]->(AffectedRange)
  (OsvVuln)-[:ALIASES_CVE]->(Cve)         the purl-native -> CVE-spine bridge (reached WITHOUT a Cpe)

All reference facts are structured spine: reference_layer='structured_spine',
provenance='declared' (Doc 2 §2.5 — Grype's structured DB data is `declared`, never `proven`
by us; Cve/OsvVuln/AffectedRange only allow `declared`).

Partition: reference elements carry snapshot_id, NOT scan_id (CLAUDE.md §3). framework.py
stamps scan_id on every emit (it is built for system-graph collectors). The reference emit
helpers below go THROUGH framework.py — so SchemaConformanceError still guards every record
(normalize-before-write, I2) — and then strip the auto-stamped scan_id, because a reference
node keyed on snapshot_id must not also carry a system partition key.

Both polarities (§1.4) come from committed real Grype captures under fixtures/grype_gold/:
  vuln.json -> pyyaml 5.3.1: matches carries GHSA-8q59-q68h-6hv4 (+ CVE-2020-14343 alias) -> facts emitted (FIRE)
  safe.json -> pyyaml 6.0.1: matches == [] -> no vuln facts (SILENT)
A collector that hardcoded the id, or ignored the empty-matches case, fails one polarity.
"""
from __future__ import annotations

import json
from pathlib import Path

from framework import Collector
from osv_scan import _affected_uid, _source_of  # identity/source rules — byte-identical to the loader


def _fixed_version(vuln: dict) -> str | None:
    """The upper (exclusive) bound of the affected range, the OSV `fixed` bound.
    Grype states it structurally in `vulnerability.fix` when the advisory has a fix:
    {"versions": ["5.4"], "state": "fixed"}. Take the first fixed version. `None` when
    the advisory is unfixed ('not-fixed'/'unknown') — a deterministic read, never a guess."""
    fix = vuln.get("fix") or {}
    if fix.get("state") == "fixed":
        versions = fix.get("versions") or []
        if versions:
            return versions[0]
    return None


def _match_constraint(match: dict) -> str | None:
    """Grype's version constraint for this match, e.g. '<5.4 (python)'. Lives under
    matchDetails[].found.versionConstraint. Kept as the AffectedRange summary axis only;
    the machine-readable `fixed` bound comes from `vulnerability.fix` (`_fixed_version`)."""
    for det in match.get("matchDetails", []) or []:
        found = det.get("found") or {}
        vc = found.get("versionConstraint")
        if vc:
            return vc
    return None


def _ecosystem_of(artifact: dict) -> str | None:
    """The affected package's ecosystem — the reference-join key — derived from the
    artifact purl type (pkg:pypi/pyyaml@5.3.1 -> 'pypi'), falling back to the artifact
    `type` field ('python'). A deterministic normalization of what Grype emitted, never
    an interpretation."""
    purl = artifact.get("purl") or ""
    if purl.startswith("pkg:"):
        eco = purl[len("pkg:"):].split("/", 1)[0].split("@", 1)[0]
        if eco:
            return eco
    return artifact.get("type") or None


class GrypeScanCollector(Collector):
    """Reference collector: reads Grype JSON, emits snapshot-partitioned vuln catalog facts.

    Constructed with a snapshot_id (the reference partition). scan_id/commit_sha are only
    the framework's required constructor fields; the reference emit helpers strip the
    auto-stamped scan_id so no reference node/edge carries a system partition key (§3).
    Grype can report the same advisory under multiple matches/artifacts; a seen-set keeps
    the batch de-duplicated (the store would MERGE anyway, but a clean batch is honest
    about what was found)."""

    def __init__(self, snapshot_id: str, scan_id: str = "grype-scan", commit_sha: str = "0" * 40):
        super().__init__(scan_id=scan_id, commit_sha=commit_sha, service_id=None)
        self.snapshot_id = snapshot_id
        self._seen_nodes: set[tuple] = set()
        self._seen_edges: set[tuple] = set()

    # --- reference emit: THROUGH framework (validate) then strip the system scan_id (§3) ---
    def _ref_node(self, label: str, props: dict) -> None:
        props["snapshot_id"] = self.snapshot_id
        emitted = self.emit_node(label, props)   # normalize-before-write; SchemaConformanceError guards it
        emitted.pop("scan_id", None)             # reference nodes partition on snapshot_id, not scan_id

    def _ref_edge(self, rtype: str, from_label: str, from_key: dict,
                  to_label: str, to_key: dict) -> None:
        props = {"snapshot_id": self.snapshot_id, "provenance": "declared"}
        self.emit_edge(rtype, from_label, from_key, to_label, to_key, props)  # validated
        props.pop("scan_id", None)               # reference edges partition on snapshot_id, not scan_id

    def _node_once(self, key: tuple, label: str, props: dict) -> None:
        if key in self._seen_nodes:
            return
        self._seen_nodes.add(key)
        self._ref_node(label, props)

    def _edge_once(self, key: tuple, rtype: str, from_label: str, from_key: dict,
                   to_label: str, to_key: dict) -> None:
        if key in self._seen_edges:
            return
        self._seen_edges.add(key)
        self._ref_edge(rtype, from_label, from_key, to_label, to_key)

    def collect(self, grype_json_path) -> dict:
        report = json.loads(Path(grype_json_path).read_text())
        for match in report.get("matches", []):
            self._ingest_match(match)
        return self.batch()

    def _ingest_match(self, match: dict) -> None:
        vuln = match.get("vulnerability") or {}
        osv_id = vuln.get("id")
        if not osv_id:
            return  # an advisory with no id cannot be keyed — nothing honest to emit
        osv_key = {"snapshot_id": self.snapshot_id, "osv_id": osv_id}
        osv_props = {
            "osv_id": osv_id,
            "source": _source_of(osv_id),        # GHSA-… -> 'ghsa' (id-prefix normalization)
            "reference_layer": "structured_spine",
            "provenance": "declared",
        }
        if vuln.get("description"):
            osv_props["summary"] = vuln["description"]
        self._node_once(("OsvVuln", osv_id), "OsvVuln", osv_props)

        # affected package range -> AffectedRange + AFFECTS_RANGE. Grype ties the match to
        # one concrete artifact; the advisory's affected package is that artifact's name +
        # ecosystem, and the range's fixed bound is vulnerability.fix (introduced is not
        # stated by Grype for an upper-bound-only constraint -> left absent, never guessed).
        artifact = match.get("artifact") or {}
        ecosystem = _ecosystem_of(artifact)
        package = artifact.get("name")
        if ecosystem and package:
            introduced = None
            fixed = _fixed_version(vuln)
            uid = _affected_uid(osv_id, ecosystem, package, introduced, fixed)
            ar_props = {
                "uid": uid,
                "ecosystem": ecosystem,
                "package": package,
                "reference_layer": "structured_spine",
                "provenance": "declared",
            }
            if fixed is not None:
                ar_props["fixed"] = fixed
            self._node_once(("AffectedRange", uid), "AffectedRange", ar_props)
            self._edge_once(
                ("AFFECTS_RANGE", osv_id, uid), "AFFECTS_RANGE",
                "OsvVuln", osv_key,
                "AffectedRange", {"snapshot_id": self.snapshot_id, "uid": uid})

        # CVE aliases -> Cve + ALIASES_CVE (the purl-native sublayer's bridge into the CVE
        # spine, reached with NO Cpe). Grype records CVE aliases as relatedVulnerabilities
        # whose id starts with 'CVE-'; the GHSA-namespaced entries point at other advisory
        # records, not Cve nodes, so they are not materialized here.
        for rel in match.get("relatedVulnerabilities", []) or []:
            alias = rel.get("id")
            if not alias or not alias.startswith("CVE-"):
                continue
            cve_key = {"snapshot_id": self.snapshot_id, "cve_id": alias}
            self._node_once(
                ("Cve", alias), "Cve",
                {"cve_id": alias, "reference_layer": "structured_spine", "provenance": "declared"})
            self._edge_once(
                ("ALIASES_CVE", osv_id, alias), "ALIASES_CVE",
                "OsvVuln", osv_key, "Cve", cve_key)


def collect(grype_json_path, *, snapshot_id: str = "grype-snapshot") -> dict:
    """Parse a Grype JSON report at `grype_json_path` into a framework batch of reference
    vuln facts (OsvVuln / AffectedRange / Cve + AFFECTS_RANGE / ALIASES_CVE). snapshot_id is
    the reference partition key (Doc 2 §5); it defaults so the gate can call collect(path)
    with the capture alone."""
    return GrypeScanCollector(snapshot_id=snapshot_id).collect(grype_json_path)
