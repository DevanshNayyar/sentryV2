# SKILL: purl-module-bridge

**When to use:** building the MANDATORY package↔module bridge `(:Dependency {purl})-[:EXPORTS_MODULE]->(:CpgModule {import_name})` (Doc 1 L4, Doc 9). Without it the flagship reachability join returns ZERO rows on the gold case itself — build the bridge before proving any reachable-vulnerable-dependency verdict.

**Gate it must pass:** G-GRAPH-BRIDGE — `pytest tests/test_graph_invariants.py -k bridge`. The bridge must resolve `pkg:pypi/pyyaml@5.3.1 → CpgModule('yaml')` in EACH scan partition, and must NOT resolve to an unrelated module (a bridge that resolves to anything proves nothing).

**References:** `collectors/dependency_collector.py` (`DependencyCollector`, `PYPI_MODULE_MAP`), `collectors/framework.py` (`bridge_provenance`), `stores/system/write_upserts.cypher` (the `EXPORTS_MODULE` template), `scripts/populate_dependency_bridge.sh`. See also [[cpg-adapter-normalization]] (authors the `CpgModule` target), [[provenance-enforcement]].

## Procedure
1. Parse the CycloneDX SBOM → `Dependency` nodes (natural key `purl`; carry `scope`, and `provenance` from `evidence.identity.methods` per [[provenance-enforcement]]). ASSERT the SBOM has no `vulnerabilities` array — the CVE is earned via the reference join, never read off the input (Doc 11 §3, "don't grade your own homework").
2. For each ecosystem, translate package name → import name from a per-ecosystem table (`PYPI_MODULE_MAP`: `pyyaml → ("yaml", declared=True)`), carrying whether package metadata DECLARES the module.
3. Draw `EXPORTS_MODULE` to the `CpgModule` the CPG adapter ALREADY authored in this partition — this collector does NOT mint the module. Match BOTH endpoints by full node key (`scan_id` + identity) so the edge is partition-scoped and never bridges across scans.
4. Set edge provenance via `framework.bridge_provenance(declared)`: `declared` if package metadata states the module, else `inferred` (Doc 2 §2.5).
5. Populate step asserts the target `CpgModule` exists and verifies the edge landed (node AND edge round-trip).

## Pitfalls
- `purl == import_name` shortcut — they differ (`PyYAML` → `yaml`); always go through the translation table.
- Authoring the `CpgModule` here — it belongs to the CPG adapter; a dangling edge means the module was never imported (correctly no bridge → not reachable).
- Cross-partition endpoints (omitting `scan_id` on a key) — the edge would bridge scans and break partition isolation.
- Reading the SBOM's `vulnerabilities` array to shortcut the CVE — grading your own homework; the gate's whole point is the reference join earns it.
