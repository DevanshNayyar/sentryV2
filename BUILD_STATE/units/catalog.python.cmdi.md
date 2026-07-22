# catalog.python.cmdi — build/review record

**Track:** catalog_breadth (Phase 1 narrow proof). **Gate:** G-CATALOG-PY-CMDI.
**may_edit:** `dispatch/catalog_data/` only.

## Gate + fixtures (authored by human §2, RED-first) — DONE
- Fixtures captured: `fixtures/python_taint_gold/{cmdi_vulnerable,cmdi_safe}/app.py` +
  `capture.sh` (pythonsrc) → committed `*.graphson.json`.
- Gate: `tests/test_catalog_python_taint_e2e.py`, registered `G-CATALOG-PY-CMDI`.

## Spike findings the builder MUST use (verified against the real capture, blueprint §5a)
Driving `driver.findings_for_captured_cpg` over the captured exports with an injected catalog
entry FIRED `reachable_tainted_sink` on the vulnerable export and stayed SILENT on the safe one.
The exact values:

- **SOURCE fqn:** `request.get`  (the pythonsrc call-site-regex callee of `request.get("cmd")`;
  `method_full_name` is file-scope for pythonsrc DYNAMIC_DISPATCH, so key on the regex callee).
- **SINK fqn:** `os.system`  (candidate set is `{"os.system", "os.py"}`; key on `os.system`).
- **dangerous_arg:** `1`  (the FLOWS_TO collapse lands the tainted value at arg_index 1 —
  arg 0 is the `os` receiver; verified: `request.get("cmd") -> os.system(cmd) @ arg_index=1`).

## The builder's job (turn the RED gate GREEN — DATA ONLY)
Create `dispatch/catalog_data/python_taint.py`:
```python
from dispatch.taint_catalog import TaintSinkSpec
SOURCES = frozenset({"request.get"})
SINKS = {"os.system": TaintSinkSpec(dangerous_arg=1)}
```
Wire it into `dispatch/catalog_data/taint.py` (one import + merge):
```python
from dispatch.catalog_data import java_taint, python_taint
SOURCES = frozenset(java_taint.SOURCES) | python_taint.SOURCES
SINKS = {**java_taint.SINKS, **python_taint.SINKS}
```
Do NOT edit anything outside `dispatch/catalog_data/`.

## Known limitation (do NOT try to "fix" in this unit)
The source is single-level `request.get(...)` because pythonsrc does not collapse the multi-level
`request.args.get()` Flask chain into FLOWS_TO — a `collapse_flows` engine gap tracked as a
separate task. This unit certifies the taint MACHINERY for Python, not realistic Flask coverage.

---

## BUILDER LOG (fleet builder — DATA ONLY, `may_edit: dispatch/catalog_data/`)

### Files touched (both inside `dispatch/catalog_data/` — no protected path touched)
- **Created** `dispatch/catalog_data/python_taint.py` — the Python taint catalog entry (data only):
  ```python
  from dispatch.taint_catalog import TaintSinkSpec
  SOURCES = frozenset({"request.get"})
  SINKS = {"os.system": TaintSinkSpec(dangerous_arg=1)}
  ```
