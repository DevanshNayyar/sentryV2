# Doc 6 — Version Store

| Field | Value |
|---|---|
| **Document** | 06 — Version Store |
| **Tier** | 1 — Stores |
| **Status** | DRAFT FOR REVIEW |
| **Conforms upward to** | Docs 1–3 (LOCKED), `SENTRY_V2_DESIGN.md` §12.2–12.4 |
| **Companion files** | `stores/version/write_records.cypher`, `stores/version/read_queries.cypher` |
| **Built in** | Phase P2+ (records written at scan end); feeds Doc 11 corpus |
| **Repo path** | `docs/contracts/06_VERSION_STORE.md` |

> **How Claude Code must use this document.** This is the append-only memory of the system: what was scanned, against which snapshot, what changed, and what was rejected. The physical database is `sentry-version` (Doc 3), writable only by `memory_role`, at scan end. It is never mutated — append only. It is the bridge between the loop's `FAILURES.md` and the regression corpus.

---

## 1. What this store is

The version store records the **history** the live system graph does not keep: scan metadata, snapshot metadata, per-scan deltas (time-travel), and the objective rejection log that becomes the regression corpus. It is append-only by design — history is never rewritten, which is what makes "reproduce scan X" and "what changed between scans" answerable.

## 2. What it owns (from the frozen schema)

| Purpose | Node |
|---|---|
| Scan metadata (commit + pinned snapshot) | `Scan` |
| Reference-snapshot metadata (authoritative home) | `Snapshot` |
| Change between scans (time-travel; v4 delta-per-event seam) | `Delta` |
| Objective rejection → regression fixture | `RejectedCandidate` |

These are metadata/record nodes; the version store holds no cross-store edges.

## 3. The write contract

Written only by `memory_role` (Doc 3 §7), at scan end. Append-only, idempotent MERGE-on-NODE-KEY (`stores/version/write_records.cypher`):

- **`Scan`** records `commit_sha`, `started_at`, and the `reference_snapshot_id` the scan pinned.
- **`Snapshot`** is the **authoritative record** of a reference snapshot — `created_at`, `extraction_model_version`. Reference-graph nodes (Doc 5) carry the matching `snapshot_id`.
- **`Delta`** records a single change vs the predecessor scan (`change_kind`, `element_ref`, `prev_scan_id`). Sized now for delta-per-event in v4.
- **`RejectedCandidate`** records an objective rejection — `rejection_reason` (e.g. `verdict_expected=fire,got=silent`), `candidate_kind`, and the `fixture_path` it became. **Objective data only, never narrative** (Doc 2, Doc 11 §7).

## 4. The read contract

`stores/version/read_queries.cypher`, read-only:

- **R1 — scan history:** the time-travel index (scans newest-first with their commit and pinned snapshot).
- **R2 — what changed in a scan:** the deltas vs predecessor.
- **R3 — snapshot registry:** which snapshots exist; the source for pin resolution.
- **R4 — regression corpus feed:** rejections that became fixtures.

## 5. The cross-store pin (INV-PIN)

`Finding.reference_snapshot_id` (in `sentry-system`) must resolve to a `Snapshot` (in `sentry-version`). Because the two live in different databases, **INV-PIN is a cross-store check** — verified as a set inclusion across both databases (`{Finding snapshot ids} ⊆ {Snapshot ids}`), not a single-database `EXISTS` subquery. The gate implements it that way (`test_graph_invariants.py::test_pin_snapshot_exists`); this is the one place the pinning invariant spans stores, and it is checked accordingly.

## 6. The rejection → regression pipeline

Every real failure the build catches becomes permanent. The loop's `FAILURES.md` (Doc 13 L3) carries the objective failing output; a `RejectedCandidate` records it here; Doc 11 §7 converts it into a regression fixture. The corpus therefore grows monotonically — the system gets harder to regress over time, by construction. The version store is the durable, queryable home of that pipeline.

## 7. Phase mapping

Records are written at scan end starting in **P2**; the rejection→regression pipeline is active from the first failing gate. No separate flagship dependency — it underpins reproducibility and the corpus throughout.

## Downstream / Forward
- **Consumed by (downstream):** pin resolution for every `Finding` (cross-store, §5); the regression corpus (Doc 11); time-travel queries the interaction plane surfaces; v4 reads the delta stream.
- **Seams kept open (Doc 18):** **B** — `Delta` is modelled per-change with a partition key, so delta-per-scan generalizes to v4 delta-per-event without a new model; the rejection log is objective-only so it remains a clean corpus source as volume grows.
- **v2 leaves empty / v3–v4 fills:** `Delta` granularity scales from per-scan to per-event; the append-only history is the substrate v4's real-time tracing extends.

---

*End Doc 6. With Docs 4–6, all three stores are specified against the locked contracts, each carrying its Downstream/Forward footer. Next in sequence: the collectors (Docs 7–10) that write into these stores — the collector framework first, then the CPG adapter (the big one), the dependency collector + bridge, and secret/config.*
