# Doc 23 — Scan Front Door & Control-Plane Orchestration

| Field | Value |
|---|---|
| **Document** | 23 — Scan Front Door & Control-Plane Orchestration |
| **Tier** | 5 — Orchestration (the automatic front door over Tier-2 collectors) |
| **Status** | DRAFT FOR REVIEW |
| **Conforms upward to** | Docs 1–3 (LOCKED), 20 (build-sequence map), 21 (universal collector & dispatch design), 18 (seams), CLAUDE.md §0/§1/§10 |
| **Supersedes the loose "Doc 20" label** in CLAUDE.md §10 (Doc 20 already exists as the build-sequence map; this is the actual scan-front-door contract it pointed at) |
| **Companion files** | `dispatch/` (inventory + router — *not yet built*), `sentry` CLI entry (*not yet built*), `verdict/reachable_dangerous_sink.py` (*not yet built*), `fixtures/diverse_polyrepo/` (*authored as setup*) |
| **Built by** | the fleet orchestrator (`harness/orchestrate.py`, Doc 22): per unit builder → objective gate → independent reviewer → **green**. Owner cadence (§6.1, LOCKED): the fleet builds the WHOLE track to green in one autonomous run, then STOPS at `cp.acceptance` for a single human batch approval — it never self-approves. Track backlog = `BUILD_STATE/BACKLOG.yaml` (control-plane track). |
| **Verified** | **NOT YET.** Design contract. No unit here has a green gate. Nothing is built until its unit's both-polarity gate exists and is registered (human act, §2 extension procedure). |
| **Repo path** | `docs/contracts/23_SCAN_FRONTDOOR_CONTROL_PLANE.md` |

