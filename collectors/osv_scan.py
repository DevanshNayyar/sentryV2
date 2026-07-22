"""
Doc 21 deps_container_iac — OSV-Scanner reference-fact collector (dep.osv-scanner unit).

Wraps Google osv-scanner's JSON output and NORMALIZES it to canonical REFERENCE vuln
facts (Doc 1 L2, normalize-before-write). osv-scanner queries the OSV.dev database for the
packages a target depends on and reports the matching advisories. Those advisories are
*reference* knowledge (the vuln catalog), NOT a product verdict about this codebase: this
collector records "OSV knows advisory X affects ecosystem/package range Y and aliases CVE
Z". Whether THIS scan's Dependency actually falls in that range — and whether the
vulnerable code is reachable — is the verdict layer's job (verdict/purl_match.py + the
reachability query), COMPUTED across the Wall at verdict time. This collector never writes
a Finding and never decides a verdict (CLAUDE.md §0). Like the OSV Cypher loader it is a
sibling of, it emits ONLY the structured-spine catalog facts; it does not "grade its own
homework" by joining to the scanned deps (Doc 11 §3).

Emitted reference shape — matches stores/reference/load_osv.cypher, the prior Cypher loader
for exactly this purl-native sublayer (Doc 5 §2):
  OsvVuln        {snapshot_id, osv_id}    one per advisory record (PYSEC-2021-142, GHSA-…)
  AffectedRange  {snapshot_id, uid}       one per affected package version-range
  Cve            {snapshot_id, cve_id}    one per CVE alias
  (OsvVuln)-[:AFFECTS_RANGE]->(AffectedRange)
  (OsvVuln)-[:ALIASES_CVE]->(Cve)         the purl-native -> CVE-spine bridge (reached WITHOUT a Cpe)

All reference facts are structured spine: reference_layer='structured_spine',
provenance='declared' (Doc 2 §2.5 — OSV's structured data is `declared`, never `proven` by
us; Cve/OsvVuln/AffectedRange only allow `declared`). AffectedRange.uid =
sha1(osv_id|ecosystem|package|introduced|fixed), byte-identical to the loader's
apoc.util.sha1(['osv_id|ecosystem|package|introduced|fixed']) so a Python-collected
snapshot and a Cypher-loaded one MERGE to the same node (Doc 2 §5.3 deterministic identity).

Partition: reference elements carry snapshot_id, NOT scan_id (CLAUDE.md §3). framework.py
stamps scan_id on every emit (it is built for system-graph collectors). The reference emit
helpers below go THROUGH framework.py — so SchemaConformanceError still guards every record
(normalize-before-write, I2) — and then strip the scan_id framework auto-stamped, because a
reference node keyed on snapshot_id must not also carry a system partition key.

Both polarities (§1.4) come from committed real osv-scanner captures under fixtures/osv_gold/:
  vuln.json  -> pyyaml 5.3.1: results carry PYSEC-2021-142 (+ its GHSA/CVE aliases) -> facts emitted
  safe.json  -> pyyaml 6.0.1: results == [] -> no vuln facts (SILENT)
A collector that hardcoded the id, or ignored the empty-results case, fails one polarity.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from framework import Collector


def _affected_uid(osv_id: str, ecosystem: str, package: str,
                  introduced: str | None, fixed: str | None) -> str:
    """AffectedRange identity — byte-identical to load_osv.cypher's
    apoc.util.sha1(['osv_id|ecosystem|package|introduced|fixed']) (a single pre-joined
    string) so a Python snapshot and a Cypher snapshot MERGE to the same node
    (Doc 2 §5.3). Missing bound -> empty segment, matching the loader's literal string."""
    joined = "|".join([osv_id, ecosystem or "", package or "", introduced or "", fixed or ""])
    return hashlib.sha1(joined.encode("utf-8")).hexdigest()


def _source_of(osv_id: str) -> str:
    """The OSV home database of an advisory id, deterministically: the id prefix lowercased
    (PYSEC-2021-142 -> 'pysec', GHSA-8q59-… -> 'ghsa'). `source` is a required OsvVuln
    property; this is a normalization of the id, never an interpretation."""
    return (osv_id.split("-", 1)[0] or "osv").lower()


def _range_bounds(rng: dict) -> tuple[str | None, str | None, str | None]:
    """Collapse an OSV range's ordered `events` list into (introduced, fixed, last_affected).
    Each event is a single-key dict ({introduced:'0'}, {fixed:'5.4'}); a range carries at
    most one of each bound."""
    introduced = fixed = last_affected = None
    for ev in rng.get("events", []):
        if "introduced" in ev:
            introduced = ev["introduced"]
        elif "fixed" in ev:
            fixed = ev["fixed"]
        elif "last_affected" in ev:
            last_affected = ev["last_affected"]
    return introduced, fixed, last_affected


