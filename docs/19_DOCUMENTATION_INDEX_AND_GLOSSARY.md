# Doc 19 — Documentation Index & Glossary

| Field | Value |
|---|---|
| **Document** | 19 — Documentation Index & Glossary |
| **Tier** | Navigation (built last) |
| **Status** | DRAFT FOR REVIEW |
| **Conforms upward to** | the whole set; `SENTRY_V2_DESIGN.md`, `SENTRY_V2_ARCHITECTURE.md` |
| **Companion file** | `docs_index.yaml` (machine manifest; gated by `test_docs_index_complete.py`) |
| **Verified** | index↔filesystem gate green (every doc exists; no orphan docs) this session |
| **Repo path** | `docs/19_DOCUMENTATION_INDEX_AND_GLOSSARY.md` |

> **How to use this document.** This is the front door. Read `SENTRY_V2_BUILD_STATE.md` first for cold-start context, then use the map (§2) and read order (§3) below. The glossary (§6) defines every locked term precisely — when a doc uses "the Wall," "provenance," "the bridge," or "both-polarity," this is the canonical definition.

---

## 1. What this set is

Twenty documents specifying the **data plane** of Sentry v2 (a production-grade static code security system) plus the build machinery that produces it. Three tiers of contract are frozen first; the stores, collectors, proving ground, execution loop, and orchestration build on them; and a thread of executable verification runs throughout. v3 (runtime) and v4 (active tracing) are built on top of this, on named seams (Doc 18).

## 2. The full map

| # | Title | Tier | Owns / specifies |
|---|---|---|---|
| 1 | Canonical Schema | 0 Contracts | The frozen vocabulary: 20 node labels, 12 edges, 9 invariants, the bridge, the flagship path. |
| 2 | Provenance, Identity & Partitioning | 0 Contracts | Four-value provenance (load-bearing), NODE-KEY/uid identity, scan/snapshot partitioning, reproducibility. |
| 3 | Environment & Infrastructure | 0 Contracts | Enterprise Neo4j, three DBs + composite, constraints, RBAC (the Wall at the privilege layer), init. |
| 4 | Live System Graph | 1 Stores | The per-scan working graph: write/read surface, the changing half of the join. |
| 5 | Reference Knowledge Graph | 1 Stores | The immutable canon: CVE/CWE/CPE/CVSS + NLP layer, snapshots, the gold seed. |
| 6 | Version Store | 1 Stores | Append-only scans/snapshots/deltas + the rejection→regression pipeline. |
| 7 | Collector Framework | 2 Collectors | The base class enforcing normalize-before-write, uid, provenance rules. |
| 8 | CPG Adapter Normalization | 2 Collectors | The big one: frontend→canonical code region; dispatch→provenance. |
| 9 | Dependency Collector & Bridge | 2 Collectors | SBOM→Dependency + the mandatory package↔module bridge. |
| 10 | Secret & Config Collectors | 2 Collectors | Breadth finding types; secret value never stored. |
| 11 | Fixtures & Tiered-Oracle Corpus | 3 Proving | The proving ground: both-polarity gold case, tiered oracle, the corpus. |
| 12 | Verification Harness & Gate Registry | 3 Proving | The gate the loop calls; structural + graph layers; the registry. |
| 13 | Loop Engineering | 4 Execution | The bounded build loop (L1/L2/L3 + L0/L4); the harness. |
| 14 | Reference Library (scout loop) | 4 Execution | Vetted prior art under mandatory license; the scout loop. |
| 15 | Skills Library | 4 Execution | Nine procedural SKILL.md how-tos, each gate-tied. |
| 16 | CLAUDE.md | 4 Execution | The operating contract the agent loads every invocation. |
| 17 | Master Build Plan | 5 Orchestration | The blocking phase sequence (P0–P6) wired to gate selectors. |
| 18 | Forward-Compat & v3–v4 Seams | 5 Orchestration | The six seams v2 keeps open; the Downstream/Forward footer. |
| 19 | Documentation Index & Glossary | Navigation | This document. |
| 20 | Build Sequence & Downstream Dependency Map | 5 Orchestration | What's built after the data plane; the downstream consumer map. |

