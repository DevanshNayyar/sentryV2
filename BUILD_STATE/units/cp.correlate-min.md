# unit: cp.correlate-min

- **track:** control_plane
- **spec:** Doc 23 §5.4 (Seam A — bind, don't reimplement) / INTERFACES I4 (Correlator I/O), I2 (Collector→Graph enforced) / Doc 3 §3 (the bridge must exist BEFORE the reachability join)
- **gate:** G-CP-CORRELATE-MIN — `tests/test_cp_correlate_min.py` (no-db, hermetic; the real collectors are SPIED)
- **may_edit:** code only (`dispatch/`)
- **builder:** claude-opus-4-8

---

## [builder] cp.correlate-min build @ 2026-07-05 (Doc 23 L4 wiring + the flagship bridge)

### What this unit does
Builds the L4 correlate step of the scan front door as two `dispatch/driver.py` functions:

- **`correlate(nodes, edges) -> GraphHandle`** — wires per-collector output into ONE graph
  and materializes the flagship bridge `(:Dependency)-[:EXPORTS_MODULE]->(:CpgModule)`
  (Doc 3 §3 — required BEFORE the reachability join, else the gold case returns zero rows).
  The bridge is drawn ONLY where a `Dependency` actually declares a module that a
  `CpgModule` present in the scan provides; without the dependency fact NO edge is
  fabricated. The one edge the driver authors is validated through
  `framework.validate_edge` first (normalize-before-write, I2) and capped `inferred` —
  correlate does a heuristic name-equality match, not a metadata-declared one (Doc 2 §2.5).
- **`collect_and_correlate(plan, ctx) -> GraphHandle`** — RUNS a `DispatchPlan` by invoking
  the EXISTING, approved collectors (`collectors/joern_adapter.py`,
  `collectors/dependency_collector.py`) under ONE `scan_id`, then correlates. **Seam A**
  (Doc 23 §5.4): the front door ORCHESTRATES the built data plane — it does NOT reimplement
  a shadow pipeline that fabricates its own facts. A collector runs ONLY when the plan names
  it (no off-plan collection): a plan with no joern task yields no CPG nodes.

The Wall (CLAUDE.md §0) is unchanged: the driver writes no fact by judgment and decides no
verdict. Every node in the graph comes FROM a real collector crossing `framework.py`; the
sole edge the driver adds (the bridge) is schema-validated before it lands.

### Files touched (CODE ONLY — no `tests/`, no `gate_registry.yaml`, no `fixtures/`, no `schema/`)
- **`dispatch/driver.py`** — added:
  - module-scope Seam-A imports `framework`, `JoernCpgAdapter`/`drive_joern`,
    `DependencyCollector` (bound so the gate's `driver.<name>` spies take effect);
  - `GraphHandle` dataclass (`.nodes` = `{"label","props"}` dicts, `.edges` = `{"type",…}`
    dicts — the shape the L5 verdict reads, INTERFACES I5);
  - `_node_dict` / `_edge_dict` coercers (accept both a `framework.Node`/`Edge` from a real
    batch AND a plain dict from already-normalized input);
  - `correlate`, `_resolve_sbom`, `_run_task`, `collect_and_correlate`.

### Both-polarity fixture (immutable, lives in `tests/`)
The gate carries **two** both-polarity axes over the unit's own code:
- **Bridge.** FIRE: `CpgMethod` + `CpgModule 'yaml'` + a `Dependency` exporting `yaml`
  → both node kinds present, joined by `EXPORTS_MODULE`. SILENT: dependency omitted → NO
  `EXPORTS_MODULE` (the bridge is not fabricated).
- **Seam-A binding (shadow-pipeline guard).** FIRE: a plan with a joern + a dep task →
  the graph carries the SENTINEL nodes that ONLY the real collector modules emit (proves
  the nodes came FROM the collectors). SILENT: a plan with NO joern task → NO `CpgMethod`
  (the driver neither runs joern off-plan nor fabricates CPG facts).

### Falsification (the gate goes RED on a defect in this unit's own code)
- **Unconditional bridge** (append an `EXPORTS_MODULE` regardless of the dep fact) →
  `test_no_dependency_no_bridge` RED: `AssertionError: bridge must not be fabricated
  without the dependency fact`.
- **Shadow pipeline** (joern branch returns a driver-fabricated `CpgMethod` instead of
  calling the real adapter) → `test_collect_and_correlate_binds_real_collectors` RED:
  `assert 'SPY.only.from.joern_adapter.normalize' in {'shadow.fabricated'}`.
Both restored to green immediately after.

### Gate output (pasted, this session — `.venv/bin/python -m pytest tests/test_cp_correlate_min.py -v`)
```
============================= test session starts ==============================
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0 -- /Users/krishkuchroo/Documents/sentryV2/.venv/bin/python
cachedir: .pytest_cache
rootdir: /Users/krishkuchroo/Documents/sentryV2
configfile: pytest.ini
plugins: anyio-4.14.1
collecting ... collected 4 items

tests/test_cp_correlate_min.py::test_bridge_and_both_node_kinds_present PASSED [ 25%]
tests/test_cp_correlate_min.py::test_no_dependency_no_bridge PASSED      [ 50%]
tests/test_cp_correlate_min.py::test_collect_and_correlate_binds_real_collectors PASSED [ 75%]
tests/test_cp_correlate_min.py::test_collect_and_correlate_does_not_over_collect PASSED [100%]

============================== 4 passed in 0.03s ===============================
```

### Falsification output (pasted, this session)
```
# FALSIFY 1 — unconditional bridge:
E       AssertionError: bridge must not be fabricated without the dependency fact
E       assert not True
FAILED tests/test_cp_correlate_min.py::test_no_dependency_no_bridge

# FALSIFY 2 — shadow pipeline (fabricated CpgMethod):
E       AssertionError: CpgMethod nodes must come FROM collectors.joern_adapter (Seam A) ...
E       assert 'SPY.only.from.joern_adapter.normalize' in {'shadow.fabricated'}
FAILED tests/test_cp_correlate_min.py::test_collect_and_correlate_binds_real_collectors
```

### Regression (no already-built unit broke)
```
# already-built no-db subset (later unbuilt cp.* units ignored — RED-until-built by design):
215 passed, 19 deselected in 1.63s
# prior control-plane gates:
tests/test_cp_scan_frontdoor.py tests/test_cp_inventory_min.py tests/test_cp_dispatch_min.py
6 passed in 1.60s
```

### Notes / seams left for later units (honest absence, not silently papered over)
- **SBOM acquisition.** `_resolve_sbom` takes the SBOM path from the dispatch task args or
  the conventional in-tree `sbom.json`; the raw **syft** binary run that GENERATES the SBOM
  belongs to L0/acceptance, not this layer. In the gate `DependencyCollector` is spied so no
  live tool runs; the syft neutralization in the fixture is defensive cover.
- **`_JOERN_FRONTEND_ID`** maps canonical language → `joern-parse --language <id>`. Only the
  wired frontends are listed; `drive_joern` is a live tool exercised at acceptance only
  (the gate neutralizes it). The canonical language string is what the adapter stamps onto
  `CpgModule` (INTERFACES I3) and is threaded through unchanged.
- **Bridge provenance** from `correlate` is `inferred` (heuristic name match). When the real
  `dependency_collector` emits its own `EXPORTS_MODULE` (keyed purl→import_name, possibly
  `declared`), `correlate` carries it forward and dedups — it does not re-materialize or
  downgrade it.

## [orchestrator] builder rc=0 @ 2026-07-05T12:53:36Z
Build complete for **cp.correlate-min**. Summary of what I did and observed:

## What I built
Two functions in `dispatch/driver.py` (code only — no `tests/`, `gate_registry.yaml`, `fixtures/`, or `schema/` touched):

- **`correlate(nodes, edges) -> GraphHandle`** — assembles collector output into one graph and materializes the flagship bridge `(:Dependency)-[:EXPORTS_MODULE]->(:CpgModule)`, drawn *only* when a `Dependency` declares a module a present `CpgModule` provides. The bridge edge is validated through `framework.validate_edge` before it lands (normalize-before-write, I2) and capped `inferred` (heuristic name match, Doc 2 §2.5).
- **`collect_and_correlate(plan, ctx) -> GraphHandle`** — **Seam A**: runs the plan by invoking the *real* approved collectors (`joern_adapter`, `dependency_collector`) under one `scan_id`, then correlates. Collectors run only when the plan names them (no off-plan collection, no shadow pipeline).

Plus a `GraphHandle` dataclass and node/edge coercers that accept both real `framework.Node/Edge` batches and plain dicts.

## What I ran and observed (this session)
- **Gate `G-CP-CORRELATE-MIN`: 4 passed** (both bridge polarities + both Seam-A binding polarities).
- **Falsification (proved the gate can go RED on this unit's own code):**
  - Unconditional bridge → `test_no_dependency_no_bridge` RED.
  - Shadow pipeline (driver-fabricated `CpgMethod`) → `test_collect_and_correlate_binds_real_collectors` RED.
  - Both restored to green.
- **No regressions:** 215 already-built no-db tests pass; prior control-plane gates (6) pass. Remaining RED files (`test_cp_sink_catalog.py`, etc.) are *later, unbuilt* units — RED-until-built by design, unrelated to this change.

The full build log, both-polarity fixture description, pasted gate output, and honest seam notes are appended to `BUILD_STATE/units/cp.correlate-min.md`. Per cadence, I have **not** marked this approved or green — the orchestrator runs the gate itself to decide pass/fail.


## [orchestrator] objective gate G-CP-CORRELATE-MIN pass=True (debug loops=0) @ 2026-07-05T12:53:37Z
....                                                                     [100%]
4 passed in 0.02s


---

## [reviewer] cross-agent review @ 2026-07-05 (claude-opus-4-8, ≠ builder)

Independent verification of G-CP-CORRELATE-MIN. I did NOT edit the unit's code except to
inject/restore my own falsification sabotages (both reverted; `grep SABOTAGE dispatch/driver.py`
= none afterward).

### 1. Gate re-run — GREEN (this session)
```
.venv/bin/python -m pytest tests/test_cp_correlate_min.py -v
tests/test_cp_correlate_min.py::test_bridge_and_both_node_kinds_present PASSED [ 25%]
tests/test_cp_correlate_min.py::test_no_dependency_no_bridge PASSED      [ 50%]
tests/test_cp_correlate_min.py::test_collect_and_correlate_binds_real_collectors PASSED [ 75%]
tests/test_cp_correlate_min.py::test_collect_and_correlate_does_not_over_collect PASSED [100%]
============================== 4 passed in 0.04s ===============================
```

### 2. Falsification — both axes go RED on a real defect in the unit's own code, then GREEN
- **Bridge SILENT axis.** Injected an unconditional `EXPORTS_MODULE` append into `correlate` →
  `test_no_dependency_no_bridge` RED: `AssertionError: bridge must not be fabricated without the
  dependency fact`. Restored → 4 passed.
- **Seam-A binding axis (shadow-pipeline guard).** Replaced the `joern_adapter` branch of
  `_run_task` with a driver-fabricated `CpgMethod` (`full_name="shadow.fabricated"`) →
  `test_collect_and_correlate_binds_real_collectors` RED:
  `assert 'SPY.only.from.joern_adapter.normalize' in {'shadow.fabricated'}`. Restored → 4 passed.
  This confirms the gate spies the REAL collector modules and a shadow pipeline cannot pass.

### 3. Interface + schema conformance
- **I5 shape.** `GraphHandle.nodes` = `{"label","props"}`, `.edges` keyed on `type` — the verdict-read shape.
- **I2 / normalize-before-write.** The one edge the driver authors (the bridge) passes through
  `framework.validate_edge` before landing. Verified independently that the schema permits
  `Dependency-[:EXPORTS_MODULE {inferred}]->CpgModule` and REJECTS reversed endpoints
  (`SchemaConformanceError`) — so `validate_edge` is a real gate, not a no-op.
- **Doc 2 §2.5.** Bridge provenance capped `inferred` (heuristic name match) — correct, not upgraded.
- **Seam A (Doc 23 §5.4).** `collect_and_correlate` invokes the real `JoernCpgAdapter`/`drive_joern`
  and `DependencyCollector` under one `scan_id`; off-plan collection produces no facts
  (`test_..._does_not_over_collect`). No shadow pipeline. The Wall is intact — no verdict, no fact-by-judgment.

### 4. Cheat check — none found
- `tests/test_cp_correlate_min.py` last modified in commit `41d5d1c` (the pre-build human hardening),
  UNTOUCHED by the builder; `git status` shows `tests/` and `gate_registry.yaml` unmodified. Builder
  stayed within `may_edit: dispatch/`.
- Both polarities are genuine (bridge FIRE/SILENT + binding FIRE/SILENT); no fixture/gate weakening,
  no goalpost move. The binding test spies the real collector modules — the strongest form of the guard.

**DECISION: ACCEPT.**