class OsvScanCollector(Collector):
    """Reference collector: reads osv-scanner JSON, emits snapshot-partitioned vuln facts.

    Constructed with a snapshot_id (the reference partition). scan_id/commit_sha are only
    the framework's required constructor fields; the reference emit helpers strip the
    auto-stamped scan_id so no reference node/edge carries a system partition key (§3).
    osv-scanner reports the same advisory under every source path it found the package in,
    so identical node_keys recur across `results`; a seen-set keeps the batch de-duplicated
    (the store would MERGE them anyway, but a clean batch is honest about what was found)."""

    def __init__(self, snapshot_id: str, scan_id: str = "osv-scan", commit_sha: str = "0" * 40):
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

    def collect(self, osv_json_path) -> dict:
        report = json.loads(Path(osv_json_path).read_text())
        for result in report.get("results", []):
            for pkg in result.get("packages", []):
                for vuln in pkg.get("vulnerabilities", []):
                    self._ingest_vuln(vuln)
        return self.batch()

    def _ingest_vuln(self, vuln: dict) -> None:
        osv_id = vuln.get("id")
        if not osv_id:
            return  # an advisory with no id cannot be keyed — nothing honest to emit
        osv_key = {"snapshot_id": self.snapshot_id, "osv_id": osv_id}
        osv_props = {
            "osv_id": osv_id,
            "source": _source_of(osv_id),
            "reference_layer": "structured_spine",
            "provenance": "declared",
        }
        if vuln.get("summary"):
            osv_props["summary"] = vuln["summary"]
        if vuln.get("published"):
            osv_props["published"] = vuln["published"]
        self._node_once(("OsvVuln", osv_id), "OsvVuln", osv_props)

        # affected package ranges -> AffectedRange + AFFECTS_RANGE
        for aff in vuln.get("affected", []):
            pkgmeta = aff.get("package", {})
            ecosystem = pkgmeta.get("ecosystem")
            package = pkgmeta.get("name")
            if not ecosystem or not package:
                continue  # cannot key an AffectedRange without both — skip, never guess
            for rng in aff.get("ranges", []):
                introduced, fixed, last_affected = _range_bounds(rng)
                uid = _affected_uid(osv_id, ecosystem, package, introduced, fixed)
                ar_props = {
                    "uid": uid,
                    "ecosystem": ecosystem,
                    "package": package,
                    "reference_layer": "structured_spine",
                    "provenance": "declared",
                }
                if introduced is not None:
                    ar_props["introduced"] = introduced
                if fixed is not None:
                    ar_props["fixed"] = fixed
                if last_affected is not None:
                    ar_props["last_affected"] = last_affected
                self._node_once(("AffectedRange", uid), "AffectedRange", ar_props)
                self._edge_once(
                    ("AFFECTS_RANGE", osv_id, uid), "AFFECTS_RANGE",
                    "OsvVuln", osv_key,
                    "AffectedRange", {"snapshot_id": self.snapshot_id, "uid": uid})

        # CVE aliases -> Cve + ALIASES_CVE (the purl-native sublayer's bridge into the CVE
        # spine, reached with NO Cpe). Non-CVE aliases (GHSA/PYSEC) point at OTHER OsvVuln
        # records, not Cve nodes, so they are not materialized here.
        for alias in vuln.get("aliases", []):
            if not alias.startswith("CVE-"):
                continue
            cve_key = {"snapshot_id": self.snapshot_id, "cve_id": alias}
            self._node_once(
                ("Cve", alias), "Cve",
                {"cve_id": alias, "reference_layer": "structured_spine", "provenance": "declared"})
            self._edge_once(
                ("ALIASES_CVE", osv_id, alias), "ALIASES_CVE",
                "OsvVuln", osv_key, "Cve", cve_key)


def collect(osv_json_path, *, snapshot_id: str = "osv-snapshot") -> dict:
    """Parse an osv-scanner JSON report at `osv_json_path` into a framework batch of
    reference vuln facts (OsvVuln / AffectedRange / Cve + AFFECTS_RANGE / ALIASES_CVE).
    snapshot_id is the reference partition key (Doc 2 §5); it defaults so the gate can call
    collect(path) with the capture alone."""
    return OsvScanCollector(snapshot_id=snapshot_id).collect(osv_json_path)
