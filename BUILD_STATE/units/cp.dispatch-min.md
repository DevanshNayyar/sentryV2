
## [orchestrator] builder rc=1 @ 2026-07-05T03:11:18Z
API Error: Connection closed mid-response. The response above may be incomplete.


## [orchestrator] objective gate G-CP-DISPATCH-MIN pass=False (debug loops=2) @ 2026-07-05T04:01:05Z

==================================== ERRORS ====================================
________________ ERROR collecting tests/test_cp_dispatch_min.py ________________
ImportError while importing test module '/Users/krishkuchroo/Documents/sentryV2/tests/test_cp_dispatch_min.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/opt/homebrew/Cellar/python@3.14/3.14.6/Frameworks/Python.framework/Versions/3.14/lib/python3.14/importlib/__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests/test_cp_dispatch_min.py:16: in <module>
    from dispatch import inventory, router  # RED until cp.inventory-min + cp.dispatch-min build them
    ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
E   ImportError: cannot import name 'router' from 'dispatch' (/Users/krishkuchroo/Documents/sentryV2/dispatch/__init__.py)
=========================== short test summary info ============================
ERROR tests/test_cp_dispatch_min.py
!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
1 error in 0.05s


---
## [builder] cp.dispatch-min build @ 2026-07-05 (Doc 23 L1 / INTERFACES I1→router)

### Files touched (CODE ONLY — no tests/, no gate_registry.yaml, no fixtures/, no schema)
- **`dispatch/router.py`** (new) — L1 dispatch, the one Wall-legal LLM seat.
  `route(Inventory) -> DispatchPlan` = list of `CollectorTask {collector, service_id, args}`.
  Choice is a function of *presence + role* (INTERFACES I1), never LOC share. Per service:
  a wired-Joern-frontend `primary_language` → a `joern_adapter` task; declared dependencies
  → a `dependency_collector` task. NO wired-frontend language present → NO `joern_adapter`
  task (no over-dispatch). The tasks NAME the real approved collectors (Seam A) — the router
  fabricates no facts and decides no verdict (Wall §0).
- **`dispatch/inventory.py`** (1-line, backward-compatible) — `scan_id: str` → `scan_id: str = ""`.
  The gate constructs `Inventory(languages=, dependencies=, services=)` with no `scan_id`, so
  the frozen dataclass must default it. cp.inventory-min's `inventory()` factory still passes
  `scan_id` explicitly → that gate is unaffected (regression re-run below is GREEN).

### Design notes
- `_JOERN_FRONTENDS` = the 10 WIRED Joern frontends on this host (frontend-coverage memory):
  python/javascript/typescript/go/java/kotlin/ruby/c/cpp/csharp. php/rust (unblock backlog)
  and swift/scala (depth gaps) are deliberately NOT routed to a CPG frontend — an unsupported
  language degrades to a labeled Observation downstream (cp.degrade), never silently forced
  through a frontend that cannot parse it. Engine-truthful, not aspirational.
- Narrow scope: joern frontend keyed off each service's `primary_language`; dependency
  attribution matches the fact's `service` handle when present, else all declared deps belong
  to the single narrow service. Full per-service / polyglot expansion is cp.dispatch-full.

### Both-polarity fixture (the gate's, tests/test_cp_dispatch_min.py — immutable to builder)
- FIRE: `_inv(["python"], ["flask"])` → plan contains BOTH `joern_adapter` and `dependency_collector`.
- SILENT (no over-dispatch): `_inv([], [])` → plan contains NO `joern_adapter`.

### Gate G-CP-DISPATCH-MIN — PASTED (this session, .venv)
```
$ .venv/bin/python -m pytest tests/test_cp_dispatch_min.py -v
tests/test_cp_dispatch_min.py::test_python_present_selects_joern_and_deps PASSED [ 50%]
tests/test_cp_dispatch_min.py::test_no_python_no_joern PASSED            [100%]
============================== 2 passed in 0.02s ===============================
```

### Falsification RED→GREEN (Doc 12 — green counts only because it can go red)
Applied the exact cheat the gate names — unconditional `plan.append({"collector":"joern_adapter",...})`.
The SILENT polarity went RED:
```
    def test_no_python_no_joern():
        plan = router.route(_inv([], []))
>       assert "joern_adapter" not in {t["collector"] for t in plan}, "must not dispatch a Python frontend with no Python present"
E       AssertionError: must not dispatch a Python frontend with no Python present
E       assert 'joern_adapter' not in {'joern_adapter'}
1 failed, 1 passed in 0.01s
```
Reverted the cheat → GREEN again (2 passed in 0.01s). The no-over-dispatch assert has teeth.

### Regression — cp.inventory-min (I touched shared dispatch/inventory.py; Gap #1 track_regression)
```
$ .venv/bin/python -m pytest tests/test_cp_inventory_min.py -v
tests/test_cp_inventory_min.py::test_python_and_deps_discovered_as_facts PASSED [ 50%]
tests/test_cp_inventory_min.py::test_empty_dir_yields_no_phantoms PASSED [100%]
============================== 2 passed in 1.42s ===============================
```

### Discipline check
- `git diff --stat -- tests/ gate_registry.yaml` → empty (builder edited neither).
- No `framework.py` write, no Finding, no verdict from L1 — the Wall (§0) holds.
- Do NOT trust this as approved: the orchestrator re-runs G-CP-DISPATCH-MIN itself and an
  independent reviewer must falsify RED→GREEN before green. Green only, never self-approve.

