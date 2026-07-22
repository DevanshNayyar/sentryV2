# Doc 7 — Collector Framework

| Field | Value |
|---|---|
| **Document** | 07 — Collector Framework |
| **Tier** | 2 — Collectors |
| **Status** | DRAFT FOR REVIEW |
| **Conforms upward to** | Docs 1–6 (1–3 LOCKED), `SENTRY_V2_DESIGN.md` §5.1.1 |
| **Companion file** | `collectors/framework.py` |
| **Verified** | framework tests green this session (validator accept/reject, uid determinism, derivation rules) |
| **Built in** | Phase P2 |
| **Repo path** | `docs/contracts/07_COLLECTOR_FRAMEWORK.md` |

> **How Claude Code must use this document.** Every collector inherits this base. It makes *normalize-before-write* a thing the code enforces, not a thing you remember: a collector emits records through `emit_node`/`emit_edge`, which **validate against `schema.json` before the record can become a write**. A non-conformant record raises before it ever reaches Neo4j. Use the framework's `synthesize_uid` and provenance helpers — do not reimplement them; the identity and provenance rules are fixed (Doc 2) and must be identical across every collector.

---

## 1. What it is

The collector framework is the shared base class and the small set of rules every collector must apply identically: schema-conformance validation, the deterministic `uid`, and the fixed provenance-derivation rules. Collectors differ in *what* they read (code, SBOM, secrets); they must not differ in *how* they identify, tag, or shape what they write. The framework is where that sameness lives.

## 2. Normalize-before-write, enforced in code

`emit_node(label, props)` and `emit_edge(...)` call `validate_node` / `validate_edge`, which check against the frozen schema:

- the **label/relationship exists** in `schema.json` (an unknown label raises `SchemaConformanceError`);
- **all required properties are present** (including the partition key — `scan_id`/`snapshot_id` — which the schema lists as required);
- **provenance is in the enum AND in the label's `provenance_allowed`** set;
- **node-key properties are present**;
- for edges, the **endpoints match** the schema's `from`/`to`.

So a collector physically cannot accumulate a record that violates Tier 0. This is the second line behind the database constraints (Doc 3 §5) and complements the gate (Doc 12): the constraint rejects a bad *write*, the framework rejects a bad *record before the write*, the gate catches a valid-but-false *fact*.

## 3. The two things collectors must not improvise

- **Identity** — `synthesize_uid(scan_id, cpg_type, file, line, column, code)` is the exact Doc 2 §5.3 formula (`sha1` of the joined parts). Deterministic, scan-scoped, never random. Every structural node uses it so re-scans MERGE rather than duplicate.
- **Provenance derivation** — `dispatch_to_provenance` (STATIC→proven, DYNAMIC→inferred) and `bridge_provenance` (metadata-declared→declared, else inferred) are the fixed rules from Doc 2 §2.5. Provenance is never a judgement a collector makes; it is computed by these functions.

## 4. The output

A collector produces a validated **batch** (`{nodes, edges}`) of payloads that map 1:1 onto the parameterized MERGE templates in `stores/system/write_upserts.cypher` (Doc 4). The framework never talks to Neo4j — it produces validated facts; **the store layer (`collectors/system_store.py`, built in P2/S3) writes them**, MERGE-on-NODE-KEY through a `collector_role` session (the Wall, write side). This keeps the collector testable with no database (the language-level shadow of the write), which is exactly how it is verified.

## 5. Verified this session

`tests/test_collectors.py` (framework section): `synthesize_uid` is deterministic and scan-scoped; `dispatch_to_provenance` and `bridge_provenance` are correct both ways; the validator **accepts** a conformant `Dependency` and **rejects** an unknown label, a missing `provenance`, and a disallowed provenance value (e.g. `inferred` on `Cve`, which only allows `declared`). All green.

## 6. Phase mapping

Built in **P2** (with Doc 4). Every collector (P3 CPG, P4 dependency+bridge, P6 secret/config) is a subclass of this framework.

## Downstream / Forward
- **Consumed by (downstream):** every collector (Docs 8–10) and any future fact-writer; the store layer consumes its validated batches (Doc 4).
- **Seams kept open (Doc 18):** **E** — `emit_node` is MERGE-by-key-shaped, so the same collector output drives incremental update, not just full rebuild; **F** — the framework produces facts only; it has no path to write a `Finding` or a verdict, so new collectors (including v3/v4 runtime collectors) inherit the Wall by construction; **C** — provenance is validated against the enum read from the schema, so a §9 runtime-provenance extension flows through without code change.
- **v2 leaves empty / v3–v4 fills:** the validator is schema-driven, so new labels/edges/provenance values added via §9 are enforced automatically; a `runtime_collector` is just another subclass.

---

*End Doc 7. The framework is the base; Doc 8 is the first and largest subclass — the CPG adapter that normalizes a code frontend's output to the canonical schema and is what produces the reachable code region.*
