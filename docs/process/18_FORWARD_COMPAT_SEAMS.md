# Doc 18 — Forward-Compatibility & v3–v4 Seams

| Field | Value |
|---|---|
| **Document** | 18 — Forward-Compatibility & v3–v4 Seams |
| **Tier** | 5 — Orchestration |
| **Status** | DRAFT FOR REVIEW |
| **Conforms upward to** | `SENTRY_V2_DESIGN.md` (§13 forward direction), `SENTRY_V2_ARCHITECTURE.md` |
| **Pairs with** | Doc 20 (names which seams v3/v4 depend on); this specifies each seam |
| **Defines** | the "Downstream/Forward" footer Docs 4–10 must carry |
| **Repo path** | `docs/process/18_FORWARD_COMPAT_SEAMS.md` |

> **How Claude Code must use this document.** These are the extension points v2 builds in **now** so that v3 (runtime) and v4 (active tracing) are *additive*, not a rewrite. Each seam states what v2 does today, what v3/v4 add, and a **do-not-foreclose rule**: the thing v2 must not do, because doing it would force a rebuild later. When you build a store or collector (Docs 4–10), check it against these rules and add the standing footer (§8). Building broad-but-proving-narrow only works if the narrow build keeps these seams open.

---

## 1. The principle: additive, not rewritten

v2 is built narrow (one language, one CVE, gold tier) but **fluid** — ready for what comes next without over-building it now. The way to get both is to identify the small number of places where a v2 shortcut would foreclose v3/v4, and avoid exactly those shortcuts while still building the minimal thing. Each seam below is one such place. None of them adds work to the v2 proof; each removes a future rewrite.

## 2. Seam A — Edges carry traversal-condition properties (the v4 seam)

- **What v2 does now.** v2 reachability edges (`RESOLVES_TO`, `ENTERS_AT`, `CONTAINS_CALL`) record *that* an edge exists and its `provenance`. The edge is modelled as a property-bearing relationship, not a bare link.
- **What v4 adds.** v4 active tracing needs to know *under what runtime condition* an edge fires (a guard, a branch, an auth check). v4 attaches **traversal-condition properties** to these same edges and walks them in real time to trace lateral movement.
- **Do-not-foreclose rule.** Do **not** collapse edges into a form that cannot carry per-edge properties (e.g. do not encode reachability as a single denormalised path string, and do not push edge semantics into node properties). Relationships stay first-class and property-bearing. v2 leaves the condition properties empty; v4 fills them. This is why provenance is on edges (Doc 2 §2.2) — the same place the v4 conditions will live.

## 3. Seam B — Partition-by-scan generalises to partition-by-event

- **What v2 does now.** Every system-graph element carries `scan_id` (+`commit_sha`); a scan reads/writes only its partition (Doc 2 §4). The version store records a `Delta` per scan.
- **What v4 adds.** v4's event load is a stream, not a scan — `Delta`-per-event, many partitions per second. Partition-by-property (not a database per scan) was chosen precisely so a runtime event stream is "more of the same axis," index-seekable, not a new storage model.
- **Do-not-foreclose rule.** Do **not** hard-code the assumption "one partition per commit" anywhere a query or write path could later see one-partition-per-event. Do not create a database per scan (Doc 2 §4.4). The partition key is the generalisation point; keep writes and reads partition-key-driven, not scan-count-driven.

## 4. Seam C — Provenance admits a runtime value

- **What v2 does now.** Provenance is `proven | declared | inferred | human`, load-bearing in the verdict, with the weakest-edge confidence rule (Doc 2 §2–3).
- **What v3 adds.** v3 runtime facts are a new kind of evidence — *observed at run time*. This is a new strength the enum admits through the **Doc 1 §9 extension procedure** (add the value, set its strength relative to the others, add the matching invariant). Because the provenance machinery is already the spine of confidence, a runtime fact slots into the same model rather than needing a parallel one.
- **Do-not-foreclose rule.** Do **not** treat provenance as a fixed 4-valued enum hard-wired into query logic such that a fifth value breaks it. Query forms read provenance by strength order, not by enumerating the four literals in ways that assume exactly four. The enum is extended, never replaced.