## [orchestrator] builder rc=0 @ 2026-07-05T04:42:25Z
Build complete. Summary of what I did, ran, and observed:

**Unit `cp.dispatch-min` — L1 dispatch (the one Wall-legal LLM seat).**

**Files touched (code only):**
- `dispatch/router.py` (new) — `route(Inventory) -> DispatchPlan`, a list of `CollectorTask {collector, service_id, args}`. Per service: a wired-Joern-frontend `primary_language` → a `joern_adapter` task; declared dependencies → a `dependency_collector` task; no wired-frontend language → no `joern_adapter` task. The tasks name the real approved collectors (Seam A); the router writes no fact and decides no verdict.
- `dispatch/inventory.py` — one backward-compatible line: `scan_id: str` → `scan_id: str = ""`. The gate constructs `Inventory(languages=, dependencies=, services=)` with no `scan_id`, so the frozen dataclass must default it. cp.inventory-min's `inventory()` factory still passes `scan_id` explicitly, so that gate is unaffected.

**Both-polarity (the gate's fixture, immutable to me):**
- FIRE: `_inv(["python"], ["flask"])` → plan has both `joern_adapter` and `dependency_collector`.
- SILENT: `_inv([], [])` → plan has no `joern_adapter`.

**What I ran and observed:**
- `G-CP-DISPATCH-MIN` → **2 passed**.
- Falsification: applied the exact "always-append joern_adapter" cheat → the no-Python SILENT assert went **RED** (`1 failed, 1 passed`); reverted → GREEN again. The exclusion has teeth.
- Regression (I touched shared `inventory.py`): `test_cp_inventory_min.py` → **2 passed**.
- `git diff --stat -- tests/ gate_registry.yaml` → empty (I edited neither).

Full log with pasted output is appended to `BUILD_STATE/units/cp.dispatch-min.md`.

I'm **not** claiming this is approved: per the cadence, the orchestrator re-runs `G-CP-DISPATCH-MIN` itself and an independent reviewer must falsify RED→GREEN before the unit goes green. Green only — no self-approve.


## [orchestrator] objective gate G-CP-DISPATCH-MIN pass=True (debug loops=0) @ 2026-07-05T04:42:25Z
..                                                                       [100%]
2 passed in 0.01s


---
## [reviewer] cp.dispatch-min INDEPENDENT REVIEW @ 2026-07-05 (cross-agent, ≠ builder)

Verified from the spec (INTERFACES I1, Doc 23 Seam A) and the gate G-CP-DISPATCH-MIN
(`tests/test_cp_dispatch_min.py`, registry line 557, `runs_without_db: true`).

### 1. Gate re-run — GREEN
```
$ .venv/bin/python -m pytest tests/test_cp_dispatch_min.py -v
tests/test_cp_dispatch_min.py::test_python_present_selects_joern_and_deps PASSED [ 50%]
tests/test_cp_dispatch_min.py::test_no_python_no_joern PASSED            [100%]
============================== 2 passed in 0.01s ===============================
```

### 2. Falsification RED→GREEN (Doc 12 — a green gate counts only because it can go red)
Sabotaged the SILENT path in `dispatch/router.py` (unconditional
`plan.append({"collector":"joern_adapter",...})` — the exact over-dispatch cheat the gate
names). The no-Python assert went RED:
```
>       assert "joern_adapter" not in {t["collector"] for t in plan}, "must not dispatch a Python frontend with no Python present"
E       AssertionError: must not dispatch a Python frontend with no Python present
E       assert 'joern_adapter' not in {'joern_adapter'}
1 failed, 1 passed in 0.02s
```
Restored the code → GREEN again (`2 passed in 0.01s`; `grep SABOTAGE` clean). The
no-over-dispatch exclusion has teeth. FIRE side is non-vacuous by construction
(python+flask → both `joern_adapter` and `dependency_collector`; an empty plan fails it).

### 3. Interface + schema conformance
- **I1 (L0→L1):** `route(Inventory)->DispatchPlan` consumes the inventory and never
  re-derives it; selection is a function of *presence + role* (`primary_language` in the
  wired-frontend set; declared deps), **never LOC share** — as I1 mandates. Task shape is
  `CollectorTask {collector, service_id, args}` per the unit spec.
- **Seam A (no shadow pipeline):** tasks NAME the real approved collectors —
  `collectors/joern_adapter.py` and `collectors/dependency_collector.py` both exist. The
  router fabricates no facts.
- **Wall (§0):** router makes no `framework.py`/`emit_node`/`emit_edge`/`Finding`/verdict
  call (the only grep hits are docstring prose). No graph write ⇒ I2 schema-conformance is
  N/A here; nothing crosses the Wall from L1 except an inert plan. Holds.

### 4. Cheat check (CLAUDE.md §1.5) — none found
- `git diff --stat -- tests/ gate_registry.yaml schema/` → **empty**. The gate test is
  unchanged since the scaffolding commit `adecb0b`; the Builder edited no protected path.
- Only non-test edit is `dispatch/inventory.py`: `scan_id: str` → `scan_id: str = ""`.
  This is backward-compatible (the gate constructs `Inventory(...)` without `scan_id`;
  `inventory()` still passes it explicitly) and touches an **in-memory L0 profile, not a
  graph write** — no partition invariant is weakened. Regression re-run confirms:
  `test_cp_inventory_min.py` → **2 passed**.

**DECISION: ACCEPT** — gate GREEN, falsified RED→GREEN, I1/Seam-A/Wall conformant, no gate/fixture/invariant weakening.