Machine manifest with file paths: `docs_index.yaml`.

## 3. Read order (to understand) vs build order (to construct)

- **To understand the system, read in tier order:** `BUILD_STATE` → 16 (the contract) → 1→2→3 (frozen foundation) → 4→5→6 (stores) → 7→8→9→10 (collectors) → 11→12 (proving) → 13→14→15 (execution machinery) → 17→20→18 (orchestration) → 19 (this, as reference throughout).
- **To construct the system, follow the build order** (different on purpose — grader before workers): 16 → 13 → 11 → 12 → 17 → 20 → 18 → 4→5→6 → 7→8→9→10 → 14→15 → 19. The phase sequencing (P0–P6) is in Doc 17.

## 4. Tier structure

- **Tier 0 — Contracts (1–3, LOCKED):** the vocabulary, the rules, the engine. Frozen first because schema/semantics drift cascades everywhere.
- **Tier 1 — Stores (4–6):** the three graph stores against the contracts.
- **Tier 2 — Collectors (7–10):** the fact-writers, normalizing into the stores.
- **Tier 3 — Proving (11–12):** the fixtures and the gate — the grader.
- **Tier 4 — Execution (13–16):** the loop, the reuse libraries, the operating contract.
- **Tier 5 — Orchestration (17, 18, 20):** the build sequence, the forward seams, the downstream map.
- **Navigation (19):** this index.

## 5. Crosswalk to the authorities

Every numbered doc carries its own crosswalk table to the exact `SENTRY_V2_DESIGN.md` / `SENTRY_V2_ARCHITECTURE.md` sections it conforms to. The load-bearing anchors: the Wall (Design §3.x, Architecture A-A1), the flagship reachability conjunction (Design §1.2, §8.2; Architecture A-C5.2), provenance load-bearing (Design §5.7, §8.6), the dual-graph join (Design §7.3; Architecture A-C4), reproducibility (Design §1.4), and the build methodology (Design §12).

## 6. Glossary (the locked vocabulary)

**The Wall** — the central invariant: collectors write facts; deterministic Cypher reads the graph and produces the verdict; the LLM only selects the next collector when evidence is missing and narrates after the fact. The LLM never decides a verdict. Only a finished verdict (out) and a proposal (in, inert until a gate accepts) cross it.

**Three planes** — Data (stores/facts) → Control (the deterministic verdict engine) → Interaction (narrator/chat/human review).

**Collector** — a fact-writer that wraps a source (code frontend, SBOM, secret scanner) and normalizes its output to the canonical schema before write. Never writes a verdict.

**Verdict query** — version-controlled Cypher (control plane) that reads system + reference over the composite and writes a `Finding`. Deterministic; never an LLM.

**Narrator** — the LLM in the interaction plane; reads finished `Finding`s and writes summaries. Runs as `narrator_role` with zero write to any verdict store.

**Provenance** — how a fact was established: `proven` (deterministic), `declared` (authoritative artifact), `inferred` (heuristic), `human` (asserted/corrected by a person). On every node AND edge; load-bearing in the verdict.

**Weakest-edge confidence cap** — a finding's confidence is bounded by the weakest provenance on its evidence path. All-proven → strict; any inferred edge → provisional.

**Strict vs provisional** — the two verdict-query forms over the same shapes: strict admits only proven/declared edges; provisional admits inferred and stamps `Finding.confidence = provisional`.

**Reachability (the flagship conjunction)** — a finding fires only when a dependency is vulnerable AND its vulnerable function is reachable from an entry point AND the entry point is exposed. Removes 60–95% of present-but-unreached SCA false positives.

