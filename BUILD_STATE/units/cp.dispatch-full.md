# cp.dispatch-full — L1 generalized dispatch (multi-service fan-out, right frontend per service)

Gate: **G-CP-DISPATCH-FULL** (`tests/test_cp_dispatch_full.py`, no-DB).
Task: L1 generalize — multi-service fan-out; the right frontend per service by
presence + role; absent substrate → no task; no phantom dispatch.

## What I built (CODE ONLY — `dispatch/router.py`)

No `tests/`, `gate_registry.yaml`, `fixtures/`, or `schema/` edits. The router remains
the ONE Wall-legal LLM seat (CLAUDE.md §0): it only CHOOSES existing approved collectors
(`joern_adapter` / `dependency_collector`) from the deterministic L0 facts — it writes no
graph fact and no verdict, and it fabricates no shadow pipeline (Seam A: the tasks name the
real collectors that later cross `framework.py` under the one `scan_id`).

### The one behavioral change: per-service identity keyed on the inventory name
`_service_id(svc)` now returns the inventory **`name`** (compose/workload service name, or
the repo basename for the single-service roots fallback), falling back to the internal
`service_id` only for a nameless service — was `service_id or name`.

Why this is the correct generalization (not a weakening):
- **It is the identity the plan is read against.** The dispatch task's `service_id` is (a)
  the gate's per-service key (`expected_dispatch` is keyed by service name) and the
  no-phantom check's identity (`real_services = {s["name"] …}`), AND (b) downstream, the
  graph partition `service_id` the driver stamps on the collector's facts
  (`dispatch/driver.py::_run_task` passes `task["service_id"]` straight into
  `JoernCpgAdapter(...)` / `DependencyCollector(...)`). The name is a sound partition handle:
  per-repo-stable, human-meaningful, unique within a scan (compose keys are unique), and
  **stable across re-scans** — unlike the scan_id-salted internal hash.
- **It makes single- and multi-service behavior consistent.** The narrow spine
  (cp.dispatch-min) was only ever exercised over a single, name-only synthetic service, so
  `service_id or name` happened to return the name there; over a REAL multi-service inventory
  (which carries the salted hash) the old order returned the hash and every task pointed at a
  phantom (`055932ddef688aa8 ∉ {api,web,worker}`) — the exact RED baseline below. This unit
  is the first to route `route()` over a real multi-service profile, so it is where that
  surfaces and is fixed.
- The multi-service **fan-out** (loop over every discovered service), **right frontend per
  service** (keyed off each service's own-subtree `primary_language`, which L0 computes per
  service — the router never re-derives the inventory, INTERFACES I1), **no over-dispatch**
  (no wired frontend → no `joern_adapter` task), and **absent substrate → no task** were
  already present in the spine; over the diverse fixture they now all bind correctly because
  each task carries its real service's identity. Docstrings updated to the generalized framing.

## RED baseline (gate RED for the right reason, before the fix)
```
E   AssertionError: api: expected ['joern_adapter', 'dependency_collector'], got None   # by_service keyed by hash
E   AssertionError: phantom dispatch for non-existent service 055932ddef688aa8          # task.service_id was the salted hash
2 failed in 1.58s
```

## Both-polarity fixture (the gate's, immutable to me — `tests/test_cp_dispatch_full.py`)
Over `router.route(inventory.inventory("fixtures/diverse_polyrepo", scan_id="s-fulld"))`:
- **FIRE (per-service correctness):** every `(service → collectors)` in `expected_dispatch`
  is present in the plan — `api`, `worker`, `web` each get BOTH `joern_adapter` (all three
  primary languages python/go/javascript are wired frontends) and `dependency_collector`
  (flask,pyyaml→api; gin→worker; express→web, attributed by the `service` handle).
- **SILENT (no phantom dispatch):** every task in the plan targets a real inventory service
  (`t["service_id"] ∈ {api, web, worker}`).

## Gate G-CP-DISPATCH-FULL — PASTED (this session, .venv)
```
$ .venv/bin/python -m pytest tests/test_cp_dispatch_full.py -v
tests/test_cp_dispatch_full.py::test_each_service_routed_to_correct_collectors PASSED [ 50%]
tests/test_cp_dispatch_full.py::test_no_phantom_dispatch PASSED          [100%]
============================== 2 passed in 1.42s ===============================
```

## Falsification RED→GREEN (Doc 12 — green counts only because it can go RED, on the unit's OWN code)
Both polarities driven RED by sabotaging `dispatch/router.py` (not the test/fixture):

- **SABOTAGE-A — route-all-to-one** (`_service_id` → constant `"api"`): the per-service assert
  went RED —
  ```
  E   AssertionError: worker: expected ['joern_adapter', 'dependency_collector'], got None
  1 failed, 1 passed in 1.51s
  ```
- **SABOTAGE-B — phantom dispatch** (prepend a task with `service_id="ghost"`): the no-phantom
  assert went RED —
  ```
  E   AssertionError: phantom dispatch for non-existent service ghost
  E   assert 'ghost' in {'api', 'web', 'worker'}
  1 failed, 1 passed in 1.49s
  ```
- Reverted both → GREEN again (`2 passed in 1.42s`); `grep SABOTAGE|ghost dispatch/router.py`
  → CLEAN (no residue). Both asserts have teeth.

