# Control-Plane (Scan Front Door) Implementation Plan

> **For agentic workers (the fleet):** this plan is realized as the `control-plane` track in `BUILD_STATE/BACKLOG.yaml` + the authored gate tests in `tests/`. The fleet (`harness/orchestrate.py`, Doc 22) builds unit-by-unit: builder → gate → independent reviewer → **green**. It never self-approves (Doc 23 §6.1). This doc is the per-unit gate-design blueprint the terse BACKLOG entries point at. Contract = `docs/contracts/23_SCAN_FRONTDOOR_CONTROL_PLANE.md`.

**Goal:** Build `sentry scan <repo|git-url@commit>` end-to-end — discover (L0, deterministic) → dispatch (L1, the one LLM seat) → drive the existing collectors → correlate → run the registry's verdicts → Findings — proven by docling `v2.48.3` FIRE / `v2.48.4` SILENT, generalized by a diverse fixture, and invariant-safe on any repo.

**Architecture:** New front-of-house (`dispatch/` + a `sentry` CLI) bolted onto the built data plane (L2/L3/L4 collectors, PR #9) and the partly-matured verdict engine (adopt `verdict/registry.py` from `control-plane-stage1` as the hub). Approach A: prove the thin spine first (the template), then fan out breadth. The Wall is unchanged — L0 is deterministic facts, L1 only chooses collectors, L5 Cypher is the only decider.

**Tech Stack:** Python 3 (repo venv `.venv`), pytest gates (`.venv/bin/python -m pytest`), Joern (`~/joern/joern-cli/joern`, not in repo) for CPG, Syft for SBOM, tokei/Linguist for languages, Neo4j (multi-db) for the graph, existing `collectors/framework.py` `emit_node`/`emit_edge`.

## Global Constraints (copied from Doc 23 / CLAUDE.md — every task inherits these)

- **The Wall (§0):** L0 inventory = tool-produced facts, never LLM judgment. L1 dispatch = choose collectors only, never a verdict. Never write a verdict or a fact-by-judgment. L5 Cypher is the only decider.
- **Both-polarity or it doesn't count (§1.4):** every gate needs a known-bad that FIRES and a known-safe that stays SILENT. A one-sided pass is a fail.
- **Falsifiable on the unit's own code (Doc 12, §10):** sabotaging the unit's code must turn its gate RED. A gate that stays green on a sabotaged unit is re-pointed, not accepted.
- **Immutable gates:** builders may not edit `tests/` or `gate_registry.yaml`. These are authored here (lead/human act) RED-until-built; the builder edits only the unit code until green.
- **Schema conformance (§2):** write only labels/edges/props in `schema/schema.json`, via `emit_node`/`emit_edge`. Any new label follows Doc 1 §9 (human-gated) — none is planned here.
- **Provenance on every write (Doc 2):** `declared` (from a manifest) / `proven` (directly observed) / `inferred` / `human`. L0 facts are `declared`|`proven`.
- **Partition:** one `scan_id` per scan; a collector for scan S writes only `scan_id=S`.
- **Gate harness:** `.venv/bin/python -m pytest …` (never bare `python3`). No-DB gates run with `-m "not neo4j"`; graph gates need `./scripts/bootstrap.sh` up.
- **Cadence (§6.1):** fleet builds the WHOLE track to green autonomously, stops at `cp.acceptance`, human batch-approves. Never mark `approved`.

---

## File Structure (decomposition locked here)

**New — `dispatch/` (the control plane front-of-house):**
- `dispatch/__init__.py`
- `dispatch/inventory.py` — L0. `inventory(repo_root, scan_id) -> Inventory`; drives tokei (langs), Syft (deps), compose/k8s parse (services). Pure of judgment: every field traces to a tool.
- `dispatch/router.py` — L1. `route(inv: Inventory) -> DispatchPlan`; maps present substrates → collector tasks by presence + role. The one LLM seat, but a pure function of the L0 facts (so it is gate-testable).
- `dispatch/sink_catalog.py` — argument-sensitive sink catalog. `SINKS: dict[str, SinkSpec]`; `is_dangerous(call_record) -> bool` via each spec's arg-safety predicate.
- `dispatch/driver.py` — orchestration. `scan(target, workdir) -> ScanResult`; `run_verdicts(scan_id, graph) -> list[Finding]` (iterates the registry).
- `sentry` (executable) / `cli.py` — `sentry scan <target>` → `driver.scan` → prints Findings.

**Adopt / extend — `verdict/`:**
- `verdict/registry.py` — cherry-picked from `control-plane-stage1`; extended to register all verdicts.
- `verdict/reachable_dangerous_sink.py` — NEW verdict; `decide(...)` + `COMPOSITE_READ_STRICT`/`_PROVISIONAL`.
- `verdict/{secret_reachable,dangerous_config,xservice_reachable_vulnerable_dependency}.py` — add `COMPOSITE_READ_STRICT`/`_PROVISIONAL` forms so they register.

**Fixtures (ground truth — authored this session):**
- `fixtures/diverse_polyrepo/` — small multi-lang/multi-service repo + `expected_inventory.json` (the known truth).
- `fixtures/docling_cpg/{vulnerable,patched}.graphson.json` — captured Joern exports of docling `v2.48.3`/`v2.48.4` (JVM-free gate, mirrors `fixtures/pyyaml_gold`).
- `fixtures/unsupported_lang/` — a service in a frontend-less language (for graceful degradation).

**Gate tests (authored RED this session, one per unit):** `tests/test_cp_*.py` (see each unit).

---

## The Units (Approach A: spine 1→8 sequential, then breadth 9→12 parallel, then 13)

Each unit below gives: **Files · Interfaces · Gate (both-polarity design) · depends_on · may_edit.** The "gate design" is what the RED test asserts; the builder writes the unit code until it passes.

### Spine (the template — narrow: Python + deps, single service)

#### Task 1 — `cp.scan-frontdoor` (CLI + scan context)
- **Files:** create `sentry`/`cli.py`, `dispatch/driver.py` (scan-context part), `dispatch/__init__.py`. Test: `tests/test_cp_scan_frontdoor.py`.
- **Interfaces — Produces:** `driver.resolve_target(target: str, workdir: str) -> ScanContext` where `ScanContext = {scan_id: str, commit_sha: str, root: str}`; `scan_id = sha1(target|commit_sha)`.
- **Gate `G-CP-FRONTDOOR` (no-db):** FIRE — a valid local path and a `git-url@commit` each resolve to a `ScanContext` with a non-empty deterministic `scan_id` + `commit_sha`. SILENT/fail-closed — a non-existent path / unresolvable ref raises and yields **no** partial `scan_id` (assert the exception; assert no context written). Falsify: make `scan_id` random → the determinism assert (same target → same id) goes RED.
- **depends_on:** [] · **may_edit:** ["dispatch/", "cli.py", "sentry"]

#### Task 2 — `cp.inventory-min` (L0, narrow)
- **Files:** `dispatch/inventory.py`. Test: `tests/test_cp_inventory_min.py`.
- **Interfaces — Produces:** `inventory(root, scan_id) -> Inventory`; `Inventory = {languages: list[LangFact], dependencies: list[DepFact], services: list[ServiceFact]}`; each fact carries `provenance` and `scan_id`. Consumes nothing from L1.
- **Gate `G-CP-INVENTORY-MIN` (no-db, on a tiny Python+deps fixture):** FIRE — on a fixture with `*.py` + a manifest, `languages` contains `python` and `dependencies` contains the manifest's packages, all `provenance ∈ {declared,proven}`. SILENT (no phantoms) — on an **empty** dir, `languages == [] and dependencies == []` (invents nothing). Falsify: hard-code `python` → the empty-dir no-phantom assert goes RED.
- **depends_on:** [cp.scan-frontdoor] · **may_edit:** ["dispatch/"]

#### Task 3 — `cp.dispatch-min` (L1, the LLM seat, narrow)
- **Files:** `dispatch/router.py`. Test: `tests/test_cp_dispatch_min.py`.
- **Interfaces — Consumes:** `Inventory`. **Produces:** `route(inv) -> DispatchPlan`; `DispatchPlan = list[CollectorTask]`; `CollectorTask = {collector: str, service_id: str, args: dict}`.
- **Gate `G-CP-DISPATCH-MIN` (no-db):** FIRE — given an `Inventory` with `python` + deps, the plan includes a `joern_adapter` task AND a dependency-collector task. SILENT (no over-dispatch) — given an `Inventory` with **no** Python, the plan includes **no** `joern_adapter` task. Falsify: always-append `joern_adapter` → the no-Python assert goes RED. (This is where the LLM chooses; the gate pins the required inclusion/exclusion, not the reasoning.)
- **depends_on:** [cp.inventory-min] · **may_edit:** ["dispatch/"]

#### Task 4 — `cp.correlate-min` (L4 wiring + bridge)
- **Files:** `dispatch/driver.py` (collect+correlate part); reuse `collectors/correlate.py`, `collectors/joern_adapter.py`, `collectors/dependency_collector.py`. Test: `tests/test_cp_correlate_min.py`.
- **Interfaces — Produces:** `driver.collect_and_correlate(plan, ctx) -> GraphHandle` (emits facts under one `scan_id`, builds the `Dependency-[:EXPORTS_MODULE]->CpgModule` bridge).
- **Gate `G-CP-CORRELATE-MIN` (no-db, on captured docling CPG + SBOM):** FIRE — after running the plan on `fixtures/docling_cpg/vulnerable` + its SBOM, the emitted node set contains **both** ≥1 `CpgMethod` AND ≥1 `Dependency`, joined by an `EXPORTS_MODULE` edge. SILENT — with the SBOM omitted, **no** `EXPORTS_MODULE` edge is emitted (bridge needs the dep fact; it is not fabricated). Falsify: emit the bridge unconditionally → the SBOM-omitted assert goes RED.
- **depends_on:** [cp.dispatch-min] · **may_edit:** ["dispatch/"]

#### Task 5 — `cp.verdict-registry-adopt` (Seam B — the hub)
- **Files:** adopt `verdict/registry.py` (cherry-picked); add `COMPOSITE_READ_STRICT`/`_PROVISIONAL` to `verdict/{secret_reachable,dangerous_config,xservice_reachable_vulnerable_dependency}.py`; register all. Test: extend `tests/test_cp_verdict_registry.py`.
- **Interfaces — Produces:** `registry.REGISTRY: dict[finding_type, entry]`; `registry.resolve(finding_type) -> entry`; each `entry.module` exposes both form constants.
- **Gate `G-CP-VERDICT-REGISTRY` (no-db):** FIRE — every registered `finding_type` resolves to an entry whose module exposes a non-empty `COMPOSITE_READ_STRICT` AND `COMPOSITE_READ_PROVISIONAL`, and all required fields validate. SILENT (loud reject) — a malformed entry (missing a form / missing a field) raises at import, does **not** silently register. Falsify: make `validate_entry` accept-and-continue → the malformed-entry assert goes RED.
- **depends_on:** [cp.correlate-min] · **may_edit:** ["verdict/"]

#### Task 6 — `cp.sink-catalog` (arg-sensitive catalog + the docling verdict)
- **Files:** `dispatch/sink_catalog.py`, `verdict/reachable_dangerous_sink.py` (registers into the hub). Test: `tests/test_cp_sink_catalog.py`.
- **Interfaces — Produces:** `sink_catalog.is_dangerous(call_record) -> bool` (arg-safety predicate); `reachable_dangerous_sink.decide(edges, sinks, entrypoints) -> VerdictResult` + form constants.
- **Gate `G-CP-SINK-CATALOG` (no-db, on captured docling CPG):** FIRE — `v2.48.3` graph: `yaml.load` reachable from an exposed entry point with `Loader=FullLoader` (fails predicate) → `fired`. SILENT — `v2.48.4` graph: same reachability, `Loader=SafeLoader` (passes predicate) → not `fired`. **Critical:** both call `yaml.load`; a symbol-only catalog fails the SILENT case. Falsify: drop the arg predicate (symbol-only) → the `v2.48.4` SILENT assert goes RED.
- **depends_on:** [cp.verdict-registry-adopt] · **may_edit:** ["dispatch/", "verdict/"]

#### Task 7 — `cp.verdict-driver` (Seam A — run all verdicts over the scan graph)
- **Files:** `dispatch/driver.py` (`run_verdicts`). Test: `tests/test_cp_verdict_driver.py`.
- **Interfaces — Produces:** `driver.run_verdicts(scan_id, graph) -> list[Finding]`; iterates `registry.REGISTRY`, runs each form, stamps `verdict_query_version`.
- **Gate `G-CP-VERDICT-DRIVER` (no-db, on a shadow graph carrying a reachable secret + a safe config):** FIRE (composition) — driving verdicts over the graph yields the `secret_reachable` Finding (proves an EXISTING verdict fires when driven by the front door, not hand-fed). SILENT — a graph where the secret is isolated yields no secret Finding. Falsify: hard-code the fixture's expected finding → the isolated-secret SILENT assert goes RED.
- **depends_on:** [cp.sink-catalog] · **may_edit:** ["dispatch/"]

#### Task 8 — `cp.scan-e2e` (the north star, end-to-end)
- **Files:** `dispatch/driver.py` (`scan` wiring), CLI. Test: `tests/test_cp_scan_e2e.py`.
- **Interfaces — Produces:** `driver.scan(target, workdir) -> ScanResult{findings: list[Finding], ...}`.
- **Gate `G-CP-SCAN-E2E`:** FIRE — `scan(docling@v2.48.3)` returns a `reachable_dangerous_sink` Finding. SILENT — `scan(docling@v2.48.4)` returns none. **No per-repo hand-code** (grep the diff: no `docling`/version literals in `dispatch/`/`verdict/`). Two forms: a no-db form over captured CPG (default gate) and a `neo4j`+Joern e2e form (marked, run in acceptance). Falsify: any docling-specific branch → the no-hand-code assert goes RED.
- **depends_on:** [cp.verdict-driver] · **may_edit:** ["dispatch/", "cli.py"]

### Breadth fan-out (only after Task 8 green — replicate the template)

#### Task 9 — `cp.inventory-full` (L0 generalize)
- **Files:** `dispatch/inventory.py` (extend). Test: `tests/test_cp_inventory_full.py`.
- **Gate `G-CP-INVENTORY-FULL` (no-db, on `fixtures/diverse_polyrepo/`):** FIRE — discovers exactly the fixture's languages + services (compose/k8s/roots) + deps per `expected_inventory.json`. SILENT (no phantoms) — asserts the discovered set == expected set (no extra service/lang/dep). Falsify: add a hard-coded service → the set-equality assert goes RED.
- **depends_on:** [cp.scan-e2e] · **may_edit:** ["dispatch/"]

#### Task 10 — `cp.dispatch-full` (L1 generalize, multi-service fan-out)
- **Files:** `dispatch/router.py` (extend). Test: `tests/test_cp_dispatch_full.py`.
- **Gate `G-CP-DISPATCH-FULL` (no-db):** FIRE — on the diverse inventory, the plan routes each service to the correct frontend (Python→joern/py, Go→joern/go, …) and the right dep/IaC collectors. SILENT — a substrate absent from the fixture gets **no** task. Falsify: route all services to one frontend → the per-service-correctness assert goes RED.
- **depends_on:** [cp.scan-e2e] · **may_edit:** ["dispatch/"]

#### Task 11 — `cp.degrade-graceful`
- **Files:** `dispatch/inventory.py` + `driver.py` (indeterminate path). Test: `tests/test_cp_degrade_graceful.py`.
- **Gate `G-CP-DEGRADE` (no-db, on `fixtures/unsupported_lang/`):** FIRE — a service in a frontend-less language yields a labeled `Observation`/`indeterminate` fact (not dropped). SILENT — it does **not** crash and does **not** emit a phantom `CpgMethod` for the unsupported service. Falsify: drop the unsupported service silently → the "labeled, not dropped" assert goes RED.
- **depends_on:** [cp.scan-e2e] · **may_edit:** ["dispatch/"]

#### Task 12 — `cp.invariants-anyrepo`
- **Files:** `tests/test_cp_invariants_anyrepo.py` asserts over a `driver.scan` result on a **run-time** repo arg (`SENTRY_ACCEPT_REPO` env / `--repo`). Unit code: `driver` invariant self-checks.
- **Gate `G-CP-INVARIANTS`:** on any repo given at run time — every emitted node/edge is schema-conformant, `scan_id`-partitioned, provenance-labeled; the scan terminates; nothing unmapped is dropped (each becomes `indeterminate`/`Observation`). No ground-truth assertion. FIRE/SILENT polarity: run on `fixtures/diverse_polyrepo` (must satisfy all invariants) vs a deliberately-malformed emitter fixture (must be caught → RED on violation). Falsify: emit one unpartitioned node → the partition invariant goes RED.
- **depends_on:** [cp.scan-e2e] · **may_edit:** ["dispatch/"]

#### Task 13 — `cp.acceptance` (live ingestion + robustness loop → review package)
- **Files:** `tests/test_cp_acceptance.py` (aggregation gate); robustness postmortems to `docs/robustness/<date>-<failure-mode>.md`. No new unit code (aggregation + loop only).
- **The real "working" bar (Doc 23 §6.2, LOCKED):** the owner hands a repo at run time; `sentry scan <owner-repo>` triggers the whole pipeline end-to-end and **extracts something** (≥1 Finding, or a well-formed fully-labeled graph with no crash / no silent drop on a clean repo).
- **Robustness loop:** any failure during the ingestion is closed *in the run* by `harness/gap_fix_loop.py` (FIXER↔MANAGER + shared ledger, human reviews diff before commit). Each closed failure: (a) a **generalizing** fix (never per-repo hand-code), (b) a **both-polarity gate** for the failure mode (human-registered), (c) a postmortem doc. A fix that only makes the owner repo pass with no generalizing gate is rejected by the MANAGER.
- **Gate `G-CP-ACCEPTANCE`:** all 12 prior gates green **and** the live owner-repo ingestion meets the working bar **and** every failure surfaced during it is closed (generalized + gated + documented). Assembles the review package (gate outputs + scan result + any robustness docs) and STOPS for human batch approval — never marks approved.
- **depends_on:** [all 1–12] · **may_edit:** [] (aggregation + robustness docs)

---

## Self-Review (against Doc 23)

- **Spec coverage:** Doc 23 §5.1 depth → Tasks 6,8. §5.2 breadth → Tasks 9,10. §5.3 invariants → Tasks 11,12. §5.4 Seam A → Tasks 4,7; Seam B → Task 5. §6 sequence → Tasks 1–13. §6.1 cadence → Task 13 + Global Constraints. All covered.
- **Placeholder scan:** no TBD/TODO; every gate has an explicit FIRE + SILENT + falsification hook.
- **Type consistency:** `ScanContext`, `Inventory`, `DispatchPlan`/`CollectorTask`, `GraphHandle`, `ScanResult`, `Finding` used consistently; `route` consumes `Inventory`, `collect_and_correlate` consumes `DispatchPlan`, `run_verdicts` consumes the graph — chain matches.
- **Open item for authoring:** capture `fixtures/docling_cpg/*.graphson.json` via real `joern-parse/joern-export` on the two tags (mirrors the pyyaml_gold capture); if Joern capture is not runnable this session, mark Tasks 6/8's captured-CPG gate `blocked` with the reason (never fake it) and keep the `neo4j`+Joern e2e form as the proof.
