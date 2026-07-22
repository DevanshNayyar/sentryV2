# Doc 4 — Live System Graph

| Field | Value |
|---|---|
| **Document** | 04 — Live System Graph |
| **Tier** | 1 — Stores |
| **Status** | DRAFT FOR REVIEW |
| **Conforms upward to** | Docs 1–3 (LOCKED), `SENTRY_V2_DESIGN.md`, `SENTRY_V2_ARCHITECTURE.md` Part C |
| **Companion files** | `stores/system/write_upserts.cypher`, `stores/system/read_queries.cypher`, `collectors/system_store.py` (the store layer that executes them via collector_role) |
| **Asserted by** | `test_store_queries_conformance.py` (labels/edges ⊆ schema) + the graph gates (Doc 12) |
| **Built in** | Phase P2 (with Doc 7), exercised through P5 |
| **Repo path** | `docs/contracts/04_LIVE_SYSTEM_GRAPH.md` |

> **How Claude Code must use this document.** This is the per-scan working graph — the left side of the dual-graph join. It specifies the write contract collectors obey and the read shapes the control plane consumes. The physical database is `sentry-system` (Doc 3). Write only via the idempotent templates in `write_upserts.cypher`; every label and edge here is already constrained by `NODE KEY` + existence (Doc 3 §5), so a malformed write is rejected by the engine before the gate ever sees it.

---

## 1. What this store is

The live system graph holds everything Sentry knows about **one scan of one codebase**: the normalized CPG code region, the dependency / secret / config layers, the entry points, and the findings a verdict writes back. It is rebuilt or updated per scan and partitioned by `scan_id`. It is the half of the dual-graph join that changes every scan; the reference graph (Doc 5) is the half that does not.

## 2. What it owns (from the frozen schema)

| Layer | Nodes | Edges |
|---|---|---|
| Code (CPG, normalized) | `CpgMethod`, `CpgCall`, `CpgModule`, `CpgFile`, `CpgParameter`, `CpgReturn`, `EntryPoint` | `RESOLVES_TO`, `CONTAINS_CALL`, `ENTERS_AT`, `DEFINED_IN` |
| Dependency | `Dependency` | `EXPORTS_MODULE` (the bridge) |
| Secret / Config | `Secret`, `ConfigItem` | — |
| Finding | `Finding` | (`IS_INSTANCE_OF`, `MATCHES_CPE` are written here by the verdict via the composite) |

Identity, properties, and provenance rules for each are fixed in `schema.json` and Docs 1–2; this store does not redefine them.

## 3. The write contract

Every write (`stores/system/write_upserts.cypher`) obeys four rules, all already enforced or required by Tier 0:

1. **Idempotent MERGE-on-NODE-KEY.** `MERGE` on the node's key, then `SET` the rest. Re-running a write does not duplicate (NODE KEY). This is what makes re-scans and incremental update (seam E) clean.
2. **Provenance at write time.** Every node and edge gets its `provenance` in the same write, by the fixed derivation rules (Doc 2 §2.5) — `RESOLVES_TO` proven/inferred by dispatch, the `EXPORTS_MODULE` bridge declared/inferred by metadata. Never added later; the existence constraint would reject an untagged write anyway.
3. **Partition stamped.** `scan_id` (+`commit_sha`) on every node and edge. A collector for scan `S` writes only `scan_id = S`.
4. **Normalize before write.** Collectors write only canonical labels (Doc 1 L2); raw vendor constructs never reach this store. Structural nodes carry the deterministic `uid` (Doc 2 §5.3) computed by the adapter.

The bridge `(:Dependency)-[:EXPORTS_MODULE]->(:CpgModule)` is written **before** any flagship-join read is attempted, or the read returns zero rows (Doc 1 L4).

## 4. The read contract

`stores/system/read_queries.cypher` exposes the system half of the join, read-only:

- **R1 — reachability:** exposed `EntryPoint` → reachable sink `CpgMethod`, returning the path's per-edge provenance list (the input to the weakest-edge confidence rule, Doc 2 §3). This is the system half of the flagship conjunction.
- **R2 — dependency↔module:** a `Dependency` and the module it exports (bridge resolved).
- **R3 — in-scope dependencies:** excludes dev-only (`scope = optional`) so they cannot raise production findings (Doc 1, CycloneDX scope).
- **R4 — finding read:** what the narrator/interaction plane reads (never writes).

The cross-store join itself (system reads + reference reads → write `Finding`) is the control plane's, run over the composite database (Doc 20 Stage 1); this store exposes only its half.

## 5. Lifecycle and isolation

Rebuilt or incrementally updated per scan; partitioned by `scan_id`; a verdict for scan `S` reads `scan_id = S`. The only cross-partition write is the sanctioned human-fact carry-forward migration (Doc 2 §7), performed by `migration_role`. Written by `collector_role` and `migration_role`; the LLM's `narrator_role` has zero write here, and `verdict_role` may write only `Finding` + the two join edges (Doc 3 §7).

## 6. Phase mapping

Built in **P2** (system store + collector framework, with Doc 7); the CPG adapter (P3, Doc 8) and dependency collector + bridge (P4, Doc 9) populate it; the flagship verdict (P5) reads it.

## Downstream / Forward
- **Consumed by (downstream):** the control-plane verdict queries (Doc 20 §3 — schema, composite join surface, `Finding` store rows); the narrator and triage read `Finding`s (interaction plane); v3 adds runtime facts to this same graph; v4 traces over its edges.
- **Seams kept open (Doc 18):** **A** — edges (`RESOLVES_TO`, `ENTERS_AT`, `CONTAINS_CALL`) stay first-class and property-bearing so v4 traversal-condition properties ride on them (provenance already does); **B** — writes are partition-key-driven, not scan-count-driven, so partition-by-scan generalizes to partition-by-event; **E** — every write is idempotent MERGE-by-key, so rebuild generalizes to incremental update; **F** — only `collector_role`/`migration_role` write; no LLM role writes, no collector writes `Finding`s.
- **v2 leaves empty / v3–v4 fills:** edge traversal-condition properties present-but-unset; partition key event-ready; provenance enum extensible for a runtime value.

---

*End Doc 4. The system graph is the changing half of the join. Doc 5 specifies the immutable half — the reference knowledge graph — and Doc 6 the version store that records scans, snapshots, deltas, and the rejection corpus.*