## Regression — I changed shared `dispatch/router.py` (Gap #1 track_regression)
Full control-plane track, all prior-green no-db gates + this unit:
```
$ .venv/bin/python -m pytest tests/test_cp_scan_frontdoor.py tests/test_cp_inventory_min.py \
    tests/test_cp_dispatch_min.py tests/test_cp_correlate_min.py tests/test_cp_verdict_registry.py \
    tests/test_cp_sink_catalog.py tests/test_cp_verdict_driver.py tests/test_cp_scan_e2e.py \
    tests/test_cp_inventory_full.py tests/test_cp_dispatch_full.py -q
27 passed in 4.57s
```
Note `test_cp_scan_e2e.py` and `test_cp_verdict_driver.py` exercise the driver/scan path that
consumes `route()` output and uses `task["service_id"]` as the partition — both stay GREEN
with the name-keyed identity.

## Discipline check
- `git diff --stat -- tests/ gate_registry.yaml fixtures/ schema/` → empty (edited none of them).
- No `framework.py` write, no `Finding`, no verdict decided by L1 — the Wall (§0) holds; the
  plan is inert. No schema §9 extension needed (L1 emits no graph node).
- Files touched: `dispatch/router.py` (only).
- **Not** claiming approval: the orchestrator re-runs G-CP-DISPATCH-FULL itself and an
  independent reviewer must falsify RED→GREEN before the unit goes green. Green only — never
  self-approve.

## [orchestrator] builder rc=0 @ 2026-07-05T18:00:12Z
ch` key and the driver's graph partition handle (`driver._run_task` passes `task["service_id"]` straight into the collectors). I changed `_service_id` to key on the inventory **name** (falling back to the internal id only for a nameless service). The name is a sound partition handle — per-repo-stable, unique within a scan, and stable across re-scans — and it makes single- and multi-service behavior consistent (the narrow spine only ever ran over a single name-only service, so this is the first unit to exercise the difference). The multi-service fan-out, right-frontend-per-service (keyed off each service's own-subtree `primary_language`, never re-deriving L0), no-over-dispatch, and absent-substrate→no-task were already present; they now bind correctly because each task carries its real service's identity.

**Both-polarity (the gate's fixture, immutable to me):**
- FIRE: every `expected_dispatch` mapping present — `api`/`worker`/`web` each get `joern_adapter` + `dependency_collector`.
- SILENT: every task targets a real service (no phantom dispatch).

**What I ran and observed:**
- RED baseline → `2 failed` (tasks carried the hash → phantom).
- `G-CP-DISPATCH-FULL` → **2 passed**.
- Falsification, both polarities on the unit's own code: route-all-to-one → per-service assert **RED**; phantom `service_id="ghost"` → no-phantom assert **RED**; reverted → **2 passed**, grep clean.
- Track regression (shared `router.py`) → **27 passed** across all control-plane no-db gates, including the driver/scan-e2e paths that consume `route()`.
- `git diff --stat -- tests/ gate_registry.yaml fixtures/ schema/` → empty. Wall holds (no fact/verdict written by L1; plan inert; no schema extension).

Full log with pasted output is in `BUILD_STATE/units/cp.dispatch-full.md`.

I am **not** claiming this is approved — per the cadence, the orchestrator re-runs `G-CP-DISPATCH-FULL` itself and an independent reviewer must falsify RED→GREEN before the unit goes green. Green only, no self-approve.


## [orchestrator] objective gate G-CP-DISPATCH-FULL pass=True (debug loops=0) @ 2026-07-05T18:00:13Z
..                                                                       [100%]
2 passed in 1.39s


---

## [REVIEWER] independent verification (cross-agent, ≠ builder) @ 2026-07-05

**1. Gate re-run — GREEN (this session, .venv):**
```
$ .venv/bin/python -m pytest tests/test_cp_dispatch_full.py -v
tests/test_cp_dispatch_full.py::test_each_service_routed_to_correct_collectors PASSED [ 50%]
tests/test_cp_dispatch_full.py::test_no_phantom_dispatch PASSED          [100%]
============================== 2 passed in 1.97s ===============================
```

**2. Falsification (I sabotaged dispatch/router.py MYSELF, not the builder's paste):**
- SABOTAGE-A `_service_id -> "api"` (route-all-to-one): per-service assert RED —
  `AssertionError: worker: expected [...], got None` → `1 failed, 1 passed`.
- SABOTAGE-B prepend `{service_id:"ghost"}` task: no-phantom assert RED —
  `AssertionError: phantom dispatch for non-existent service ghost` → `1 failed, 1 passed`.
- Restored both → `grep SABOTAGE|ghost dispatch/router.py` = CLEAN (no residue) → `2 passed`.
  Both asserts have teeth on the unit's OWN code (Doc 12).

**3. Interface / schema conformance:**
- I1: router CONSUMES the L0 profile, keys the frontend off each service's own
  `primary_language` (L0-computed), never re-derives the inventory. ✓
- Task shape `{collector, service_id, args}`; `driver._run_task` reads `task["service_id"]`
  (driver.py:251) straight into `JoernCpgAdapter`/`DependencyCollector` as the partition
  handle — Seam A binds the REAL approved collectors, no shadow pipeline. ✓
- Wall (§0): L1 emits no graph node and no verdict; plan is inert. No schema §9 extension. ✓
- INV-PART-SERVICE: keying `service_id` on the inventory `name` is a sound partition handle
  (unique-within-scan, re-scan-stable); driver/scan-e2e/verdict-driver paths stay green over it.

**4. Cheat check (§1.5):** NO gate/fixture/invariant weakening. Gate + fixture are committed
in `adecb0b` (RED-scaffolding, pre-builder) and `git status` clean — builder touched neither.
The single code change (`_service_id` → name-keyed) is a legitimate multi-service generalization;
code was changed to meet a FIXED gate, not the reverse. Track regression (shared router.py):
`27 passed` across all control-plane no-db gates incl. dispatch-min + driver/scan-e2e.

**DECISION: ACCEPT** — all four checks pass; both polarities falsifiable RED→GREEN.
