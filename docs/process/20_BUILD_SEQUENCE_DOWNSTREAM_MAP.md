# Doc 20 — Build Sequence & Downstream Dependency Map

| Field | Value |
|---|---|
| **Document** | 20 — Build Sequence & Downstream Dependency Map |
| **Tier** | 5 — Orchestration (slots after Doc 17) |
| **Status** | DRAFT FOR REVIEW |
| **Conforms upward to** | `SENTRY_V2_DESIGN.md` (three planes), `SENTRY_V2_ARCHITECTURE.md` |
| **Continues** | Doc 17 ends at a proven data plane (P5/P6); this doc sequences everything after |
| **Pairs with** | Doc 18 (the concrete v3/v4 seams the data plane keeps open) |
| **Repo path** | `docs/process/20_BUILD_SEQUENCE_DOWNSTREAM_MAP.md` |

> **How Claude Code must use this document.** Doc 17 tells you how to build the data plane. This tells you what is built on top of it, in what order, and — critically — which data-plane decisions are load-bearing for that downstream work so they are gotten right *now*, while they are cheap to change. Do not start downstream stages before the data plane is proven (P5). When a data-plane decision has a downstream consumer named here, treat it as a constraint, not a preference.

---

## 1. Where this picks up

Doc 17 sequences the **data plane** and ends at the flagship proof (P5) and first breadth (P6). The data plane is the foundation; three things are built on top of it, in order, each depending on the one before:

```
   DATA PLANE (Docs 1-16, proven at P5)
        │  exposes: snapshot-pinned read shapes, the composite join surface,
        │           provenance on every node/edge, the Finding store, the version store
        ▼
   1. CONTROL PLANE  ── the deterministic verdict engine (the full version of P5's minimal query)
        ▼
   2. INTERACTION PLANE  ── narrator + chat + human review/triage
        ▼
   3. v3 (runtime / live events)
        ▼
   4. v4 (active intrusion tracing, real-time lateral movement)
```

Each stage consumes the data plane's stable shapes. The reason the data-plane contracts were frozen first (Tier 0) is precisely that all four of these stand on them.

## 2. The downstream stages, in build order

### Stage 1 — Control plane (the verdict engine)

The deterministic decision layer. P5 builds the *minimal* verdict query to prove the data plane carries the flagship signal; this stage builds it out:

- **The verdict-query library** — version-controlled Cypher over the composite database for each finding type, in **strict and provisional forms** (Doc 2 §3). Reads system + reference, writes `Finding` as `verdict_role`. Severity from reference CVSS; confidence from the weakest-edge rule. Never an LLM.
- **The collector-selection policy** — *the one place the LLM acts inside the control loop*: when a verdict query needs evidence the graph does not yet have, the LLM chooses which collector to run next. It selects *what to gather*, never *what the verdict is*. The query re-runs on the enriched graph. This is the live form of "the LLM only decides which collector to run next when evidence is missing."
- **The verdict registry** — which queries exist, what each asserts, the snapshot each pins. The control-plane analogue of the gate registry.

Depends on: the schema (frozen), the composite join surface, provenance-on-edges, the `Finding` store, snapshot pinning. All Tier 0.

### Stage 2 — Interaction plane

Everything a human touches. Built only once verdicts are deterministic (Stage 1):

- **The narrator** — reads finished `Finding`s and writes human-readable summaries. Runs as `narrator_role` (zero write to any verdict store, Doc 3 §7) — it physically cannot change a verdict, only describe one. Fills `Finding.summary`, which never affects the verdict.
- **Chat** — question-answering over the graph and the verdicts. Reads, never writes verdicts.
- **Human review / triage** — disposition of findings. A human edit writes `provenance: human` to the **scan-under-review's partition** (Doc 2 §7), and those facts carry forward by explicit migration on the next scan. Nothing is auto-remediated — human disposes.

