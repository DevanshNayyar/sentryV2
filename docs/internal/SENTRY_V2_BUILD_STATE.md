> **START HERE** (human mirror of `build_plan.yaml` `current_phase` — keep in sync):
> - **P6 APPROVED — data plane + build machinery COMPLETE (P0–P6).** `build_plan.yaml` carries `plan_complete: true`; `current_phase` stays at the now-approved terminal phase P6. There is no P7 — the next horizon is the **control plane (Doc 20)**, sequenced separately.
> - **P6 (Breadth) delivered:** the skills library (Doc 15); the secret collector (AWS access-key id + GitHub PAT — both polarities, raw value **never stored**) and the config collector (`ConfigItem` — both polarities, exact-key) with in-graph round-trips as `collector_role`; and a Tier 3 fenced corpus. Every capability both-polarity (FIRE + SILENT) and falsified RED→GREEN. Last P6 commit `863d58e`.
> - **Last milestone: P5** (FLAGSHIP: reachable-vulnerable-dependency verdict — FIRE on `cpg-vuln`, SILENT on `cpg-patched`; one `Finding` written as `verdict_role`, pinned to the gold snapshot) — commit `c689a7d`.
> - **Bring up infra + populate the gold graph:** the stack is `restart: "no"` (parked) — `docker compose -f infra/docker-compose.yml up -d` before any graph gate, `stop` when done. Populate in order: P1 `load_reference_snapshot.sh` + `load_osv_snapshot.sh`, version `populate_version_snapshot.sh`, S2 `seed_s2_throwaway_deps.sh`, P2 `populate_system_roundtrip.sh`, P3 `populate_cpg_partitions.sh`, P4 `populate_dependency_bridge.sh`, P5 `populate_verdict.sh`. Then `pytest tests/ -m "not neo4j" -q` and (infra up) `pytest tests/ -m neo4j -q` → 67/67 green.

# SENTRY v2 — BUILD STATE (cold-start context)

> **Purpose.** This is the single document a fresh session (human or LLM) reads to continue the Sentry v2 build with zero prior chat history and lose nothing. It is the compaction of the design + build decisions to date. It is authoritative for *state and decisions*; the numbered docs are authoritative for *detail*. Read this, then the relevant numbered doc.

---

## 1. What this is, and the goal

**Sentry v2** is a production-grade, end-to-end **static code security** system. It is **not** a POC (the POC is v1, separate, cloud/S3, already done). v3 (runtime / live events) and v4 (active intrusion tracing, real-time lateral movement) are built **on top of** v2. The build is the vehicle for landing a **cybersecurity internship/job** — every step should also teach and build credibility. Resources/tokens are treated as unlimited; do not think small, but **prove narrow first**.

The author (Krish) self-directs architecture; Claude Code does implementation. The author handles build orchestration.

## 2. The locked architecture (do not relitigate)

- **The Wall (central invariant).** Collectors WRITE facts → deterministic Cypher READS the graph and PRODUCES the verdict → the LLM only (a) chooses which collector to run next when evidence is missing and (b) narrates a verdict *after* the query concluded. **The LLM never decides verdicts.** Only two artifacts cross the Wall: a finished verdict out (immutable data, one direction) and a proposal in (inert until a deterministic gate accepts). Anything else crossing = defect.
- **Three planes.** Data (stores/facts) → Control (deterministic verdict engine) → Interaction (narrator/chat/human review).
- **Flagship feature = reachability.** A finding fires only when a vulnerable dependency exists AND its vulnerable function is reachable from an entry point AND the entry point is exposed. Removes 60–95% of false-positive SCA alerts. **Gold proving case = Python + PyYAML reachability** (`yaml.load` vs `yaml.safe_load`).
- **Dual-graph.** Per-scan system graph joined to an immutable, snapshot-pinned reference knowledge graph (CVE/CWE/CPE/CVSS). Every scan partitioned by `scan_id`/`commit_sha`. Reference graph immutable; every verdict pinned to a `snapshot_id` (= the definition of reproducibility).
- **Code side = CPG standard**, normalized to ONE canonical Sentry schema *before write*. Adapters wrap Joern/Fraunhofer/tree-sitter/CodeQL/Semgrep; writing raw vendor constructs = defect.
- **Provenance (proven/declared/inferred/human)** is first-class on every node AND edge, and **load-bearing** in the verdict (confidence capped by the weakest-provenance edge on the path; strict vs provisional query forms).
- **Package↔module bridge** `(:Dependency {purl})-[:EXPORTS_MODULE]->(:CpgModule {import_name})` is MANDATORY and built before the flagship join is proven, or the join returns zero rows on the gold case itself.
- **Human disposes.** Nothing is auto-remediated. Human triage writes to the scan partition; human facts carry forward by explicit migration.
- **Build broad, prove narrow first.** One language, one CVE, gold tier, both polarities, before breadth.