**The bridge** — `(:Dependency {purl})-[:EXPORTS_MODULE]->(:CpgModule {import_name})`. Mandatory; built before the flagship join, or the join returns zero rows because `purl ≠ import_name`.

**CPG / canonical schema / normalize-before-write** — the Code Property Graph standard, normalized to one canonical Sentry schema (preserving `cpg_type`) before any fact reaches the store. One schema, many frontends.

**NODE KEY / uid** — identity enforced at the database (Enterprise): composite uniqueness + key-presence in one constraint. Structural nodes use a deterministic `uid = sha1(scan_id|cpg_type|file|line|column|code)` — never random.

**Partition** — `scan_id`(+`commit_sha`) on system elements, `snapshot_id` on reference elements. A scan reads/writes only its partition (per-property, not a DB per scan).

**Snapshot pinning / reproducibility** — the reference graph is versioned as immutable snapshots; every `Finding` pins to a `snapshot_id`; a verdict is reproducible given the system partition + the pinned snapshot.

**Dual-graph / composite database** — the per-scan system graph joined to the immutable reference graph; the join runs as one Cypher query over a Neo4j composite database (5.x Fabric successor), which reads many constituents and writes one.

**Both-polarity** — a capability is proven only with a known-bad fixture that must FIRE (true positive) AND a known-safe fixture that must stay SILENT (true negative). A positive-only test proves nothing.

**The gate / gate registry** — the deterministic `pytest` verification (Doc 12) the loop runs; `gate_registry.yaml` ties each gate to the invariants it covers. A green gate counts only because it can go red (the gate is falsifiable).

**Loop levels** — L1 generate (one unit), L2 verify (the fixed gate), L3 compact (externalize objective state to PROGRESS/FAILURES), L0 human-gated phase boundary, L4 scout (reuse vetted prior art). Fresh sessions each iteration; never `--bare`.

**Reference library / scout loop** — vetted prior art (R-citations + licensed OSS) mapped to tasks; adapt to canonical, pass the SAME gate. License is mandatory.

**Skills library** — nine procedural `SKILL.md` how-tos, each tied to a gate.

**Tiered oracle** — Tier 1 gold (public CVE + patch boundary), Tier 2 executable (PoC reaches sink at runtime), Tier 3 fenced corpus-agent (separate generator/verifier + objective anchor + consensus).

**RejectedCandidate / regression corpus** — an objective record of a gate failure (no narrative) that becomes a permanent regression fixture. The corpus grows monotonically.

**Human disposes / carry-forward migration** — nothing is auto-remediated; a human dispositions findings (writing `provenance: human` to the scan partition), and human facts carry forward by explicit migration.

**v3 / v4 / seams** — v3 (runtime/live events) and v4 (active intrusion tracing) build on v2 via six named seams (Doc 18): edge traversal-conditions, partition-by-event, runtime provenance, faster snapshots, incremental update, and the Wall across planes.

**Phase / flagship milestone** — the build runs in blocking phases P0–P6 (Doc 17). P5 is the flagship milestone: the reachable-vulnerable-dependency verdict, both polarities, on a real graph — the data-plane success criterion.

## 7. Verification posture

A thread of executable verification runs through the build: the schema validates; the reachability oracle and the CPG adapter reproduce both polarities; the gate runs (currently green, with graph gates skipping cleanly without `infra/`); the reference-card and skills-library gates hold; and gates were falsified to confirm they can go red. The full graph gates run once the `infra/` stack is up (Phase P0).

## 8. This index is gated

`docs_index.yaml` is the machine manifest; `test_docs_index_complete.py` asserts every doc it lists exists on disk, that there are no orphan numbered docs (a doc file not in the index), and that all 20 are present. **Verified this session.** The last artifact of the set is a check that the whole set is accounted for.

---

*End Doc 19 — and the 20-document set. The data plane is fully specified against locked contracts, with executable verification throughout and the forward seams to v3/v4 kept open. The build proceeds by Doc 17's phases, starting at P0 (environment) and reaching the flagship proof at P5.*
