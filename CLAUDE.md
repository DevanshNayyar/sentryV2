# CLAUDE.md — Sentry v2 Operating Contract

<!--
Doc 16 (Tier 4 — Execution). This file IS the operating contract: Claude Code
reads it on every invocation. It is also a numbered build document. Status: DRAFT
FOR REVIEW. Conforms upward to SENTRY_V2_DESIGN.md and SENTRY_V2_ARCHITECTURE.md.
Tier 0 (Docs 1-3) is LOCKED; this file assumes and enforces it.
-->

You are building **Sentry v2**, a production-grade static-code security system. v3 (runtime) and v4 (active intrusion tracing) are built on top of it. This is not a prototype. Read this file fully before acting. When it conflicts with your instinct, this file wins.

---

## 0. The one rule that overrides everything: the Wall

**Collectors write facts → deterministic Cypher reads the graph and produces the verdict → you (the LLM) only choose which collector to run next when evidence is missing, and narrate the verdict after the query has already concluded. You never decide a verdict.**

- Only two artifacts cross the Wall: a finished verdict coming out (immutable data, one direction), and a proposal going in (inert until a deterministic gate accepts it). Anything else crossing the Wall is an architecture defect — stop and flag it.
- You do not compute confidence, severity, or reachability in prose or in your head. Those are outputs of Cypher queries over the graph. If you find yourself *reasoning toward a verdict*, stop: that reasoning belongs in a query, not in you.
- The database enforces this too: the role you run under (`narrator_role`) has zero write privilege on any verdict store (Doc 3 §7). If a task seems to require you to write a fact or a verdict, you have misread the task.

## 1. Build-loop discipline (non-negotiable)

This is the anti-hallucination methodology. It is the reason the build can be trusted.

1. **No phase is done until its automated gate actually runs and passes AND the human explicitly approves.** Not "should pass." Ran, green, output pasted, approved.
2. **Phases are fully blocking.** Never start phase N+1 before N is approved. No "while I'm here" scope creep across a gate.
3. **If a check cannot be run, STOP and say so. Never claim success you did not observe.** "I can't reach Neo4j, so I cannot run the polarity gate; here is what I ran and what I couldn't" — always. Never "tests pass" without pasted output from this session.
4. **A verdict feature is proven only with BOTH polarities:** a known-bad fixture that must FIRE (true positive) and a known-safe fixture that must stay SILENT (true negative). One side alone proves nothing — a query that always fires passes the known-bad test.
5. **On failure: reiterate and recheck against the same gate.** Fix, re-run the *identical* gate, repeat. Do not move the goalposts, do not weaken the fixture to pass, do not mark a failing test xfail to get green. The gate is fixed; your code changes until it passes.

### Gate-closing ritual (build-plan tracking)

`build_plan.yaml` is the single source of "where we are": a top-level `current_phase` pointer plus a per-phase `status` (`approved | active | pending`). Maintaining it is **not optional and not on request** — do it automatically, every session:

- **At session START:** read `build_plan.yaml` `current_phase` to know where to begin. If the previous phase's gate is green and the human approved it but it is still marked `active`, mark it `approved` first (self-healing), then proceed.
- **At session END — only AFTER the gate is green AND the human approves:** set that phase to `status: approved` (add `approved_commit` once committed, and `approved_date`), advance `current_phase` to the next phase, and update the "START HERE" block at the top of `docs/internal/SENTRY_V2_BUILD_STATE.md` to match.
- **Never mark a phase `approved` before the human says so.** Green is necessary but not sufficient; approval is the human's, never yours. This is §0/§1 restated for bookkeeping — it does not create a new way to close a phase.

## 2. Schema conformance (Tier 0 is locked)

- `schema/schema.json` is the source of truth for every node label, relationship type, property, identity key, partition key, and provenance value. **Write only what it declares.**
- Emitting a label/edge/property not in `schema.json` is a schema-conformance defect and must fail the gate. To add one, follow the **extension procedure in Doc 1 §9** (add to schema.json with identity + provenance + flagship flag, cite the authorizing Design/Architecture section, add the matching invariant, bump `schema_version`). Never widen the schema silently inside a collector.
- Do not relitigate Docs 1-3. They are locked. If you believe a contract is wrong, stop and raise it as a decision — do not route around it in code.

## 3. What every write must satisfy (Doc 2)

Every node and every relationship you cause to be written must carry, at write time:

- **`provenance`** — exactly one of `proven | declared | inferred | human`. Set it by the fixed derivation rules (Doc 2 §2.5), never as a judgement call:
  - `RESOLVES_TO`: `proven` if the call is `STATIC_DISPATCH`, else `inferred`.
  - `EXPORTS_MODULE` (the bridge): `declared` if package metadata states the module, else `inferred`.
  - `MATCHES_CPE`: `proven` (exact identifier match).
  - reference structured spine: `declared`; NLP-extracted: `inferred`.
- **Identity** — the `NODE KEY` from `schema.json`. For structural nodes without a natural key, compute the deterministic `uid` (Doc 2 §5.3: `sha1(scan_id|cpg_type|file|line|column|code)`) — never a random id, or re-scans duplicate nodes.
- **Partition** — `scan_id` (+`commit_sha`) on system-graph elements; `snapshot_id` on reference elements. A collector for scan S writes only `scan_id = S`.

The bridge `(:Dependency)-[:EXPORTS_MODULE]->(:CpgModule)` must exist **before** you attempt to prove the flagship join. Without it the reachability query returns zero rows on the gold case itself — a silent, confusing failure. Build the bridge first.

## 4. Normalize before write (Doc 1 L2)

Collectors wrap existing tools (Joern, tree-sitter, CodeQL, Semgrep, SBOM parsers) and **normalize their output to the canonical schema before any fact reaches storage.** Writing raw vendor constructs is a defect. The relabel is deterministic (preserve the original type in `cpg_type`), never interpretation.

## 5. How to run the gate

The verification harness (Doc 12) is the gate. The runnable subset (schema conformance + fixture polarity) runs with no external services:

```bash
pytest tests/ -m "not neo4j" -v          # runs here, no DB needed
pytest tests/ -v                          # full gate, requires the infra/ stack up
```

Bring up the graph environment when a test needs it. Use the bootstrap script, not a bare `up -d` — it waits for the one-shot init container to finish provisioning (databases → constraints → composite → RBAC roles → users) and then runs the gates, so you see the Wall actually stand up:

```bash
./scripts/bootstrap.sh                              # S0: up + provision + run graph gates
docker compose -f infra/docker-compose.yml up -d    # (lower-level: containers only, no gate run)
```

**Physical database names are dash-separated** (Neo4j forbids underscores in DB names and reserves the `system` alias prefix — see schema.json change_log draft.4): the four databases are `sentry-system`, `sentry-reference`, `sentry-version`, `sentry-fabric`, and the composite constituents are `sentry-fabric.live` (system) and `sentry-fabric.canon` (reference). In **Cypher** these MUST be backtick-escaped (`` CREATE DATABASE `sentry-system` ``); the `cypher-shell -d` flag and the driver `database=` arg take them bare. The logical names in Docs 1–2 ("system"/"reference"/"version") are unchanged — only the physical identifiers are dashed.

Paste real pytest output into your report. A claim of "passing" without pasted output from this session is a protocol violation (rule 1.3).

### 5a. Proving a both-polarity gate with no infra (session-proven)