> **How Claude Code must use this document (cold-session / fleet contract).** This is the front door that turns the hand-aimed collectors (proven in PR #9) into `sentry scan <repo> → Findings`. It is a **contract, not code**: it fixes the destination, the definition of "works", the gate set, and the build sequence. A fresh session (you) executing this via the orchestration skill needs **no prior chat context** — §7 is the context capsule; read it first, then `BUILD_STATE/BACKLOG.yaml`. **The Wall (CLAUDE.md §0) is unchanged:** every layer here is collection (below the Wall) except L5, the deterministic Cypher verdict, which stays the only decider. The one LLM judgment this whole doc grants is **L1 dispatch — choosing which adapter to trigger from deterministic facts**. Nothing here lets an LLM decide a verdict, quantify an inventory by judgment, weaken a gate, or close a phase.

---

## 1. Purpose & destination

The data plane is proven but every collector is still aimed **by hand** at a fixture. This doc builds the automatic front door:

```
sentry scan <repo | git-url@commit>
   → L0 discover (deterministic facts: langs, services, deps)
   → L1 dispatch (LLM chooses adapters from the facts)
   → L2/L3/L4 collect · normalize · correlate  [built in PR #9]
   ══════════════════ THE WALL ══════════════════
   → L5 verdict reads (deterministic Cypher, the only decider)
   → Findings
```

**The product promise:** point it at an *unknown* repo and it works — no per-repo hand-code. "Works" is defined precisely in §2 so the promise is falsifiable, not aspirational.

## 2. Definition of "works" (two axes — the epistemic split)

A both-polarity gate needs **ground truth**. An arbitrary user repo has **unknown** contents, so "run it and trust the output" is unfalsifiable by construction. "Works" therefore splits into two claim kinds:

- **INVARIANT claims — checkable on ANY repo, no ground truth needed.** The scan terminates and does not crash; **every** emitted node/edge is schema-conformant (§2, `schema.json`), partitioned under one `scan_id`, and carries a `provenance` label; and it **degrades gracefully, never silently** — input it cannot map cleanly is emitted as `inferred`/`indeterminate` / a generic `Observation`, never dropped. These run against a real unknown repo (the user's clonable diverse repo).
- **GROUND-TRUTH claims — proven only on fixtures we control.** Discovery finds *exactly* the inventory present, **no phantoms**; the verdict *discriminates* vulnerable from patched. These run on authored fixtures whose true answer is known.

> **"Works on any repo" = INVARIANTs hold everywhere + discrimination PROVEN on fixtures.** It is **not** "finds every bug in every repo" — no one can gate that. This is Doc 21 §1 "degrade gracefully, never silently" made into an acceptance criterion.

## 3. Architecture (= Doc 21; do not re-derive)

The layered model, the Wall placement, and the L2 substrate are specified in **Doc 21 §2–§7**. This doc does **not** restate them. The two load-bearing boundaries a builder must hold:

- **L0 Inventory is DETERMINISTIC.** The agent *drives tools* (tokei/Linguist → languages; docker-compose/k8s/build-manifest parse → `Service`/`Image`; Syft → SBOM → `Dependency`; framework route detection → `EntryPoint`/`Endpoint`). Every fact is **tool-produced**, never an agent judgment. Provenance = `declared` (from a manifest) or `proven` (directly observed). The router never re-derives L0.
- **L1 Dispatch is the ONE Wall-legal LLM seat.** The agent reads the L0 facts and *chooses which adapter/collector to trigger per service-slice*, by **presence + attack-surface role** (an exposed small gateway outranks a large internal library). It chooses collectors; it never emits a verdict, never edits a fact. Its choices are logged and auditable but carry zero verdict authority.

L2 (adapters → graph), L3 (normalize-before-write), L4 (correlate into one graph + dependency→module bridge) are **already built and approved** (PR #9). L5 verdicts are deterministic Cypher, generic and shape-based.

## 4. The argument-sensitive sink catalog (load-bearing)

The depth proof (§5.1) turns on a subtlety a naive build gets wrong. docling-core `v2.48.3` calls `yaml.load(f, Loader=yaml.FullLoader)` (**unsafe**); `v2.48.4` calls `yaml.load(f, Loader=yaml.SafeLoader)` (**safe**). **Both call `yaml.load`.** A symbol-only sink catalog fires on the fix → false positive → the gate is meaningless.

**Requirement:** the sink catalog carries an **argument-safety predicate**, not just a symbol. For `yaml.load`, safe iff `Loader ∈ {SafeLoader, CSafeLoader, BaseLoader}`. Joern exposes call arguments including the named `Loader` kwarg (`argumentIndex -1`), so this is implementable on the CPG; the retired `ast` adapter could not express it. The `reachable_dangerous_sink` verdict fires iff a dangerous sink is **reachable from an exposed entry point AND its arguments fail the safety predicate**.

## 5. The gate set (three kinds; every fixture named)

### 5.1 Depth proof — ground truth (the north star)
Real repo `docling-project/docling-core`, tags `v2.48.3` (vuln) vs `v2.48.4` (fixed), CVE-2026-24009. Run end-to-end through `sentry scan`:
- **FIRE:** `v2.48.3` — `reachable_dangerous_sink` fires (`yaml.load` reachable, `Loader=FullLoader` fails the predicate).
- **SILENT:** `v2.48.4` — same repo, same shape, `Loader=SafeLoader` passes the predicate → no Finding.
- **Constraint:** no per-repo hand-code. The only difference the pipeline sees is the source. Sink at `docling_core/types/doc/document.py` classmethod `DoclingDocument.load_from_yaml`.

### 5.2 Breadth proof — ground truth (dispatch generalizes)
Authored fixture `fixtures/diverse_polyrepo/` — a **small controlled multi-language, multi-service** repo whose exact inventory is known:
- **FIRE (exact inventory):** discovery finds exactly its languages/services/deps.
- **SILENT (no phantoms):** it invents no service/lang/dep that is not present.
- Dispatch fans out to the correct frontend per service; a substrate absent from the fixture is **not** triggered.

### 5.3 Invariant gates — any repo (handles unseen diversity)
Run against the user's real clonable diverse repo (unknown contents):
- terminates, no crash; every node/edge schema-conformant + `scan_id`-partitioned + provenance-labeled; unmapped input → `indeterminate`/`inferred`/`Observation`, never dropped, never crashed.
- Asserts well-formedness + graceful degradation **without** asserting "found the right things" (unknowable). Plus a dedicated `cp.degrade-graceful` fixture (an unsupported-language service) that must yield a labeled `Observation`, not a drop.

### 5.4 Integration seams (this is an integration, not a greenfield build)

The control plane is **new front-of-house (L0/L1/CLI) bolted onto an existing, partly-matured verdict engine + the built collectors.** Two seams a builder must honor rather than reinvent:

- **Seam A — front door ↔ data plane (bind, don't reimplement).** `sentry scan` orchestrates the *existing* collectors — `collectors/joern_adapter.py`, `collectors/dependency_collector.py`, `collectors/correlate.py`, `collectors/framework.py` (`emit_node`/`emit_edge`) — under **one** `scan_id`. The composition guarantee: the existing verdicts (SCA / secret / config / xservice) must still FIRE when **driven by the scan**, not only when hand-fed by their unit gate. A scan that produces a correct graph but a verdict that only worked on a hand-built shadow is not integrated.
- **Seam B — the verdict registry is the hub (adopt, don't grep).** `verdict/registry.py` (from the `control-plane-stage1` work) is the single authoritative `finding_type → query` map — *"the control-plane analogue of gate_registry.yaml."* The front door runs verdicts **through the registry**, never by importing modules ad hoc. Today only `reachable_vulnerable_dependency` is registered, and the registry expects each module to expose **two Cypher forms** — `COMPOSITE_READ_STRICT` (zero inferred-edge tolerance) and `COMPOSITE_READ_PROVISIONAL` (admits inferred, deterministic weakest-edge confidence). The other four verdicts are heterogeneous Python `decide()` funcs, not registered, no forms. Bringing them all under the registry (register + both forms + a conformance check that each Cypher form agrees with its `decide()` on the fixtures) is the integration workstream. New verdicts (`reachable_dangerous_sink`) register into the same hub — never standalone.

The Wall is unchanged by either seam: the registry holds no logic and computes nothing (it only names which deterministic queries exist); the Cypher forms remain the only decider.

## 6. Build sequence — Approach A (walking skeleton → breadth fan-out)

Prove the thinnest end-to-end path first (the **template**), then replicate outward — the pattern the data-plane spine (7 units) → breadth fleet (34 units) already proved. Full unit specs (gate id, ground-truth fixture, `depends_on`, `may_edit`) live in `BUILD_STATE/BACKLOG.yaml` under the `control-plane` track. At a glance:

**Spine (narrow: Python + deps, single service) — the template:**
| unit | does | both-polarity gate |
|---|---|---|
| `cp.scan-frontdoor` | `sentry scan` CLI: resolve/clone → pin `scan_id`+`commit_sha` → scan context | valid target → clean ctx; bad/dirty → fail-closed, no partial `scan_id` |
| `cp.inventory-min` | L0: drive tokei + Syft on the slice | docling → Python + deps as facts; empty dir → nothing (no phantoms) |
| `cp.dispatch-min` | L1: router picks `joern_adapter` + Syft→OSV from facts | Python present → joern selected; absent → not selected |
| `cp.correlate-min` | L4: adapter + deps into one graph + dependency→module bridge | docling graph has BOTH `CpgMethod` AND `Dependency`, bridged |
| `cp.verdict-registry-adopt` | adopt `verdict/registry.py` (stage1); register **all** existing verdicts, each with strict + provisional forms (Seam B) | registry validates every entry; each registered verdict resolves to a strict AND provisional form; malformed/absent-form entry → loud reject |
| `cp.sink-catalog` | L5: arg-sensitive catalog + `reachable_dangerous_sink` verdict, **registered into the registry** | `Loader=FullLoader` reachable → FIRE; `Loader=SafeLoader` → SILENT |
| `cp.verdict-driver` | front door driver: run **every registered verdict** over the scan graph (Seam A) | **composition regression:** existing SCA/secret/config verdicts FIRE when driven via the scan (not hand-fed); patched graph stays SILENT |
| `cp.scan-e2e` | wire the above behind `sentry scan` | **north star:** docling 2.48.3 FIRES / 2.48.4 SILENT end-to-end via the registry-driven front door, no per-repo code |

**Breadth fan-out (only after the spine is green — replicates the template):**
| unit | does | gate |
|---|---|---|
| `cp.inventory-full` | L0 generalize: services (compose/k8s/roots), multi-lang, IaC/config | diverse fixture → exact inventory, no phantoms |
| `cp.dispatch-full` | L1 generalize: multi-service fan-out, presence+role ranking | diverse fixture → right frontend per service; absent → not triggered |
| `cp.degrade-graceful` | emit `indeterminate`/`inferred`/`Observation` where mapping is poor | unsupported-lang fixture → labeled `Observation`, not drop, not crash |
| `cp.invariants-anyrepo` | the any-repo invariant suite | run vs the owner's clonable repo → all invariants hold |
| `cp.acceptance` | terminal integration checkpoint: assemble the review package | **all** track gates green + `sentry scan <owner-repo>` ingests end-to-end (well-formed, labeled, no crash, no silent drop) + docling depth proof + diverse breadth proof all green |

**Ordering:** spine units are strictly sequential (each `depends_on` the prior); `cp.scan-e2e` gates the whole spine. Breadth units `depend_on` `cp.scan-e2e` and may run in parallel. `cp.acceptance` `depends_on` every other unit and is last.

### 6.1 Build cadence & approval (owner decision, LOCKED)

The fleet builds the **entire** track to `green` in one autonomous run — spine first (sequential), then breadth (parallel) — with the independent reviewer (≠ builder) accepting each unit (both-polarity + RED→GREEN falsification on the unit's OWN code). **The human does NOT hand-verify per unit.** The fleet then runs `cp.acceptance` and **STOPS at green**, presenting the review package (all gate output + the `sentry scan <owner-repo>` result).

**§0/§1 remain inviolable:** the fleet builds to `green` only; it **never marks any unit `approved`, never self-approves, never fakes green**. `green → approved` is the owner's single batch decision at the acceptance checkpoint. A cold session that finds itself about to write `approved` has misread this doc — stop and present for review.

**Trade-off acknowledged:** batching approval to the end moves the human safety net to the end; because the spine is the template breadth replicates, the in-loop guard against a replicated spine flaw is the independent reviewer + both-polarity + falsification, not a human mid-checkpoint.

### 6.2 Acceptance ingestion & the robustness loop (the real "working" bar)

The owner's definition of *working* (LOCKED): **the control plane is proven working only when the owner hands it a repo, the whole pipeline triggers end-to-end, and it extracts something real out of it** (≥1 Finding, or — where the repo is clean — a well-formed, fully-labeled correlated graph with no crash and no silent drop). Green unit gates are necessary but not this bar; this live ingestion is.

**The robustness loop (real-time fixing + a failure doc).** During the acceptance ingestion, any failure (crash, unhandled construct, a detected silent drop, an invariant violation) is closed *in the run* by the existing **FIXER↔MANAGER loop** (`harness/gap_fix_loop.py`): a FIXER subagent diagnoses and fixes, an **independent MANAGER** subagent verifies the fix against explicit criteria + the Wall + the gates, both communicate through a shared ledger, and a **human reviews the diff before commit**. Each closed failure emits a **robustness postmortem** to `docs/robustness/<date>-<failure-mode>.md`: what failed, why, what changed, and **which both-polarity gate now covers it** so the same failure can never silently return.

**Discipline the loop MUST hold (non-negotiable):**
- A fix must **generalize** — graceful degradation or a generalized handler for the failure *class* — **never per-repo hand-code** for the owner's specific repo. A patch that only makes this one repo pass, with no generalizing gate, is rejected by the MANAGER.
- Every fix lands with a **both-polarity gate** for the new failure mode (human-registered, §2/§10) — the failure becomes a permanent falsifiable guard, which is what "more robust" means here. Discovering a new failure on the owner repo *grows the fixture/gate corpus*.
- The Wall is unchanged: fixers edit collector/dispatch code below the Wall; they never write a verdict, never weaken a gate, never self-approve. The MANAGER's tested verdict + the human's diff review are the close criteria.

This makes the acceptance run a **robustness-hardening pass**, not just a demo: the owner's real repo is the input that turns unseen-diversity failures into documented, gated invariants.

## 7. Context capsule (read first in a cold session)

Everything a fresh builder needs, by pointer — no chat history required:

- **Locked architecture:** Doc 21 (L0 deterministic facts / L1 = the one LLM dispatch seat / L5 = only decider). This doc = the buildable contract over it.
- **Depth target:** docling-core `v2.48.3` FIRE vs `v2.48.4` SILENT, CVE-2026-24009; sink `DoclingDocument.load_from_yaml` in `docling_core/types/doc/document.py`; **discriminator is the `Loader` kwarg, not the symbol** (§4). Joern installed at `~/joern/joern-cli/joern` (not in repo). See memory `p7-generalized-reachability-track`.
- **Wall & discipline:** CLAUDE.md §0 (Wall), §1 (both-polarity + human approval), §10 (fleet mechanics). Builders may not edit `tests/` or `gate_registry.yaml`; registering a gate is a human act.
- **Existing assets:** `collectors/joern_adapter.py`, `collectors/framework.py` (`emit_node`/`emit_edge`, schema-valid facts), `collectors/dependency_collector.py`, `collectors/correlate.py`; `verdict/{reachable_vulnerable_dependency,secret_reachable,dangerous_config,purl_match}.py`; schema labels incl. `Service/Endpoint/EntryPoint/Image/Dependency/CpgModule/CpgMethod/CpgCall/Secret/Observation/Finding`.
- **New surface this doc adds:** `dispatch/` (L0 inventory + L1 router), `sentry` CLI, `verdict/reachable_dangerous_sink.py`, `fixtures/diverse_polyrepo/`, the control-plane track in `BUILD_STATE/BACKLOG.yaml`.
- **Setup (human/lead act — perform before the fleet build starts, NOT a fleet-builder task):** (a) cherry-pick the 2 `control-plane-stage1` commits (verdict registry + strict/provisional forms) onto the working branch as the base for `cp.verdict-registry-adopt` (Seam B), then retire the stale worktree; (b) author `fixtures/diverse_polyrepo/` as breadth ground truth. Both are ground-truth/gate-adjacent, so they are human-authored (like gates), never left to a builder. Their completion is tracked in `BUILD_STATE/` before any unit goes `building`.
- **Gate harness:** `.venv/bin/python -m pytest …` (never bare `python3`). Bring up graph env via `./scripts/bootstrap.sh` for `neo4j`-marked gates.

## 8. What exists vs what this builds

| Layer | State |
|---|---|
| L2 collect (langs/deps/routes/xsvc), L3 normalize, L4 correlate | **BUILT, approved (PR #9)** — the front door binds to these (Seam A), does not reimplement |
| L5 verdict engine | **PARTIALLY MATURED** — 5 verdicts built but hand-fed & heterogeneous; `verdict/registry.py` + strict/provisional started in `control-plane-stage1` (only SCA registered). This doc brings **all** verdicts under the registry, adds a uniform scan-driven driver (Seam B) + `reachable_dangerous_sink`. |
| L0 inventory, L1 dispatch, `sentry` CLI, arg-sensitive sink catalog, verdict driver | **NOT built — this doc's units build them, gate-first** |

## 9. Non-goals (YAGNI)

- Not a runtime/dynamic analyzer (that is v3). Static scan only.
- Not "find every bug" — see §2. The claim is a correct, labeled, comparable graph for any input, plus proven discrimination on fixtures.
- No new verdict *authority* for the LLM. L1 dispatch is the only LLM seat, and it only *chooses collectors*.
- No schema widening inside a collector — any new label/edge follows Doc 1 §9 (human-approved, gated).