## 3. Document status (20 total)

| # | Title | Tier | Status |
|---|---|---|---|
| 1 | Canonical Schema | 0 Contracts | **BUILT + LOCKED** |
| 2 | Provenance, Identity & Partitioning | 0 Contracts | **BUILT + LOCKED** |
| 3 | Environment & Infrastructure | 0 Contracts | **BUILT + LOCKED** |
| 4 | Live System Graph | 1 Stores | pending |
| 5 | Reference Knowledge Graph | 1 Stores | pending |
| 6 | Version Store | 1 Stores | pending |
| 7 | Collector Framework | 2 Collectors | pending |
| 8 | CPG Adapter Normalization (the big one) | 2 Collectors | pending |
| 9 | Dependency Collector + Bridge | 2 Collectors | pending |
| 10 | Secret + Config Collectors | 2 Collectors | pending |
| 11 | Fixtures & Tiered-Oracle Corpus | 3 Proving | **BUILT + executed (both polarities green)** |
| 12 | Verification Harness & Gate Registry | 3 Proving | **BUILT + executed (17 passed / 8 skipped; falsified)** |
| 13 | Loop Engineering | 4 Execution | **BUILT (harness syntax-checked)** |
| 14 | Reference Library (scout loop) | 4 Execution | pending |
| 15 | Skills Library | 4 Execution | pending (spawns ~9 SKILL.md) |
| 16 | CLAUDE.md | 4 Execution | **BUILT** |
| 17 | Master Build Plan | 5 Orchestration | **BUILT + verified (consistency gate green)** |
| 18 | Forward-Compat / v3–v4 Seams | 5 Orchestration | **building next** |
| 19 | Documentation Index & Glossary | Navigation | pending (built last) |
| 20 | Build Sequence & Downstream Dependency Map | 5 Orchestration | **building next** |

**Remaining build order:** `20 → 18` (now) → stores `4 → 5 → 6` → collectors `7 → 8 → 9 → 10` → support `14 → 15` → index `19` last. Docs 4–10 each carry a mandatory "Downstream/Forward" footer (content defined by Doc 18).

## 4. Locked decisions registry (the core — keep all of this)