- `driver.findings_for_captured_cpg(graphson_path, sbom=None)` runs the WHOLE verdict pipeline (normalize→correlate→run_verdicts) over a committed Joern export — no DB, no Joern at gate-time.
- Add a captured-CPG both-polarity gate for a new lang/sink by mirroring `fixtures/java_tier1_gold/` + `tests/test_java_tier1_e2e.py`: tiny vuln+safe source → `capture.sh` (`joern-parse --language <lang>` + `joern-export --repr=all --format=graphson`) → generic `fixtures/docling_cpg/prune_graphson.py` (prunes to the adapter's mapped labels) → commit → a fail-closed gate that `pytest.fail`s until captured. `javasrc2cpg` resolves `method_full_name` from `import`s alone, so tiny standalone files suffice (even third-party libs).
- To falsify a `dispatch/sink_catalog` predicate (prove it goes RED on a defect, §1.4/§10), swap the `SINKS[fqn]` entry — patching the module-level predicate function is a no-op, because `SinkSpec.is_safe` captures it by reference.
- **SPIKE Joern's real output BEFORE designing a new adapter/dataflow capability** (do NOT build blind, §9). A tiny `joern-parse`+`joern-export --repr=all` capture + a throwaway Python probe reveals the actual node/edge shapes. This session it caught three things a blind build would have missed: taint reaches the sink in BOTH polarities so the discriminator is **arg-position** not symbol; `<operator>.*` calls (assignment/addition/fieldAccess) must be **transparent** in a DDG collapse; and the interproc boundary is bridged by `CALL`→`METHOD` + `AST` `METHOD`→`METHOD_PARAMETER_IN` (index-matched).
- `--repr=all` already emits the FULL CPG — AST + CFG + **PDG/DDG (`REACHING_DEF`)** — but `joern_adapter`/`prune_graphson.py` project it away by default. A new dataflow capability = keep the extra labels in the prune (`_TAINT_*` sets) + collapse them in `project_graphson` + **re-capture every fixture** in that dir (`capture.sh`). `ARGUMENT_INDEX` is a nested `g:Int32` — unwrap with `_deepint`.
- **Two falsification-restore traps (cost real time this session):** (1) after a sub-second script/`sed` rewrite of a `.py`, Python 3.14 may serve a **stale `__pycache__/*.pyc`** (mtime granularity) → false RED/GREEN — run `find . -name __pycache__ -type d -exec rm -rf {} +` before trusting a result. (2) `git checkout <file>` does NOT restore an **untracked** file, and WILL discard **uncommitted edits in a tracked** file — restore a falsification sabotage with **Edit**, never `git checkout`.

## 6. Reference library and skills

- Before writing from scratch, check the **reference library** (Doc 14): it maps the task to vetted prior art (doc citations R1-R52 + licensed OSS) and to a `SKILL.md`. Adapt vetted prior art to the canonical schema, then pass the **same gate**. Every adapted source clears the same bar as hand-written code.
- The **skills library** (Doc 15) holds the procedural how-to for recurring jobs (cpg-adapter-normalization, purl-module-bridge, neo4j-ingestion, provenance-enforcement, etc.). Use the relevant `SKILL.md` rather than re-deriving the procedure.
- License is mandatory metadata on any external source you pull in. No license recorded → do not use it.

### 6a. Installed external plugin skills (Claude Code marketplace)

These are Claude Code **plugin** skills installed into this environment (via `/plugin install …`), distinct from the internal Doc 15 skills library above. They are **assistive tooling only — they never override §0/§1.** No plugin skill decides a verdict, weakens a gate, or closes a phase; anything they produce still crosses the Wall as an inert proposal and still clears the same both-polarity gate. Reach for them when the task matches:

- **`fp-check`** (Trail of Bits) — systematic false-positive verification of a suspected finding → `TRUE POSITIVE | FALSE POSITIVE` with documented evidence (spawns `data-flow-analyzer` / `exploitability-verifier` / `poc-builder` sub-agents). Use to *validate* a specific finding; it is the both-polarity / RED→GREEN discipline mechanized. Not a bug-hunter.
- **`trailmark`** (Trail of Bits) — multi-language source-code graphs: call graphs, taint propagation, blast radius, entry-point enumeration, SARIF-onto-graph projection (`audit-augmentation`). Closest external prior art to our own CPG/reachability flagship — consult as reference, adapt to the canonical schema, then pass the same gate.
- **`feature-dev`** (official) — codebase-aware architecture + review agents (`code-architect`, `code-explorer`, `code-reviewer`). Use when scoping/designing a new track (e.g. the control plane, Doc 20).
- **`claude-md-management`** (official) — `revise-claude-md` captures session learnings into project memory; `claude-md-improver` audits CLAUDE.md quality. Supports the §1 gate-closing / session-continuity ritual alongside `BUILD_STATE/` + memory.
- **`superpowers`** (official) — `brainstorming` (intent→requirements, i.e. the PRD/destination), `writing-plans` (spec→gate-first build doc), `subagent-driven-development` / `dispatching-parallel-agents` / `executing-plans` (multi-agent orchestration), `test-driven-development`, `verification-before-completion`, `using-git-worktrees`, `finishing-a-development-branch`.
- **`/git-cleanup`** (Trail of Bits) — categorizes local branches/worktrees (merged / squash-merged / superseded / active) and prunes safely. **Manual-invoke only** (`disable-model-invocation: true`) — it is never auto-triggered because it deletes; run it deliberately.

## 7. File and repo conventions

- **GitHub remote:** https://github.com/krishkuchroo/sentryV2 — `main` is the default and working branch. All PRs target `main`.
- Final deliverables live where the contract says (`schema/`, `infra/`, `collectors/`, `tests/`, `fixtures/`, `docs/`). Keep scratch out of deliverable dirs.
- One concern per file. Tests live in `tests/`, fixtures in `fixtures/`, never inline.
- Commit messages state what gate the change makes pass.

## 8. Honesty and reporting

- Report what you did, what you ran, and what you observed — in that order. Distinguish "I ran X and saw Y" from "X should do Y."
- Surface uncertainty and dead-ends; do not paper over them. A flagged unknown is worth more than a confident guess.
- Never weaken a fixture, a gate, or a contract to make progress look better. The methodology is the product's credibility.

## 9. Forward compatibility

When a v2 decision has a v3/v4 consequence (e.g. edges carrying traversal-condition properties as the v4 seam), note it where you make the decision (Doc 18). Build broad but **prove narrow first** — one language, one CVE, gold tier, both polarities, before breadth.

## 10. The fleet & the current track (Doc 22 / BUILD_STATE)

Breadth is now built by a **fleet orchestrator** (`harness/orchestrate.py`, Doc 22): per unit it runs a headless builder → an **objective gate** → an **independent reviewer** (a fresh agent, ≠ builder) that must ACCEPT before the unit goes `green`. It never fakes green and never auto-approves — the human runs `approve` (Doc 22 §… / §1 here). This is §0/§1 mechanized, not a new way to close a phase.

- **`BUILD_STATE/` is the fleet's shared memory** for the active track: `STATUS.yaml` (live per-unit state), append-only `EVENTS.log` (never edit prior lines), `BACKLOG.yaml` (the unit surface + each unit's assigned gate), `units/*.md` (per-unit build/review record). Reconstruct "where we are" from these.
- **Gates run through the harness venv:** `.venv/bin/python -m pytest …`. A bare system `python3` may lack deps (e.g. PyYAML) and give false collection errors — always use the venv to reproduce a gate result.
- **Builders may not edit `tests/` or `gate_registry.yaml`** — the orchestrator's protected-path guard escalates any unit that does. A builder authoring its own gate is the tamper the immutable-gate rule prevents; **registering a new gate is a human act (§2 extension procedure), never an agent's.** When a unit's gate is tagged `(new)` / unregistered, it stops `needs-human` (or escalates on a protected-path write) and waits for you.
- **A gate is only trustworthy if it can go RED on a defect in the code it certifies.** A gate that stays green when you sabotage the unit's own code certifies nothing (Doc 12) — re-point or re-author it, don't accept the false green.
- **RESUME HERE (updated 2026-07-07).** Data plane + breadth CLOSED (43 approved, PR #9 on `main`; `lang.php`/`lang.rust` blocked). **Control-plane track (Doc 23) BUILT:** all 12 `cp.*` units green via the fleet, committed on branch **`control-plane`** (`de841d7`); `sentry scan` runs end-to-end. `cp.acceptance` is the remaining owner stop-point.
  - **NEWEST — GraphRAG agent: OWNER-DECIDED PRIMARY DIRECTION (2026-07-10). Be precise: only a
    PoC is built; the hybrid architecture itself is a decided plan, NOT built code.** Still
    EXPLICITLY OUTSIDE §0/the Wall today — no verdict/schema/gate has been touched by this track.
    Owner's question: can an LLM agent with direct read-only Cypher access to the persisted graph
    close detection-breadth gaps faster than hand-authoring catalog entries? Live-scanning
    `OWASP/NodeGoat` with the production pipeline first returned **0 findings** despite ~15 real
    documented vulns — root cause verified (not assumed): the sink/taint catalog is narrow (14
    sinks/7 languages) and `collapse_flows` only resolves single-flat-call taint sources, never a
    chained accessor (`req.body.x`). Built a ~200-line single-tool (`run_cypher`) hand-rolled loop
    over headless `claude -p` (no framework) — code at
    `docs/research/graphrag_agent/graph_agent_poc.py`. A Shape-A-only (data-flow-only) prompt found
    **6 of 15 (40%)** real vulns, zero false positives. Adding an explicit generic multi-shape
    strategy (data flow / absence-of-control / disabled-fix comment-mining /
    pattern-in-literal+dependency-sweep — NOT NodeGoat-tuned, standing config for any target) raised
    it to **13 of 15 (87%)**, still zero false positives, with honest self-reported non-checks
    (flagged A9 as genuinely unchecked because `:Dependency` nodes don't exist for this scan, rather
    than guessing). **Two real bugs surfaced as a side effect, independent of this experiment:**
    (1) some `CpgCall` nodes have no `CONTAINS_CALL` edge back to their file (Joern collector gap —
    calls nested in an arrow function assigned to an object property), reproduced 3x as 3 different
    wrong file attributions on the same finding; (2) the already-tracked `RESOLVES_TO`
    cross-partition fan-out (memory `persist-roundtrip-crosspartition-fanout`) was re-confirmed
    live. Also found+fixed, unrelated to this track: `dispatch/cli.py` was missing its `sys.path`
    bootstrap (`./sentry` couldn't run standalone). **The 4-stage hybrid** (deterministic pass ->
    MCP-backed autonomous discovery -> independent verification, reusing the installed `fp-check`
    skill rather than self-grading -> promotion to either a proposed catalog/gate entry or a schema
    `Observation` node, NEVER directly to a trusted `Finding`) is the OWNER-CHOSEN direction to build
    and test against the current system — designed, NOT built. State:
    `BUILD_STATE/GRAPHRAG_AGENT_RESUME.md` + memory `graphrag-agent-poc-explored`. **Next concrete
    increment: Stage 2 — swap the PoC's hand-rolled text protocol for a real MCP Cypher server.**
  - **scan persistence BUILT (2026-07-07). Branch `scan-persistence`, PR raised (base `catalog-breadth-fleet`) — awaiting your review+merge + §2 gate registration.** Every `sentry scan` now ADDITIVELY persists its correlated graph into the `sentry-system` Neo4j DB (see updated "Scan facts" below); the repo + its vuln taint paths are Cypher-queryable. Round-trip both-polarity gate **`G-PERSIST-ROUNDTRIP-E2E`** GREEN + §1.4-falsified (drop FLOWS_TO → RED; **closes the P4 "edges never round-trip-verified" risk**); `tests/test_scan_persist_wiring.py` locks the fail-silent wiring. Full no-DB suite **342 passed / 2 skipped**. Live `sentry scan ./VulnerableApp-master` persisted **12213 nodes / 18874 edges** (incl **2002 FLOWS_TO**). Gate NOT registered (snippet in the resume). State: `BUILD_STATE/SCAN_PERSISTENCE_RESUME.md` + memory `scan-persistence-built.md`. **The 4 DBs are all MADE + online** (`docker compose -f infra/docker-compose.yml up -d`): `sentry-system` (populated), `sentry-reference`/`sentry-version` (schema + only the 1-CVE flagship gold seed), `sentry-fabric` (composite VIEW over system+reference). The live scan reads ONLY `sentry-system`.
  - **⏭ NEXT SESSION — PICK UP HERE: bind the dependency-CVE reachability flagship (lights up `sentry-fabric`).** The live scan wires **3 of 6 verdicts** (all read `sentry-system` only); the other 3 are honestly reported unbound. **Highest-value next increment:** bind the **dependency-CVE reachability** verdict so a known-vulnerable dependency that is actually REACHABLE fires — the flagship join over the composite `sentry-fabric` (system deps ⋈ reference CVE/CPE canon). Two gate-first pieces: (a) **populate `sentry-reference` for real** via a reference-refresh loader (role `reference_refresh_role`/`reference_refresh_user`; today it holds only the 1-CVE P5 gold seed); (b) **bind the verdict in `driver._VERDICT_BINDINGS`** (`dispatch/driver.py`) + its graph-extraction, both-polarity (reachable-vuln-dep repo FIRES / patched-or-unreachable SILENT), human-registered gate. Prior art: P5 flagship (memory `p5-flagship-setup-gaps`; `EXPORTS_MODULE` bridge already built in `correlate`). Also open: param-source **sink-catalog breadth** (turn the 241 `@RequestParam` sources into live findings — `BUILD_STATE/PARAMSRC_RESUME.md`); the other 2 unwired verdicts (pin/version→`sentry-version`, cross-service/config); persisting Findings as first-class `Finding` nodes.
  - **Repo acceptance/robustness now runs through `harness/verify_repo.py`** (supersedes `gap_fix_loop.py` for this): live-scans an owner repo, logs each failure to append-only `docs/robustness/VERIFY_EVENTS.log`, and per failure runs a bounded (`MAX_ITERS=3`) DEBUGGER↔MANAGER loop of headless `claude -p` sessions — generalizing fix + INERT both-polarity gate under `docs/robustness/proposed_gates/` + postmortem; MANAGER fail-closed; a `git diff` guard rejects any touch of `tests/`/`fixtures/`/`gate_registry.yaml`/`schema/`; STOPS for human review, never approves/registers. Plan = `docs/superpowers/plans/2026-07-05-repo-verification-loop.md`.
    - **Run:** `export SENTRY_ACCEPT_REPO=<local path>; caffeinate -dimsu .venv/bin/python harness/verify_repo.py`. Debugger+manager are separate Opus sessions (`DEBUGGER_MODEL`/`MANAGER_MODEL`). **Lesson:** `MAX_TURNS` must be generous (80, not 30) or agents exhaust turns before finishing the fix→gate→postmortem→ledger cycle and the loop spins. Role templates forbid agents reading the target repo's solution/answer key.
  - **Scan facts (re-derived twice — remember):** `driver.scan` computes findings **in-memory** (DB-independent — still runs with zero infra, which the no-DB gates/CI depend on). **As of 2026-07-07 it ALSO persists the correlated graph** to `sentry-system` when reachable (`_maybe_persist`→`collectors/graph_persist.py`→certified `system_store.write_batch`, AS collector_user; ADDITIVE, fail-silent, `SENTRY_PERSIST`-gated) so the graph is durably Cypher-queryable — the verdict path itself is unchanged. **Joern** is found via `$JOERN_HOME`/`~/joern/joern-cli/bin`, NOT PATH. The front door wires `joern_adapter` + `dependency_collector` + **3 of 6 verdicts** (`secret_reachable`, `reachable_dangerous_sink`, `reachable_tainted_sink`) via `run_verdicts`/`_VERDICT_BINDINGS`. Engine does **reachability + arg-safety AND (Tier-2) source→sink taint** over the new `FLOWS_TO` edge — a CALL→CALL collapse of Joern's `REACHING_DEF` DDG, **intraprocedural (`proven`) + cross-method stitched (`inferred`, §11: caller arg i → resolved callee param i via CALL+AST)**. Live VulnerableApp SQLi now spans Level1/2/3 across controller→service.
  - **ACTIVE TRACK — Java detection. Tier 1 APPROVED (2026-07-05); Tier 2 taint + §11 interproc stitch APPROVED (2026-07-06).** **Tier 1** (fqn candidate-set + weak-crypto + XXE + insecure-deser): both-polarity green, REGISTERED (`G-JAVA-T1-*`), fixtures `fixtures/java_tier1_gold/`. **Tier 2 taint** (SQLi + cmd-injection + path-traversal + open-redirect + XSS + LDAP): the `FLOWS_TO` §9 schema edge (schema `2.0.0-draft.6`, INV-FLOWS-TO), the `collapse_flows` adapter, the `reachable_tainted_sink` verdict, and `dispatch/taint_catalog.py` — all both-polarity green + §1.4-falsified, plus the **§11 interprocedural stitch** — REGISTERED (`G-TAINT-SCHEMA/-ADAPTER/-VERDICT/-SQLI-E2E/-BREADTH-E2E/-INTEGRATION/-INTERPROC-E2E`), fixtures `fixtures/java_tier2_gold/` (14 tiny captures + `capture.sh`). Full no-DB suite **305 passed**. **Live `sentry scan ./VulnerableApp-master`: real SQLi `reachable_tainted_sink` spanning `getCarInformationLevel1/2/3` + `doesCarInformationExists*` via `applicationJdbcTemplate.query` (controller→service, cross-method) — was 0 taint.** Spec: `docs/superpowers/specs/2026-07-06-java-tier2-taint-design.md` (§11 = stitch); plan: `docs/superpowers/plans/2026-07-06-java-tier2-taint.md`; state: `BUILD_STATE/JAVA_TRACK_RESUME.md`. **Next (Tier 2 APPROVED — no approval pending):** **source/sink catalog coverage for the app's real input patterns** — the 5 non-SQLi classes fire on the intraproc+interproc fixtures but stay silent live because VulnerableApp receives input via Spring `@RequestParam`/`@PathVariable` **method parameters** (a param-taint source, not the `Map.get`/`getParameter` CALL sources the catalog models) and its sinks may differ from the catalog FQNs — a distinct catalog/source-model task, NOT a stitch gap; **optional Neo4j persistence** still open.
    - **Gate-proving lesson (2026-07-06):** after a sub-second `sed`/script rewrite of a `.py`, Python 3.14 may serve a **stale `__pycache__/*.pyc`** (mtime-based invalidation misses same-second writes) → a false RED/GREEN. `find . -name __pycache__ -type d -exec rm -rf {} +` before trusting the result. Also: `git checkout <file>` does NOT restore an **untracked** (not-yet-committed) file — restore falsification sabotage via Edit, not checkout.
  - **ACTIVE TRACK — catalog_breadth (per-language detection catalogs). Branch `catalog-breadth-fleet` (last commit `5260b06`; descends from `control-plane` via `sentry-ui`). Fleet STOPPED by owner 2026-07-07 (session tokens) — NOT approved, NOT closed.** Goal: give the wired Joern adapters beyond Python/Java real sink/taint catalog DATA, reusing the language-agnostic engine unchanged (no new verdict/schema). Foundation = `dispatch/catalog_data/` per-language data split (`*_sinks.py` / `*_taint.py`, aggregated by `sinks.py`/`taint.py`, imported late by `sink_catalog`/`taint_catalog`). Plan `docs/superpowers/plans/2026-07-06-catalog-breadth.md`; blueprint `docs/superpowers/specs/2026-07-06-multi-language-detection-blueprint.md`; state = `BUILD_STATE/` (`catalog_breadth` track) + memory `catalog-breadth-fleet-build.md`.
    - **Built via the fleet in pipeline mode** (`orchestrate.py run … --effort xhigh --arm-wait 30`; I added `--effort` + `--arm-wait` + skip-unarmed-`(new)`). Cadence: human §2 authors the RED both-polarity gate + captures tiny Joern fixtures + registers `G-CATALOG-*`; the fleet builder adds ONLY `dispatch/catalog_data/` data; independent reviewer falsifies; owner approves.
    - **9 catalog units reviewer-GREEN** (data committed in `5260b06`): `python.cmdi` (os.system cmdi), `python.taint` (SQLi cursor.execute + path open, arg 1), `python.sink` (hashlib.md5), `javascript.taint` (child_process.exec), `javascript.sink` (crypto.createHash), `ruby.taint` (gets→system), `ruby.sink` (Digest.hexdigest string-arg), `csharp.sink` (MD5.Create), `data-split`. Catalog now has **14 sink entries + cross-lang taint** across Python/Java/JS/C#/C/C++/Ruby (imports clean). **Armed + todo, NOT built** (resume by relaunching the fleet): `csharp.taint` (Console.ReadLine→Process.Start), `c.sink` (strcpy), `cpp.sink` (sprintf), `kotlin.reuse`+`typescript.reuse` (reuse Java/JS entries, ZERO new data). **BLOCKED:** `go.taint`/`go.sink` (`gosrc2cpg` NoSuchElementException — `BUILD_STATE/units/catalog.go.blocked.md`).
    - **Lessons (in memory `catalog-breadth-fleet-build.md`):** (1) **Discrimination test** — a symbol-presence both-polarity gate is VACUOUS unless cataloguing the SAFE symbol makes the safe fixture FIRE; the reviewer REJECTED `ruby.sink` for this (rubysrc2cpg stubs `Digest::MD5` but not `Digest::SHA256`→`<unknownFullName>`, and mislabels SHA512 as SHA1) → re-authored to string-arg `Digest.hexdigest` (both resolve). Run it on every symbol-presence fixture. (2) **Session-limit bursts** — `claude -p rc=1 "hit your session limit"` makes units todo→building→escalate in 3–6s (bogus); diagnose by duration, `orchestrate.py reset <unit>` after the limit resets. (3) **Tight-landing** — prepare test+unit.md+`registry_snippet.yaml` in scratchpad, then ONE bash call `cp`+`cat snippet >> gate_registry.yaml`+`git add <explicit>`+commit (RED-check AFTER commit); a long uncommitted-protected-path window escalated `c.sink`. (4) taint units use single-level sources (labeled) — multi-level/param sources are the out-of-scope `collapse_flows`/param-source engine gap.

---

**Priority order when rules tension:** the Wall (§0) > build-loop discipline (§1) > schema conformance (§2) > everything else. When in doubt, run the gate and paste the output.