## 5. Seam D — Snapshots support faster live feeds

- **What v2 does now.** The reference graph is versioned as immutable snapshots; every `Finding` pins to a `snapshot_id`; reproducibility is defined against the pinned snapshot (Doc 2 §6).
- **What v3 adds.** Fast-moving reference signals (EPSS, CISA KEV) change daily; v3 snapshots the reference graph more often. The mechanism is unchanged — immutable snapshot + pin — only the cadence increases.
- **Do-not-foreclose rule.** Do **not** mutate canon in place or pin a `Finding` to "current" instead of a concrete `snapshot_id`. Reproducibility-against-pinned-snapshot must hold no matter how fast snapshots are produced. An NLP-model upgrade remains a snapshot boundary, never an in-place rewrite (Doc 2 §6).

## 6. Seam E — The system store generalises from rebuild to incremental update

- **What v2 does now.** The system graph is (re)built per scan via idempotent `MERGE`-on-`NODE KEY` (Doc 2 §5).
- **What v3 adds.** v3 updates the graph incrementally as code/runtime state changes, rather than rebuilding wholesale. Because identity is `MERGE`-by-key and deterministic (`uid`), an incremental update is "MERGE the changed subgraph" — an extension of the same operation, not a new write path.
- **Do-not-foreclose rule.** Do **not** rely on full-wipe-and-reload semantics or on any write that is not idempotent under `MERGE`-by-key. Every write must be re-runnable and key-addressable so incremental update is the same code with a smaller change set.

## 7. Seam F — The Wall and RBAC extend to runtime collectors

- **What v2 does now.** Collectors write facts; deterministic Cypher decides; the LLM narrates and never writes a verdict — enforced in code and at the privilege layer (`narrator_role` zero-write, `verdict_role` writes only `Finding` + join edges; Doc 3 §7).
- **What v3/v4 add.** Runtime/active collectors are new fact sources. They get their own role (e.g. `runtime_collector_role`) with write access to the system graph and nothing else — the **same** privilege pattern as `collector_role`. The Wall principle is unchanged; only the set of fact-writers grows.
- **Do-not-foreclose rule.** Do **not** grant any LLM-operated role write access to a verdict store, and do **not** let any new collector write `Finding`s or verdicts directly. New collectors are fact-writers, full stop. The Wall holds across every plane and version.

## 8. The standing "Downstream/Forward" footer (mandatory on Docs 4–10)

Every store and collector document (Docs 4–10) must end with this footer, filled in for that component. It forces each builder to state what consumes their component and which seam they must keep open — so forward-compatibility is checked at build time, not discovered at v3:

```
## Downstream / Forward
- Consumed by (downstream): <which control-plane queries / interaction-plane reads /
  v3 / v4 read this component's output — cite Doc 20 §3 rows>.
- Seams kept open: <which Doc 18 seams this component must not foreclose, and how it
  honours each do-not-foreclose rule>.
- v2 leaves empty / v3-v4 fills: <e.g. edge traversal-condition properties present but
  unset; provenance enum extensible; partition key event-ready>.
```

A store/collector doc without a completed footer is incomplete — the footer is part of the contract, the same way both-polarity fixtures are part of proving a capability.

## 9. Crosswalk

| This document | Design | Other docs |
|---|---|---|
| Additive forward direction | §13 | Doc 20 (downstream stages) |
| Edges carry conditions (v4) | §13 (v4) | Doc 1 (edges), Doc 2 §2.2 (provenance on edges) |
| Partition-by-event (v4) | §12.4, §13 | Doc 2 §4 |
| Provenance extensible (v3) | §5.7, §13 | Doc 1 §9, Doc 2 §2 |
| Snapshot cadence (v3) | §7.2, §13 | Doc 2 §6 |
| Incremental update (v3) | §13 | Doc 2 §5 |
| Wall across planes | §3.x | Doc 3 §7, CLAUDE.md §0 |

---

*End Doc 18. With Docs 17, 20, and 18 in place, the build has its order (17), its downstream map (20), and its forward seams (18) — the narrow, proven core is now specified to be built without foreclosing the system it grows into. Next: the stores (Docs 4–6), each carrying the §8 footer.*