### 4.1 Schema (Doc 1 / `schema/schema.json`)
- 20 node labels, 12 relationship types, 9 machine-checkable validation invariants.
- Code region = a **bounded 7-label subset** of CPG: `CpgMethod, CpgCall, CpgModule, CpgFile, CpgParameter, CpgReturn, EntryPoint`. Not all ~30 CPG node types. `CpgBlock/ControlStructure/Identifier/Literal` deferred to the §9 extension when dataflow lands. Each canonical code node carries `cpg_type` (original CPG type) for traceability.
- Dependency/secret/config layers: `Dependency` (purl), `Secret` (fingerprint+location), `ConfigItem` (resource_path).
- Finding layer: `Finding` — written by the verdict query (control plane), the ONE write a composite verdict transaction performs into `system`. Display-only until a human disposes.
- Reference graph (separate DB): `Cve, Cwe, Cpe, Cvss` (structured_spine, provenance=declared) + `ExtractedEntity` (nlp_enrichment, **distinct label + layer**, always provenance=inferred). `Cvss` is a separate node (one CVE has many CVSS versions). The structured-spine vs nlp-enrichment split is mandatory.
- Version store (separate DB): `Scan, Snapshot, Delta, RejectedCandidate`.
- The flagship `zero_rows_without` edges: `EXPORTS_MODULE, RESOLVES_TO, ENTERS_AT, MATCHES_CPE`.
- **`CpgMethod` identity = `(scan_id, full_name)`** — approved as-is. Correct for Python (gold case). Overload-bearing languages (Java/C++) collide on `full_name`; signature added via §9 when a JVM frontend is introduced. **This was the one open Doc-1 item and it is resolved: full_name key now, signature deferred.**
- Schema is **closed but extensible** via the Doc 1 §9 extension procedure (add to schema.json with identity+provenance+flagship flag, cite authorizing section, add the matching invariant, bump `schema_version`). Emitting anything not in schema.json = defect.

### 4.2 Provenance / identity / partitioning (Doc 2)
- Four values, strength order proven > declared > inferred; human is an asserted fact (actor/time/reason), migrated forward.
- **Provenance on edges too** (the reachability path is edges). Fixed derivation rules (never a model judgement): `RESOLVES_TO` = proven if STATIC_DISPATCH else inferred; `EXPORTS_MODULE` = declared if package metadata states the module else inferred; `MATCHES_CPE` = proven (exact identifier match); reference spine = declared, NLP = inferred.
- **Confidence = weakest provenance on the evidence path.** All-proven path ⇒ `strict` finding; any inferred edge ⇒ `provisional`. Confidence is a deterministic function of edge provenance, never a number the model picks. Severity comes from reference CVSS, also deterministic.
- **Strict vs provisional query forms** over the same shapes (strict admits only proven/declared; provisional admits inferred and stamps `confidence=provisional`).
- Identity = NODE KEY (Enterprise). Natural-identity nodes use real key + partition key; structural nodes use a deterministic **`uid = sha1(scan_id|cpg_type|file|line|column|code)`** (never random, or re-scans duplicate).
- Partition: system by `scan_id`(+`commit_sha`); reference by `snapshot_id`. A scan reads/writes only its `scan_id`. **Per-scan partitioning is by property within one `system` DB, not a DB per scan.**
- Reproducibility = deterministic given the system partition + the pinned reference snapshot. Upgrading the NLP extraction model = a NEW snapshot boundary, never a silent rewrite.
- **Human carry-forward** = the one sanctioned cross-partition write: triage writes to the scan-under-review's partition; human facts re-attach to the new scan if the underlying node is unchanged, else flagged stale for re-confirmation.

### 4.3 Infrastructure (Doc 3 / `infra/`)
- **Neo4j Enterprise** (required for NODE KEY + property-existence constraints + multi-DB isolation + composite DB + RBAC). Image pinned to `neo4j:5.26-enterprise` (LTS line; pin the patch in prod).
- **`system` is a reserved Neo4j name** → physical DBs are **`sentry-system`, `sentry-reference`, `sentry-version`** + composite **`sentry-fabric`**. (Logical names system/reference/version in Docs 1–2 map to these.)
- **Composite database (5.x successor to Fabric)** runs the dual-graph join: `CREATE COMPOSITE DATABASE sentry-fabric` + aliases `sentry-fabric.live`/`sentry-fabric.canon` (`system` is a reserved alias prefix); queried via `USE` / `CALL { USE … }`. **A composite transaction reads many constituents, writes ≤ one** — exactly the verdict pattern (read system+reference, write Finding into system). Constraints/indexes/RBAC live on the constituents, **never** on the composite.
- Constraints: NODE KEY per label (matches schema.json `node_key`) + property-existence making `provenance` mandatory on nodes and on flagship edges + reference_layer presence.
- **RBAC = the Wall at the privilege layer (showpiece).** 7 roles. `narrator_role` (the LLM) has **zero write** anywhere — can only read `Finding`. `verdict_role` writes ONLY `Finding` + the two join edges (`IS_INSTANCE_OF`, `MATCHES_CPE`), never arbitrary facts. `reference_refresh_role` = the only writer of canon. No LLM-operated role can write a verdict store.
- Init = healthcheck-gated `sentry-init` container running ordered Cypher (`init.sh`): create DBs → constraints → composite → roles. Neo4j does NOT auto-run mounted Cypher; this container is the mechanism.
- Transaction timeout: global unbounded (bulk MERGE ingestion runs long); the fail-fast timeout is **per-transaction in the verdict executor**, scoped to verdict/reachability queries.
- Backup: Enterprise online backup for the immutable canon; system DB rebuilt per scan.
- Phase-0 smoke = Doc 3 §10 (four DBs online, constraints + 7 roles present, narrator write rejected, NODE KEY idempotency, composite query runs).

