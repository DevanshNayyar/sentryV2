# Doc 1 — Canonical Schema Specification

| Field | Value |
|---|---|
| **Document** | 01 — Canonical Schema Specification |
| **Tier** | 0 — Contracts (freeze first) |
| **Status** | DRAFT FOR REVIEW |
| **Conforms upward to** | `SENTRY_V2_DESIGN.md`, `SENTRY_V2_ARCHITECTURE.md` (Parts A–I) |
| **Machine companion** | `schema/schema.json` (the source of truth; this document explains it) |
| **Asserted by** | `tests/` schema-conformance gate (Doc 12) |
| **Repo path** | `docs/contracts/01_CANONICAL_SCHEMA.md` |

> **How Claude Code must use this document.** `schema/schema.json` is authoritative for *what exists*. This markdown is authoritative for *why it exists and how to conform*. When the two appear to disagree, the JSON wins on structure (labels, properties, keys) and this document wins on intent (which rule, which invariant, why locked). Do not invent labels, edge types, or properties that are absent from `schema.json`. To add one, follow the extension procedure in §9 — never widen the schema silently inside a collector.

---

## 1. Purpose and scope

This is the single frozen vocabulary for the Sentry v2 data plane. Every collector writes only what is declared here; every test asserts against it; the verdict query (control plane) is written once against these shapes. Freezing it first is deliberate: schema drift is the most expensive failure mode in an agent-driven build, because a single inconsistent label silently breaks every downstream query and test (Architecture, Part A, the Wall depends on a stable shape to decide over).

Scope is the **three stores of the data plane**: the per-scan system graph, the immutable reference knowledge graph, and the version store. This document does **not** define the verdict logic (control plane), the narrator, or runtime/v3/v4 behaviour. It defines the data those layers stand on.

## 2. LOCKED invariants (do not relitigate)

These are carried from the Design and Architecture authorities and are non-negotiable at this layer.

- **L1 — One canonical schema.** There is exactly one Sentry Core schema. All code in the graph conforms to it regardless of which CPG frontend produced it (Architecture A-C5.1).
- **L2 — Adapters normalize before write.** Every collector translates its source's native output into these labels *before any fact reaches storage*. A collector that writes raw vendor constructs is a defect (Design §5.1.1).
- **L3 — Provenance on every node and edge.** Every node and every relationship carries exactly one `provenance` value from the enum. It is load-bearing in the verdict, not decoration (Design §5.7; full semantics in Doc 2).
- **L4 — The bridge exists before the flagship join is proven.** `(:Dependency)-[:EXPORTS_MODULE]->(:CpgModule)` is mandatory. Without it the flagship verdict returns zero rows on the gold case itself (Design §5.6.1).
- **L5 — The reference graph is read-only canon, immutable, snapshot-pinned.** A scan never writes to it; every verdict pins to a `snapshot_id` (Design §7.2).
- **L6 — Partition by scan.** Every system-graph element carries `scan_id` (and `commit_sha` where applicable); every reference element carries `snapshot_id` (Design §12.4).
- **L7 — Identity is database-enforced.** Node identity is a `NODE KEY` constraint (composite uniqueness + mandatory key-presence). Enterprise edition (Doc 3).

## 3. The three layers of identity (read this before the catalog)

Sentry distinguishes three classes of node identity. Getting this right is what makes re-scans idempotent and partitions clean.

1. **Natural global identity + partition key.** The node has a real-world unique name. Identity = that name plus the partition key. Examples: `Dependency` → `(scan_id, purl)`; `CpgMethod` → `(scan_id, full_name)`; `Cve` → `(snapshot_id, cve_id)`.
2. **Synthesized `uid` + partition key.** The node (mostly CPG structural nodes) has no stable global name. The adapter computes a deterministic `uid` so that re-scanning unchanged code MERGEs onto the same node. Formula in Doc 2 §5.3. Examples: `CpgCall`, `EntryPoint`, `Finding`.
3. **Singleton-per-partition.** `Scan` (`scan_id`), `Snapshot` (`snapshot_id`).

`NODE KEY` enforces both presence and uniqueness of the key in one declared constraint, which is why identity, partitioning, and key-presence are guaranteed together at the database layer rather than checked separately in code.

## 4. Node catalog

