# Doc 9 — Dependency Collector & the Bridge

| Field | Value |
|---|---|
| **Document** | 09 — Dependency Collector & the Bridge |
| **Tier** | 2 — Collectors |
| **Status** | DRAFT FOR REVIEW |
| **Conforms upward to** | Docs 1–7 (1–3 LOCKED), `SENTRY_V2_DESIGN.md` §5.6.1 |
| **Companion file** | `collectors/dependency_collector.py` |
| **Verified** | emits conformant `Dependency` + resolves the bridge; SBOM carries no CVE (this session) |
| **Built in** | Phase P4 |
| **Repo path** | `docs/contracts/09_DEPENDENCY_COLLECTOR_BRIDGE.md` |

> **How Claude Code must use this document.** This collector produces the left side of the flagship join (the dependency) **and the bridge** that connects it to the code. The bridge is mandatory and must be built before any flagship-join read; without it the join returns zero rows on the gold case itself. The CVE is **earned through the reference join**, never read from the SBOM — do not parse a `vulnerabilities` array.

---

## 1. What it does

Parses a software bill of materials (CycloneDX) into `Dependency` nodes, and builds the package↔module bridge `(:Dependency)-[:EXPORTS_MODULE]->(:CpgModule)` from a per-ecosystem name-translation table. The dependency is keyed by `purl`; the bridge is what lets a verdict cross from a package identifier (`pkg:pypi/pyyaml`) to the in-code import name (`yaml`).

## 2. The bridge (LOCKED) — why it must exist first

The SBOM collector keys a package by `purl`; the CPG adapter (Doc 8) sees only the import name. **Different strings.** Without an explicit edge, the `Dependency` node and the code never structurally connect, and the flagship verdict returns zero rows (Doc 1 L4, Doc 2 §5.4). The bridge is that explicit edge, sourced from a per-ecosystem translation table (here, `pyyaml → yaml`). It is built **before** the flagship join is attempted. Provenance follows the fixed rule: `declared` where package metadata states the module, `inferred` otherwise (which caps a finding at `provisional`).

## 3. Provenance and scope from the SBOM

CycloneDX `evidence.identity` drives provenance: a `manifest-analysis` technique → `declared`; a heuristic identification → `inferred` (Doc 2 §2.5). The `evidence.identity.confidence` and technique are carried as properties. Component `scope` is carried too: a `scope: optional` (dev-only) dependency **must not raise production findings** — the system half read (Doc 4 R3) excludes it.

## 4. The SBOM grades nothing (don't grade your own homework)

The collector **asserts the SBOM has no `vulnerabilities` array** and never reads one. The CVE is discovered by joining the dependency to the reference graph (`MATCHES_CPE → AFFECTS → Cve`), not read off the input. Baking the CVE into the SBOM would let the system pass by reading its own answer (Doc 11 §3). The collector provides the *facts* (a package, a version, a module); the *verdict* is earned through the graph.

## 5. Verified this session

`tests/test_collectors.py` (dependency section), run with no database:

- the collector parses the real gold SBOM → `Dependency(pkg:pypi/pyyaml@5.3.1)` with `provenance=declared` (from manifest-analysis) and `scope=required`;
- the **bridge resolves** `pkg:pypi/pyyaml@5.3.1 → CpgModule(yaml)` via `EXPORTS_MODULE`;
- the SBOM is asserted to carry **no `vulnerabilities` array**.

All green. (The in-graph counterpart is G-GRAPH-BRIDGE in Doc 12, run when `infra/` is up.)

**In-graph (P4, `infra/` up).** `scripts/populate_dependency_bridge.sh` writes the `Dependency` + `EXPORTS_MODULE` bridge through the framework + store layer **as `collector_user`** into the same partitions the CPG adapter landed `CpgModule('yaml')` in — `cpg-vuln` and `cpg-patched` (Doc 8). `EXPORTS_MODULE` is a `sentry-system` edge, so the package and the module it exports must share a `scan_id`; the bridge is therefore **not** written into a fresh partition where no `CpgModule('yaml')` exists (it would dangle and the flagship join would return zero rows). Both polarities carry the bridge because the dependency is declared in both code versions — only *reachability* differs (P5). `tests/test_graph_invariants.py -k bridge` (G-GRAPH-BRIDGE / INV-BRIDGE) passes: in each partition the bridge `pkg:pypi/pyyaml@5.3.1 -[:EXPORTS_MODULE]-> CpgModule('yaml')` resolves (path count > 0) with provenance `declared`, and pyyaml bridges **only** to `yaml` (negative discipline). The populate round-trips both the `Dependency` node and the edge by key (a missing endpoint silently drops the edge, Doc 4 §3), and is idempotent (re-run leaves counts stable).

## 6. Phase mapping

Built in **P4**. Depends on the framework (P2). The bridge it builds is a precondition for the flagship verdict (P5) — which is why P5 depends on P4.

## Downstream / Forward
- **Consumed by (downstream):** every reachable-dependency verdict joins `Dependency` to the reference graph and traverses the bridge to the code (Doc 20 §3); the narrator surfaces the package/version on a finding.
- **Seams kept open (Doc 18):** **F** — the collector writes only facts (`Dependency`, the bridge edge), never a `Finding`; **E** — bridge and dependency writes are MERGE-by-key, ready for incremental update; **B** — partition-keyed for the event axis.
- **v2 leaves empty / v3–v4 fills:** the per-ecosystem translation table grows (npm/maven/...) behind the same `EXPORTS_MODULE` edge; runtime dependency facts (loaded-at-runtime) extend the same nodes in v3.

---

*End Doc 9. With the code region (Doc 8) and the dependency + bridge (Doc 9), the flagship join has both sides and the seam between them. Doc 10 adds breadth — secret and config collectors — proving the schema and framework carry finding types beyond reachability.*
