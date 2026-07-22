# SKILL: reference-graph-build

**When to use:** building or refreshing an IMMUTABLE, snapshot-pinned reference canon in `sentry-reference` — the right side of the flagship join (CVE/CWE/CPE/CVSS, and OSV purl-native ranges). P1 seeds the gold `CVE-2020-14343` chain.

**Gate it must pass:** G-GRAPH-PROVENANCE + G-GRAPH-PARTITION — `pytest tests/test_graph_invariants.py -k "provenance or partition"`. Reference nodes must carry `provenance=declared` (structured spine), `reference_layer='structured_spine'`, and the `snapshot_id` partition; the gold chain must be present and pinned.

**References:** `stores/reference/load_snapshot.cypher` (the gold CVE chain, run as `reference_refresh_role`), `stores/reference/load_osv.cypher` (purl-native affected ranges), `scripts/load_reference_snapshot.sh`, `scripts/load_osv_snapshot.sh`. See also [[version-store-delta]] (the Snapshot METADATA home), [[provenance-enforcement]].

## Procedure
1. Pick a `snapshot_id` (e.g. `gold-2020-14343-v1`) and carry it on EVERY reference node and edge — the partition key for the immutable canon.
2. MERGE the structured spine: `Cwe`, `Cpe` (key `cpe23`), `Cve` (key `cve_id`), `Cvss`, with `reference_layer='structured_spine'` and `provenance='declared'` (sourced NVD API 2.0 / MITRE in production; literal seed here).
3. MERGE the structured mappings `(:Cve)-[:HAS_WEAKNESS]->(:Cwe)`, `-[:AFFECTS]->(:Cpe)`, `-[:HAS_SCORE]->(:Cvss)`, each carrying `snapshot_id` + `provenance='declared'`.
4. Load OSV purl-native ranges (`introduced`/`fixed`) under the SAME `snapshot_id`, with `ALIASES_CVE` resolving to the already-loaded `Cve` (load reference BEFORE OSV). Do NOT write a `MATCHES_PURL` edge — that cross-store join is computed by the verdict ([[version-store-delta]] pins it), not stored at load time.
5. Treat the snapshot as immutable once created: a correction is a NEW snapshot_id, never an in-place mutation of canon.

## Pitfalls
- Mutating an existing snapshot's nodes (canon is immutable — re-issue a new `snapshot_id`).
- Omitting `snapshot_id` on any node/edge — the pin (INV-PIN) and reproducibility break.
- Loading OSV before the reference Cve exists — `ALIASES_CVE` dangles.
- Writing the authoritative `Snapshot` METADATA node here — it lives in the VERSION store (Doc 6), written by `memory_role`; reference nodes only carry the matching `snapshot_id`.