### 4.4 Build machinery (Docs 16, 13, 11, 12, 17)
- **CLAUDE.md (16)** = the operating contract Claude Code loads every invocation. Priority: Wall > build-loop discipline > schema conformance > rest. No phase done until its gate runs green + human approves; phases fully blocking; never weaken a fixture/gate/invariant to advance; paste real output; never claim a pass not observed.
- **Loop Engineering (13)** = L1 generate / L2 verify (fixed gate) / L3 compact (externalize objective-only state to `PROGRESS.md`/`FAILURES.md`, NOT a context wipe) + L0 human-gated phase boundaries. **Fresh headless sessions each iteration** (NOT `--resume` — avoids context bloat, the point of L3). **Never `--bare`** (it strips CLAUDE.md + skills). Dual-exit: green (stop, await human) or budget guard (`--max-turns`/`--max-budget-usd` non-zero → stop, write FAILURES.md). On failure: reiterate against the SAME gate, change code not the gate. Verified Claude Code flags (June 2026): `-p/--print`, `--output-format json` (returns session_id/num_turns/total_cost_usd), `--max-turns`, `--max-budget-usd`, `--allowedTools`, `--permission-mode`, `--resume`.
- **Fixtures & Tiered-Oracle Corpus (11)** = the proving ground. Both-polarity mandatory (known-bad must FIRE, known-safe must stay SILENT — a positive-only pass proves nothing). Gold case fixtures + CycloneDX SBOM with **NO CVE baked in** (the verdict is earned via the reference join, not read off the input = don't grade your own homework). Tiered oracle: Tier 1 gold (public CVE + patch boundary) / Tier 2 executable (PoC reaches sink at runtime) / Tier 3 fenced corpus-agent (separate generator/verifier + objective anchor + consensus-as-confidence). `RejectedCandidate`s → regression fixtures (objective-only); the corpus grows monotonically.
- **Verification Harness & Gate Registry (12)** = the `pytest` gate the loop calls. Two layers: structural/schema (runs with no DB) + graph/fact (needs infra, skips cleanly without bolt). Structural pass ≠ fact true; both layers required. DB constraints = first line, gate = second line (catches enum drift + valid-but-false facts). `gate_registry.yaml` ties each gate to the invariants it covers; `test_registry_coverage` asserts every schema invariant has a gate. **A green gate counts only because it can go red — falsified this session** (sabotaged safe fixture → polarity gate flips to FAIL, restored → green).
- **Master Build Plan (17)** = the blocking phase sequence wiring `loop.sh` to per-phase gate selectors. `build_plan.yaml` is the machine companion. Phases P0–P6 (see §6). `test_build_plan_consistency` asserts every phase gate exists in the registry, the phase DAG is acyclic with deps preceding, exactly one flagship milestone (P5).

### 4.5 The gold case (corrected, coherent)
- Dependency `pkg:pypi/pyyaml@5.3.1`. **CVE = `CVE-2020-14343`** (CWE-502 / CWE-20), NOT CVE-2020-1747. Reason: CVE-2020-1747 was **fixed in 5.3.1**, so pinning 5.3.1 against it is incoherent. CVE-2020-14343 is the follow-up incomplete-fix issue affecting `< 5.4`, so 5.3.1 genuinely is vulnerable. **Fixture coherence (the version must actually be vulnerable to its paired CVE) is itself checked.**
- Vulnerable sink `yaml.load`; safe alternative `yaml.safe_load`. Both fixtures share an identical call chain (`handle_request` exposed → `load_settings` → `parse_config` → sink) so the only variable is the sink.

## 5. Repo structure (what each file is)

```
sentry-v2-contracts/
├── CLAUDE.md                                  # Doc 16 — operating contract (auto-loaded)
├── SENTRY_V2_BUILD_STATE.md                   # THIS FILE — cold-start context
├── README.md                                  # repo orientation
├── schema/schema.json                         # Doc 1 machine source of truth (20 nodes,12 edges,9 invariants)
├── docs/contracts/
│   ├── 01_CANONICAL_SCHEMA.md                 # LOCKED
│   ├── 02_PROVENANCE_IDENTITY_PARTITIONING.md # LOCKED
│   └── 03_ENVIRONMENT_INFRASTRUCTURE.md       # LOCKED
├── docs/process/
│   ├── 11_FIXTURES_AND_ORACLE.md
│   ├── 12_VERIFICATION_HARNESS.md
│   ├── 13_LOOP_ENGINEERING.md
│   └── 17_MASTER_BUILD_PLAN.md
├── infra/
│   ├── docker-compose.yml                     # Neo4j Enterprise, 3 DBs, healthcheck-gated init
│   └── init/ (01 create dbs, 02-04 constraints, 05 composite, 06 rbac, init.sh)
├── fixtures/pyyaml_gold/                       # vulnerable_target.py, patched_target.py, sbom.json (no CVE), expected.json
├── oracle/reachability_oracle.py              # pure-Python AST reachability (both-polarity proof, no DB)
├── tests/                                      # the gate: schema conformance, fixture polarity, registry coverage,
│   │                                           #   build-plan consistency (all no-DB), graph invariants (neo4j-marked)
│   ├── conftest.py (neo4j-skip gating), pytest.ini
├── gate_registry.yaml                         # Doc 12 — 9 gates → invariants → markers
├── build_plan.yaml                            # Doc 17 — phases P0-P6 → gate selectors
└── loop/ (loop.sh, PROGRESS.template.md, FAILURES.template.md)   # Doc 13 harness
```

## 6. The build phases (Doc 17 / `build_plan.yaml`)

`P0` Environment + contracts well-formed → `P1` Reference gold snapshot (dep P0) · `P2` System store + collector framework (dep P0) → `P3` CPG adapter (dep P2) · `P4` Dependency collector + bridge (dep P2) → **`P5` FLAGSHIP [milestone]** (dep P1,P3,P4) → `P6` Breadth (dep P5). **P5 = the data-plane success criterion:** on a real graph the vulnerable fixture FIRES (Finding written by `verdict_role`, pinned to snapshot), the patched fixture stays SILENT, narrator write still rejected. No breadth before P5 is green. Run a phase via `./loop/loop.sh "<name>" "<gate selector>" 25 5.00`.

## 7. Verification state (executed, not asserted)

- Oracle: `vulnerable=FIRE` (path `handle_request → load_settings → parse_config → yaml.load`), `patched=SILENT`. Both correct.
- Gate: **17 passed, 8 skipped** (8 graph gates skip cleanly with no bolt). Falsification confirmed the gate goes red on a sabotaged fixture and green when restored.
- Build-plan consistency gate: green (gate ids exist, DAG acyclic, one milestone).
- `loop.sh`: bash syntax OK.

## 8. Web-verified technical facts (with corrections)

- **Neo4j:** `system` reserved → `sentry-*` names (dashes — underscores are illegal in Neo4j DB names even backtick-quoted; `system` is also a reserved composite-alias prefix, so constituents are `.live`/`.canon`). Composite DB (5.x) = Fabric successor; reads-many/writes-one; constraints/RBAC on constituents not composite. Current: 5.26 LTS / 2026.x calendar. Community can't isolate canon or do cross-DB join or property-existence constraints → Enterprise required. Env-var config form: `NEO4J_` prefix, dots→`_`, literal `_`→`__`; 5.x renamed `dbms.memory.*`→`server.memory.*`.
- **CycloneDX:** spec 1.6/1.7. `components[]` for inventory, `vulnerabilities[]` separate (do NOT bake CVE into the fixture SBOM). `evidence.identity.confidence`/`methods[].technique` → provenance (manifest-analysis→declared, heuristic→inferred). `scope: required/optional/excluded` → dev-only deps must not raise prod findings.
- **Reference sources:** NVD API 2.0 (not legacy v1.0 feeds), CWE, CPE, CVSS (v2/3.0/3.1/4.0), CISA KEV, EPSS.
- **CPG/Joern:** native store OverflowDB; exports `--format neo4jcsv`. Canonical vocab METHOD/CALL/IDENTIFIER/LITERAL/CONTROL_STRUCTURE etc. `CALL.dispatchType` STATIC/DYNAMIC → provenance.
- **Claude Code (June 2026):** flags in §4.4. `--bare` skips CLAUDE.md + skills (so don't use it in the loop). No published global exit-code table → treat non-zero = fail.
- **PyYAML gold:** CVE-2020-14343 (not -1747); 5.3.1 + `yaml.load`.

## 9. Communication preferences (the author)

Direct, terse, depth-first, technically precise. Wants pushback + clarifying questions **before** execution. **No emojis.** Diagrams/structure/tables over walls of prose. Reasoning alongside rules. Honest framing over overclaiming. Short and sharp. Goal context: cybersecurity internship/job; learn and grow throughout.

## 10. What Docs 20 and 18 must establish (anchors the rest)

- **Doc 20 (Build Sequence & Downstream Dependency Map):** what to build AFTER the data plane is proven — control plane (full verdict-query library + collector-selection policy where the LLM picks the next collector but never decides verdicts) → interaction plane (narrator + chat + human triage) → v3 (runtime) → v4 (active tracing). Maps downstream consumers of the data plane's read shapes, names which data-plane decisions are load-bearing-for-downstream and must be right now, and states non-goals (no auto-remediation, no runtime instrumentation in v2, no active response, no breadth-before-narrow).
- **Doc 18 (Forward-Compat / v3–v4 Seams):** the concrete extension points v2 builds in now so v3/v4 are additive, not a rewrite — edges carry traversal-condition properties (the v4 seam), partition-by-scan generalizes to partition-by-event, provenance admits a runtime value via §9, snapshots support faster live feeds, the system store's MERGE-by-key generalizes to incremental update, and the Wall + RBAC extend to runtime collectors without changing the principle. Defines the standing "Downstream/Forward" footer that Docs 4–10 must carry.

---

*End build-state. This file is updated as docs are locked. Authoritative for state and decisions; numbered docs hold the detail.*

## CI / merge flow

1. Open a PR to `main` (work happens on a branch; `main` is protected).
2. `.github/workflows/gates.yml` runs `nodb-gate` (always-on, no services) and `graph-gate` (brings `infra/` up the project's own way, runs the loaders, then `pytest -m neo4j`).
3. Branch protection requires BOTH checks green + branch up to date before merge is allowed.
4. I review the pasted RED→GREEN gate output against the PR checklist.
5. I merge — or `gh pr merge --auto --squash` to auto-merge once checks pass. CI never self-merges; the merge click is the human approval CLAUDE.md §1 requires.
6. On approval, advance `build_plan.yaml` `current_phase` and re-sync the START HERE block (the gate-closing ritual).