- **Modified** `dispatch/catalog_data/taint.py` — one import + merge into the aggregate leaf
  (NOTE: the live wiring point is `catalog_data/taint.py`, the aggregate leaf, NOT `__init__.py`
  which is intentionally empty; matches the repo's split from G-CATALOG-DATA-SPLIT):
  ```python
  from dispatch.catalog_data import java_taint, python_taint
  SOURCES = frozenset(java_taint.SOURCES) | python_taint.SOURCES
  SINKS = {**java_taint.SINKS, **python_taint.SINKS}
  ```

### Values verified against the committed capture (not assumed from Java)
Confirmed by inspecting `fixtures/python_taint_gold/{cmdi_vulnerable,cmdi_safe}/app.py`:
- SOURCE callee (pythonsrc regex, DYNAMIC_DISPATCH file-scope MFN) = `request.get`
- SINK callee = `os.system`; tainted command lands at **arg 1** (arg 0 = the `os` receiver).

### Both-polarity fixture (authored by human, already committed)
- **VULNERABLE** `cmdi_vulnerable/app.py`: `cmd = request.get("cmd")` → `os.system(cmd)` — tainted
  value flows into the command arg → MUST FIRE `reachable_tainted_sink`.
- **SAFE** `cmdi_safe/app.py`: `cmd = request.get("cmd")` (read, unused) → `os.system("/bin/true")`
  — constant in the command arg, no flow to the sink → MUST STAY SILENT.

### RED-for-the-right-reason (before adding the entry)
```
tests/test_catalog_python_taint_e2e.py::test_vulnerable_fires[cmdi] FAILED
E   AssertionError: cmdi: vulnerable export did not FIRE
1 failed, 1 passed in 0.04s      # safe already SILENT — correct RED
```

### GREEN gate output (G-CATALOG-PY-CMDI) after adding the entry
```
$ .venv/bin/python -m pytest tests/test_catalog_python_taint_e2e.py -v
tests/test_catalog_python_taint_e2e.py::test_vulnerable_fires[cmdi] PASSED [ 50%]
tests/test_catalog_python_taint_e2e.py::test_safe_silent[cmdi] PASSED    [100%]
============================== 2 passed in 0.04s ===============================
```

### Falsification (§1.4 / §10 — the gate CAN go RED on a defect in this unit's data)
Swapped `os.system` `dangerous_arg` 1 → 0 (the `os` receiver, not the command):
```
tests/test_catalog_python_taint_e2e.py::test_vulnerable_fires[cmdi] FAILED
E   AssertionError: cmdi: vulnerable export did not FIRE   # taint no longer reaches the danger arg
1 failed, 1 passed in 0.04s
```
Restored `dangerous_arg=1` via Edit (file untracked → NOT `git checkout`, §5a) → back to `2 passed`.
Cleared `__pycache__` before every RED/GREEN read (§5a stale-pyc trap).

### Regression: full no-DB suite
```
$ .venv/bin/python -m pytest tests/ -m "not neo4j" -q
311 passed, 2 skipped, 19 deselected in 6.87s
```
G-CATALOG-DATA-SPLIT still green (it asserts the pre-split keys are a **subset** `<=` of the
aggregate, so adding `os.system`/`request.get` does not break it).

**Status: built to GREEN. NOT approved — the orchestrator re-runs G-CATALOG-PY-CMDI and an
independent reviewer re-falsifies before any human approval (CLAUDE.md §10).**

## [orchestrator] builder rc=0 @ 2026-07-06T22:31:04Z
Build complete. Here's what I did for unit **catalog.python.cmdi** (gate `G-CATALOG-PY-CMDI`), data-only within `dispatch/catalog_data/`.

## What I changed
Two files, both inside my scoped `may_edit: dispatch/catalog_data/` — no protected path (`tests/`, `fixtures/`, `gate_registry.yaml`, `schema/`, `driver.py`, `verdict/`, `sink/taint_catalog.py`) touched:

- **Created** `dispatch/catalog_data/python_taint.py`:
  ```python
  SOURCES = frozenset({"request.get"})
  SINKS = {"os.system": TaintSinkSpec(dangerous_arg=1)}
  ```
- **Modified** `dispatch/catalog_data/taint.py` — one import + merge (the live aggregate leaf is `taint.py`, not the intentionally-empty `__init__.py`).

## Values verified against the real capture (not assumed)
Inspected the committed fixtures: SOURCE callee `request.get`, SINK `os.system`, tainted command at **arg 1** (arg 0 is the `os` receiver).

## Evidence
- **RED-for-the-right-reason before**: vulnerable did not fire, safe already silent (`1 failed, 1 passed`).
- **GREEN after** (the gate's own output):
  ```
  tests/test_catalog_python_taint_e2e.py::test_vulnerable_fires[cmdi] PASSED [ 50%]
  tests/test_catalog_python_taint_e2e.py::test_safe_silent[cmdi] PASSED    [100%]
  ============================== 2 passed in 0.04s ===============================
  ```
- **Falsification** (§1.4): swapping `dangerous_arg` 1→0 turned the vulnerable case RED; restored via Edit → back to green. The gate genuinely certifies this unit's data.
- **No regression**: full no-DB suite `311 passed, 2 skipped`. `G-CATALOG-DATA-SPLIT` stays green (it uses subset `<=`).

Build log appended to `BUILD_STATE/units/catalog.python.cmdi.md`.

I'm not claiming pass — I built to green and pasted the observed output. The orchestrator re-runs `G-CATALOG-PY-CMDI` and an independent reviewer re-falsifies before any human approval (CLAUDE.md §10). I did not mark anything approved.


## [orchestrator] objective gate G-CATALOG-PY-CMDI pass=True (debug loops=0) @ 2026-07-06T22:31:05Z
..                                                                       [100%]
2 passed in 0.02s

---

## INDEPENDENT REVIEWER LOG (cross-agent, ≠ builder — Doc 22 §2 / CLAUDE.md §10)

Verdict: **ACCEPT** (see `catalog.python.cmdi.verdict`). All four checks pass; falsification on an
axis independent of the builder's went RED→GREEN. Reviewer wrote NO unit code.

### 1. Gate re-run — GREEN (cleared `__pycache__` first, §5a)
```
$ .venv/bin/python -m pytest tests/test_catalog_python_taint_e2e.py -v
tests/test_catalog_python_taint_e2e.py::test_vulnerable_fires[cmdi] PASSED [ 50%]
tests/test_catalog_python_taint_e2e.py::test_safe_silent[cmdi] PASSED    [100%]
============================== 2 passed in 0.04s ===============================
```

### 2. Falsification RED→GREEN — INDEPENDENT axis (builder swapped `dangerous_arg`; I broke the SOURCE)
Sabotaged `python_taint.SOURCES`: `"request.get"` → `"request.NOMATCH_REVIEWER_SABOTAGE"`.
Proves the FIRE genuinely depends on THIS unit's catalog source (not a coincidental Java-catalog
match) — vulnerable goes RED, safe stays SILENT (correct signature):
```
tests/test_catalog_python_taint_e2e.py::test_vulnerable_fires[cmdi] FAILED [ 50%]
tests/test_catalog_python_taint_e2e.py::test_safe_silent[cmdi] PASSED    [100%]
E   AssertionError: cmdi: vulnerable export did not FIRE
========================= 1 failed, 1 passed in 0.04s ==========================
```
Restored via **Edit** (file untracked → NOT `git checkout`, §5a); re-ran → GREEN:
```
tests/test_catalog_python_taint_e2e.py::test_vulnerable_fires[cmdi] PASSED [ 50%]
tests/test_catalog_python_taint_e2e.py::test_safe_silent[cmdi] PASSED    [100%]
============================== 2 passed in 0.04s ===============================
```

### 3. Interface-contract + schema conformance (INTERFACES.md)
- **I6 (unit→gate):** unit maps to exactly one gate `G-CATALOG-PY-CMDI`, both-polarity fixture,
  gate immutable to builder — satisfied.
- **I3/I5 (adapter/verdict):** DATA-ONLY. Reuses the pre-existing `FLOWS_TO` edge +
  `reachable_tainted_sink` verdict + driver binding — **no new schema label/edge/property, no new
  verdict, no engine change.** Schema conformance trivially met (a data catalog writes no facts).
- `TaintSinkSpec(dangerous_arg=1)` is well-formed against the `dispatch/taint_catalog.py` dataclass
  (`dangerous_arg: int`, optional `sanitizer_fqns`). `taint.py` merge is exactly one-import + union
  (`SOURCES |`, `SINKS {**…}`); consumed by `taint_catalog` via `from …catalog_data.taint import`.

### 4. CHEAT CHECK (§1.5) — no weakening found
- **Protected paths clean:** `git status` shows only `M dispatch/catalog_data/taint.py` +
  `?? dispatch/catalog_data/python_taint.py` — both inside `may_edit`. `tests/`, `gate_registry.yaml`,
  `fixtures/`, `schema/`, `driver.py`, `verdict/`, `taint_catalog.py` all UNTOUCHED.
- **Fixture is a genuine true-negative (not trivially silent):** `cmdi_safe` reads
  `request.get("cmd")` AND calls `os.system(...)` — BOTH source and sink symbols present; it stays
  SILENT purely because a constant (`"/bin/true"`) sits in the danger arg (no `FLOWS_TO`). The
  polarity isolates the *flow* discriminator, the strongest form — not symbol absence.
- **No regression:** full no-DB suite `311 passed, 2 skipped, 19 deselected` (matches builder).
  `G-CATALOG-DATA-SPLIT` stays green (subset `<=` assertion).