Depends on: the `Finding` store, the access matrix / RBAC (the narrator's read-only grant), the human-fact carry-forward and partition rules.

### Stage 3 — v3 (runtime / live events)

The system graph gains runtime facts (what actually executed, what was actually reached at run time), turning static reachability into observed reachability. This is additive: it adds fact sources and a provenance value, not a new model. The seams that make it additive are specified in Doc 18.

Depends on: partition-by-scan generalizing to partition-by-event, provenance admitting a runtime value (via §9), the store's incremental-update path, the reference graph's faster-snapshot path.

### Stage 4 — v4 (active intrusion tracing, real-time lateral movement)

Real-time tracing of an active intrusion across the graph. Edges carry **traversal-condition properties** (when an edge "fires" at run time) and the version store records **delta-per-event**. v2 edges are modelled now so these conditions can ride on them without a schema break — the v4 seam.

Depends on: edges carrying traversal-condition properties, the delta-per-event version store, the Wall holding across planes (a `runtime_collector_role` extends RBAC without changing the principle).

## 3. Downstream dependency map (what consumes the data plane)

This is the table that makes the data-plane contracts load-bearing rather than arbitrary. Each row: a data-plane decision, who downstream depends on it, and therefore why it is frozen.

| Data-plane decision (Doc) | Downstream consumer | Why it must be stable now |
|---|---|---|
| Canonical schema, one shape (1) | Every verdict query, the narrator, v3/v4 collectors | A schema change breaks every query and test above it; the most expensive change in the system. |
| Provenance on every **edge** (2) | Control-plane confidence (weakest-edge); v4 traversal conditions ride on edges | If edges weren't provenance-bearing, confidence and v4 conditions would have nowhere to live. |
| The composite join surface (3) | The entire control plane (verdict queries) | The verdict engine *is* queries over this surface; read-many/write-one is the contract it relies on. |
| `Finding` store (1) | Narrator (reads), chat (reads), triage (disposes) | The interaction plane reads findings; their shape is its input contract. |
| Partition-by-scan + isolation (2) | Triage writes; v3/v4 partition-by-event | Reproducibility and human carry-forward depend on it; v4's event load is "more of the same partition". |
| Snapshot pinning (2) | Every `Finding` (reproducibility); v3 faster live feeds | A historical verdict reproduces against its pinned snapshot forever; v3 just snapshots more often. |
| The package↔module bridge (1,2) | Every reachable-dependency verdict | Without it the flagship join returns zero rows; every dependency finding depends on it. |
| RBAC = Wall at privilege layer (3) | Narrator (read-only), v3/v4 runtime collectors | The security property the whole system rests on; extending it must not weaken it. |
| Version store / `RejectedCandidate` (1) | The regression corpus; v4 delta-per-event | The corpus grows from it; v4 events extend it. |

## 4. What to get right NOW (because it is expensive to change later)

These are the data-plane decisions whose downstream consumers (above) make them effectively irreversible after build. They are the things to scrutinise hardest at Tier 0 review:

1. **The schema** — frozen; everything queries it.
2. **Provenance on edges** — v4 traversal conditions and control-plane confidence both ride on edges.
3. **Partition-by-scan** — generalises to v4's partition-by-event; a different choice now is a v4 rewrite.
4. **Snapshot pinning** — reproducibility is defined against it, forever.
5. **The bridge** — the join's existence depends on it.
6. **The Wall at the privilege layer** — the security guarantee the whole stack inherits.

Everything else (more languages, more CWEs, more collectors, the narrator's wording) is genuinely additive and can change freely after the fact.

## 5. Non-goals (explicitly out of scope for v2)

- **Auto-remediation.** Human disposes; v2 never fixes code automatically.
- **Runtime instrumentation.** That is v3; v2 is static-only.
- **Active response.** That is v4; v2 traces nothing live.
- **Breadth before the narrow proof.** No wide language/CWE coverage before P5 is green.
- **Multi-tenant SaaS / productisation concerns.** Out of scope; v2 proves the engine, not the product packaging.

Stating these as non-goals is itself load-bearing: it keeps the data-plane build from absorbing downstream scope and missing the narrow proof that is the actual milestone.

## 6. Crosswalk

| This document | Design | Other docs |
|---|---|---|
| Three planes, in build order | three-planes model | Doc 17 (data plane), Doc 18 (seams) |
| Control plane = deterministic verdict engine | §3.x, §8.6 | Doc 12 (gate analogue), Doc 2 (strict/provisional) |
| LLM selects collectors, never verdicts | §3.x (the Wall) | CLAUDE.md §0 |
| Narrator read-only / human disposes | §3.4, §11.3 | Doc 3 §7 (RBAC), Doc 2 §7 (carry-forward) |
| v3/v4 are additive on named seams | §13 (forward) | Doc 18 |

---

*End Doc 20. It names the seams v3/v4 depend on; Doc 18 specifies each seam concretely — what v2 does now, what v3/v4 add, and the explicit "do not foreclose" rule — and defines the Downstream/Forward footer every store and collector document must carry.*