Grouped by layer. Full property lists, types, and `node_key` are in `schema.json`; this is the orientation map. **F** marks nodes required for the flagship reachable-vulnerable-dependency path.

### 4.1 Code region (CPG, normalized to canonical)

| Label | F | Identity | Role |
|---|---|---|---|
| `CpgModule` | ✓ | `(scan_id, import_name)` | The importable module as seen in code (`yaml`). **Bridge target.** |
| `CpgMethod` | ✓ | `(scan_id, full_name)` | A function/method definition. A sink or an entry handler is a `CpgMethod`. |
| `CpgCall` | ✓ | `(scan_id, uid)` | A call site. `RESOLVES_TO` a `CpgMethod`; `dispatch` drives that edge's provenance. |
| `CpgFile` | | `(scan_id, uid)` | A source file; indexes code to file-system location. |
| `CpgParameter` | | `(scan_id, uid)` | Method parameter; dataflow support (v3-relevant). |
| `CpgReturn` | | `(scan_id, uid)` | Method return; dataflow support. |
| `EntryPoint` | ✓ | `(scan_id, uid)` | Externally-triggerable entry (HTTP/CLI/job/lambda). Reachability starts here; `exposure` says if it crosses the trust boundary. |

The canonical code labels are a **bounded subset** of the full CPG node space, chosen to cover the flagship path plus the dataflow extension slot. Every canonical code node carries `cpg_type` recording its original CPG node type (e.g. `METHOD`, `CALL`) for traceability back to the CPG spec (R15–R19). Additional CPG node types are admitted only through §9.

### 4.2 Dependency / secret / config layers

