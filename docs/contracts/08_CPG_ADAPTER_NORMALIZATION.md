# Doc 8 — CPG Adapter Normalization

| Field | Value |
|---|---|
| **Document** | 08 — CPG Adapter Normalization (the big one) |
| **Tier** | 2 — Collectors |
| **Status** | DRAFT FOR REVIEW |
| **Conforms upward to** | Docs 1–7 (1–3 LOCKED), `SENTRY_V2_DESIGN.md` §5.1.1, Architecture A-C5.1 |
| **Companion file** | `collectors/cpg_adapter.py` |
| **Verified** | adapter reproduces both polarities + dispatch→provenance both ways (this session) |
| **Built in** | Phase P3 |
| **Repo path** | `docs/contracts/08_CPG_ADAPTER_NORMALIZATION.md` |

> **How Claude Code must use this document.** This is the most important collector — it produces the code region the reachability traversal walks. It wraps an existing CPG frontend and **normalizes its output to the canonical schema before write** (Doc 1 L2). The relabel is deterministic; the CALL dispatch type drives `RESOLVES_TO` provenance; every structural node gets `scan_id` + a synthesized `uid`. Build it so the emitted graph, assembled, carries the entry-point-to-sink path — that is the only thing that makes the flagship verdict possible.

---

## 1. What it does

The CPG adapter turns a code frontend's parse into canonical Sentry nodes and edges. The reference implementation wraps Python's `ast` (the gold case is Python); production adapters wrap **Joern / Fraunhofer / tree-sitter / CodeQL / Semgrep** and map each frontend's native node types to the **same** canonical labels. One canonical schema, many frontends (Doc 1 L1).

It emits: `CpgModule` (per import), `CpgMethod` (per function, plus external sinks like `yaml.load` with `is_external=true`), `CpgCall` (per call site), `EntryPoint` (from the entry-point identification step), and the edges `CONTAINS_CALL`, `RESOLVES_TO`, `ENTERS_AT` that make reachability traversable.

## 2. Normalize before write (the relabel is deterministic)

A frontend `METHOD`/`CALL`/etc. maps to `CpgMethod`/`CpgCall`/etc., **preserving the original type in `cpg_type`** — a deterministic relabel, never interpretation (Doc 1 §6). This is what keeps the collector on the right side of the Wall: it writes facts (this call exists, it resolves there), not judgements. Raw frontend constructs never reach the store. The OverflowDB→Neo4j export seam (Joern's native store is OverflowDB; it exports to a Neo4j format) is where the relabel, the `scan_id` partition, and the `uid` are *added* — none exist in raw frontend output.

## 3. The dispatch→provenance rule (the honesty mechanism)

The single most important normalization decision. The CPG `CALL.dispatchType` becomes `CpgCall.dispatch` and **drives the provenance of the `RESOLVES_TO` edge**:

- a **statically-dispatched** call (resolvable: a local function, or an attribute on a known import) → `STATIC_DISPATCH` → `RESOLVES_TO` is **`proven`**;
- a **dynamically-dispatched** call (through a variable/parameter — duck typing, DI, reflection) → `DYNAMIC_DISPATCH` → `RESOLVES_TO` is **`inferred`**, which caps any finding resting on that edge at `provisional` (Doc 2 §3).

This is exactly the case static analysis cannot prove, and the edge that records it says so. The adapter classifies dispatch by resolvability (`classify_dispatch`); the framework's `dispatch_to_provenance` sets the edge provenance.

## 4. Verified this session

`tests/test_collectors.py` (CPG section), run with no database:

- **Both polarities reproduced from the adapter's own output** — over the emitted edge set, the vulnerable target's `EntryPoint` reaches a `CpgMethod` whose `full_name` contains `yaml.load` (FIRES); the patched target does not (SILENT). This is the in-memory analogue of the in-graph reachability gate (G-GRAPH-REACH), proven from the real adapter, not a standalone oracle.
- **Dispatch→provenance both ways from real AST** — the `yaml.load` call is `STATIC_DISPATCH` → `proven`; the `raw_bytes.decode(...)` call (through a parameter) is `DYNAMIC_DISPATCH` → `inferred`. The honesty rule is shown working in both directions on actual code.
- Every emitted node/edge is schema-conformant (the framework validated each at emit time).

## 5. Phase mapping

Built in **P3** (the big one). Depends on the framework (P2). Its output plus the bridge (P4) is what the flagship verdict (P5) joins. The full per-frontend mapping tables (Joern/tree-sitter/CodeQL/Semgrep → canonical) are this document's expansion as those frontends are added.

## Downstream / Forward
- **Consumed by (downstream):** the control-plane reachability verdict (the system half of the flagship join, Doc 4 R1); v3 enriches these same nodes with runtime facts; v4 traces over `RESOLVES_TO`/`ENTERS_AT`.
- **Seams kept open (Doc 18):** **A** — `RESOLVES_TO`/`ENTERS_AT`/`CONTAINS_CALL` are emitted as first-class property-bearing edges (carrying provenance now) so v4 traversal-condition properties ride on them; **B** — `uid` and `scan_id` are on every node so partition-by-scan generalizes to partition-by-event; **C** — dispatch→provenance uses the enum, ready for a runtime-observed value.
- **v2 leaves empty / v3–v4 fills:** edge condition properties unset; additional CPG node types (`CpgBlock`/`ControlStructure`/`Identifier`/`Literal`) admitted via §9 when dataflow/taint lands; more frontends slot in behind the same canonical labels.

---

*End Doc 8. The adapter produces the reachable code region. Doc 9 builds the other half the flagship join needs — the dependency layer and the package↔module bridge without which the join returns zero rows.*