| Label | F | Identity | Role |
|---|---|---|---|
| `Dependency` | ✓ | `(scan_id, purl)` | A declared third-party package. Left side of the flagship join. Carries `scope` (dev-only deps don't raise prod findings). |
| `Secret` | | `(scan_id, fingerprint, location)` | A leaked credential. `fingerprint` is a non-reversible hash — the value itself is never stored. |
| `ConfigItem` | | `(scan_id, resource_path)` | A security-relevant configuration setting. |

### 4.3 Finding layer

| Label | F | Identity | Role |
|---|---|---|---|
| `Finding` | ✓ | `(scan_id, uid)` | Produced by a verdict query (control plane). The **one** write a composite verdict transaction performs into `system`. Records `verdict_query_version`, `reference_snapshot_id`, and `confidence` (strict/provisional). Display-only until a human disposes. |

### 4.4 Reference knowledge graph (separate DB, immutable, snapshot-pinned)

| Label | F | Identity | Layer | Role |
|---|---|---|---|---|
| `Cve` | ✓ | `(snapshot_id, cve_id)` | structured_spine | NVD CVE. Carries KEV flag + EPSS as properties. |
| `Cwe` | ✓ | `(snapshot_id, cwe_id)` | structured_spine | MITRE weakness class. The join class for a `Finding`. |
| `Cpe` | ✓ | `(snapshot_id, cpe23)` | structured_spine | NVD product identifier. Exact join target for a `purl`. |
| `Cvss` | ✓ | `(snapshot_id, cve_id, version)` | structured_spine | A CVSS scoring (separate node — one CVE has many CVSS versions). |
| `ExtractedEntity` | | `(snapshot_id, uid)` | nlp_enrichment | An NLP-extracted entity over CVE/CWE text. **Always `provenance=inferred`,** distinct label, distinct layer — can never be confused with the exact spine. |

The **structured-spine vs nlp-enrichment split is mandatory** (Design §7.2): a consumer must always be able to tell which reference facts are exact (declared) and which are extracted (inferred). The two never share a label.

### 4.5 Version store (separate DB)

| Label | Identity | Role |
|---|---|---|
| `Scan` | `(scan_id)` | Metadata for one scan; records the commit and the pinned `reference_snapshot_id`. |
| `Snapshot` | `(snapshot_id)` | Metadata for one immutable reference snapshot; every Finding pins to one; records `extraction_model_version`. |
| `Delta` | `(scan_id, uid)` | An append-only change between scans (time-travel). Sized now for delta-per-event in v4. |
| `RejectedCandidate` | `(uid)` | An objective rejection record → becomes a regression fixture. Objective data only, never narrative (Design §12.2–12.3). |

## 5. Relationship catalog

**F** marks edges required for the flagship path. The four edges in `flagship_path.zero_rows_without` are the ones whose absence silently returns zero rows.

| Type | F | From → To | DB | Role |
|---|---|---|---|---|
| `EXPORTS_MODULE` | ✓ | `Dependency → CpgModule` | system | **The bridge (LOCKED).** Package namespace → in-code import namespace. `declared` if package metadata states the module, else `inferred` (caps finding at provisional). |
| `RESOLVES_TO` | ✓ | `CpgCall → CpgMethod` | system | Resolved call. Reachability backbone. `STATIC_DISPATCH→proven`, `DYNAMIC_DISPATCH→inferred`. |
| `CONTAINS_CALL` | ✓ | `CpgMethod → CpgCall` | system | A method body contains this call site. |
| `ENTERS_AT` | ✓ | `EntryPoint → CpgMethod` | system | Entry dispatches into this method. Reachability origin. |
| `ENRICHES` | | `ExtractedEntity → Cve` | reference | NLP annotation. Always `inferred`. |
| `HAS_WEAKNESS` | ✓ | `Cve → Cwe` | reference | NVD CVE→CWE. |
| `AFFECTS` | ✓ | `Cve → Cpe` | reference | NVD CVE→CPE (affected products). |
| `HAS_SCORE` | ✓ | `Cve → Cvss` | reference | CVE→CVSS scoring. |
| `CWE_CHILD_OF` | | `Cwe → Cwe` | reference | CWE hierarchy. |
| `DEFINED_IN` | | `CpgMethod → CpgFile` | system | Method defined in file. |
| `IS_INSTANCE_OF` | ✓ | `Finding → Cwe` | composite | **The weakness-class join.** Model proposes CWE-N, a check confirms, the edge is written. Spans system→reference via the composite DB. |
| `MATCHES_CPE` | ✓ | `Dependency → Cpe` | composite | **The exact structured join.** `purl` matches `Cpe` by identifier (no NLP). `proven`. |

### 5.1 The two cross-store joins

The dual-graph join is two edges that cross from the system graph into the reference graph: `IS_INSTANCE_OF` (weakness class, via classification) and `MATCHES_CPE` (exact purl↔CPE identifier match). Because these span two constituent databases, they are evaluated through the **composite database** (`sentry-fabric`) inside the verdict transaction — which is allowed precisely because that transaction *reads* both constituents and *writes* to only one (`system`). This is the structural reason the data plane must expose stable, snapshot-pinned read shapes: the control plane joins across them. (Doc 3 §4 specifies the composite DB; Architecture A-C4.)

## 6. CPG normalization: the dispatch→provenance rule

The code region is built by wrapping existing CPG frontends (Joern, Fraunhofer, tree-sitter, CodeQL, Semgrep) and **normalizing their output to the canonical labels above before write** (L2). The full per-frontend mapping tables live in Doc 8 (CPG Adapter Normalization); this contract fixes only the parts the schema depends on:

- A frontend `METHOD`/`CALL`/etc. maps to `CpgMethod`/`CpgCall`/etc., preserving the original type in `cpg_type`. This is a **deterministic relabel, not interpretation** — it preserves the collectors-write-facts invariant (Design §5.1.1).
- The CPG `CALL.dispatchType` becomes the canonical `CpgCall.dispatch`, and **drives the provenance of the `RESOLVES_TO` edge**: `STATIC_DISPATCH → proven`, `DYNAMIC_DISPATCH → inferred`. This is the single most important honesty mechanism in the code region — a dynamically-dispatched call (reflection, duck typing, DI) is exactly the case static analysis cannot prove, so the edge that records it is marked `inferred`, which (Doc 2 §3) caps any finding resting on it at `provisional`.

The OverflowDB→Neo4j export seam (Joern's native store is OverflowDB; it exports to a Neo4j-compatible format) is where normalization, partition keys (`scan_id`), and the bridge are *added* — none of these exist in raw frontend output. That seam is specified in Doc 8.

## 7. The reference graph in the schema

The reference graph is constructed once and refreshed as immutable snapshots (Design §7.2). Sources and the structured spine:

- **Structured spine (exact, `declared`):** NVD `CVE` → `Cwe` (`HAS_WEAKNESS`), `CVE` → `Cpe` (`AFFECTS`), `CVE` → `Cvss` (`HAS_SCORE`), MITRE `Cwe` hierarchy (`CWE_CHILD_OF`). Enriched with **CISA KEV** (`is_kev`, `kev_date` on `Cve`) and **EPSS** (`epss_score`, `epss_percentile` on `Cve`) — these feed exploitability/exposure scoring (Design R32).
- **NLP enrichment (extracted, `inferred`):** `ExtractedEntity` nodes via `ENRICHES`, kept in the distinct `nlp_enrichment` layer. The `extraction_model_version` is recorded on every extracted node and on the `Snapshot`; **a change to the extraction model is a new snapshot boundary**, never a silent rewrite (Design §7.2).

Every reference node carries `snapshot_id`. Every `Finding` carries the `reference_snapshot_id` it joined against, so a historical scan reproduces against that exact snapshot rather than drifted current canon — the precise definition of reproducibility (Design §1.4).

## 8. Property conventions

- Types are the simple set: `STRING`, `INT`, `FLOAT`, `BOOL`, `LIST<STRING>`, `DATETIME`.
- `provenance` is mandatory everywhere and constrained to the enum.
- Partition keys (`scan_id`/`commit_sha` on system, `snapshot_id` on reference) are mandatory on their respective stores and enforced by `NODE KEY`.
- `uid` (where present) is the deterministic synthesized identity (Doc 2 §5.3) — never a random value, or re-scans would duplicate nodes.
- Narrator-written fields (e.g. `Finding.summary`) are explicitly marked and **never affect the verdict** — they are filled after the verdict concludes (the Wall, Architecture A-A1).

## 9. Extension procedure (how the schema grows without drifting)

The schema is **closed but extensible**. To add a node label, edge type, or property:

1. Add it to `schema.json` with full identity, required properties, provenance rules, and a `required_for_flagship` flag.
2. State which Design/Architecture section authorizes it (or open a decision if none does — do not add unauthorized structure).
3. Add or update the corresponding `validation_invariants` entry so the gate checks it.
4. If it is a code node, add its frontend mapping to Doc 8.
5. Bump `schema_version`.

A collector that emits a label/edge/property not present in `schema.json` is a **schema-conformance defect** and must fail the gate (INV-PROV-NODE/REL and the conformance check in Doc 12). Adding it through the procedure above is the only legitimate path.

## 10. How the gate validates conformance

The verification harness (Doc 12) loads `schema.json` and asserts the `validation_invariants` against any populated graph. The schema-level invariants are: provenance present and in-enum on every node (`INV-PROV-NODE`) and edge (`INV-PROV-REL`); partition keys present on system (`INV-PART-SYS`) and reference (`INV-PART-REF`); the bridge resolves on the gold fixture (`INV-BRIDGE`); both reachability polarities (`INV-REACH-POS` fires on the vulnerable fixture, `INV-REACH-NEG` stays silent on the patched fixture); snapshot pinning (`INV-PIN`); and the RBAC Wall (`INV-RBAC-WALL`, narrator cannot write). Identity and confidence semantics are gated additionally per Doc 2.

These invariants are necessary but not sufficient: passing them means the *shape* is correct, not that the *facts* are true. Fact-correctness is caught by the both-polarity oracle (Doc 11) — a collector can write a schema-valid but false edge, and only the known-bad/known-safe fixtures catch that. Both layers stay.

## 11. Crosswalk to the authorities

| This document | Design | Architecture |
|---|---|---|
| Canonical schema, one shape | §5.1.1 | A-C5.1 |
| Adapters normalize before write | §5.1.1 | A-C5.1 |
| EXPORTS_MODULE bridge (LOCKED) | §5.6.1 | A-B5 |
| Provenance on every node/edge | §5.7 | A-(access matrix) |
| Reference graph immutable, snapshot-pinned | §7.2 | A-C |
| Dual-graph join (IS_INSTANCE_OF, MATCHES_CPE) | §7.3 | A-C4 |
| Scan partitioning / isolation | §12.4 | A-C |
| Flagship conjunction | §1.2, §8.2 | A-C5.2 |

---

*End Doc 1. The companion `schema/schema.json` is the machine source of truth; this document is its authority and rationale. Next contracts: Doc 2 (Provenance, Identity & Partitioning) defines the semantics referenced throughout; Doc 3 (Environment & Infrastructure) provisions the databases, constraints, RBAC, and composite DB that enforce L5–L7 at the engine layer.*
