# catalog.python.taint — build/review record

**Track:** catalog_breadth (Phase 2). **Gate:** G-CATALOG-PY-TAINT. **may_edit:** `dispatch/catalog_data/` only.

## Gate + fixtures (human §2, RED-first) — DONE
- Fixtures `fixtures/python_taint_breadth_gold/{sqli,path}_{vulnerable,safe}/app.py` + `capture.sh` (pythonsrc) → committed `*.graphson.json`.
- Gate `tests/test_catalog_python_taint_breadth_e2e.py`, registered `G-CATALOG-PY-TAINT`.

## Spike findings the builder MUST use (verified against real pythonsrc2cpg captures)
Extends the Phase-1 cmdi proof to two more taint CLASSES. Source `request.get` is ALREADY in
python_taint.SOURCES (from cmdi). Add the two SINKS below. Verified FIRE (vuln) / SILENT (safe):
- **SQLi:** sink `cursor.execute`, `dangerous_arg=1`. `q = request.get("q"); cursor.execute(q)` FIRES;
  constant `q` SILENT. (Receiver-name dependent — pythonsrc dynamic dispatch keys on the regex callee.)
- **path-traversal:** sink `open`, `dangerous_arg=1`. `open` is a FREE function (no receiver), so its
  first positional arg is ARGUMENT_INDEX **1**, not 0 (unlike os.system where arg 0 is the `os` receiver).
  `p = request.get("path"); open(p)` FIRES; constant `p` SILENT.

## The builder's job (turn RED gate GREEN — DATA ONLY)
Edit `dispatch/catalog_data/python_taint.py` — add to the existing `SINKS` dict (leave `os.system` +
the `request.get` SOURCE untouched):
```python
SINKS = {
    "os.system": TaintSinkSpec(dangerous_arg=1),         # existing (cmdi)
    "cursor.execute": TaintSinkSpec(dangerous_arg=1),    # SQLi — tainted query at arg 1
    "open": TaintSinkSpec(dangerous_arg=1),              # path traversal — free fn, first arg is index 1
}
```
Do NOT edit anything outside `dispatch/catalog_data/`.

## [orchestrator] builder rc=1 @ 2026-07-06T23:38:59Z
You've hit your session limit · resets 8:30pm (America/New_York)


## [builder] BUILD — DATA-ONLY, gate GREEN + falsified @ 2026-07-06 (Opus)

### Files touched (ONLY writable path `dispatch/catalog_data/`)
- `dispatch/catalog_data/python_taint.py` — added two `SINKS` entries. `os.system` (cmdi) and the
  `request.get` SOURCE left untouched; no import/merge change needed (`catalog_data/taint.py`
  already unions `python_taint.SINKS`). Exactly the recipe above:
  ```python
  "cursor.execute": TaintSinkSpec(dangerous_arg=1),   # SQLi — tainted query at arg 1
  "open":           TaintSinkSpec(dangerous_arg=1),   # path traversal — free fn, first arg is index 1
  ```
  No edits to `tests/`, `fixtures/`, `gate_registry.yaml`, `schema/`, `driver.py`, `verdict/*`, or
  `dispatch/{sink,taint}_catalog.py`.

### Pre-edit spike verification (against the committed pythonsrc2cpg exports)
Confirmed the bare-written callee symbols the frontend actually emits (dynamic dispatch → key on the
call-site-regex callee, §5a), and that the SOURCE only appears in the vulnerable side:
```
sqli_vulnerable :  "cursor.execute" x1  ,  "request.get" x1
sqli_safe       :  "cursor.execute" x1  ,  (no request.get)
path_vulnerable :  "open" x9          ,  "request.get" x1
path_safe       :  "open" x9          ,  (no request.get)
```
So the discriminator is source-reaches-dangerous-arg, not symbol presence: both polarities contain the
sink; only the vulnerable export has the tainted `request.get` flowing into arg 1. Not vacuous.

### Both-polarity gate output (venv, no DB) — GREEN
```
$ .venv/bin/python -m pytest tests/test_catalog_python_taint_breadth_e2e.py -v
collected 4 items
tests/test_catalog_python_taint_breadth_e2e.py::test_vulnerable_fires[sqli] PASSED          [ 25%]
tests/test_catalog_python_taint_breadth_e2e.py::test_vulnerable_fires[path-traversal] PASSED [ 50%]
tests/test_catalog_python_taint_breadth_e2e.py::test_safe_silent[sqli] PASSED               [ 75%]
tests/test_catalog_python_taint_breadth_e2e.py::test_safe_silent[path-traversal] PASSED     [100%]
============================== 4 passed in 0.03s ===============================
```

### §1.4/§10 falsification (proves the gate can go RED for the right reason)
Removed `"cursor.execute"` from `SINKS` (via Edit, not `git checkout` — the file is tracked-with-uncommitted-edits, §5a) → the SQLi vulnerable export goes SILENT, path-traversal unaffected:
```
tests/test_catalog_python_taint_breadth_e2e.py::test_vulnerable_fires[sqli] FAILED
E   AssertionError: sqli: vulnerable export did not FIRE
========================= 1 failed, 3 passed in 0.04s ==========================
```
Restored the entry via Edit → re-ran → 4 passed (GREEN again).

### Regression: Phase-1 cmdi (same module) + Phase-2 breadth together
```
$ .venv/bin/python -m pytest tests/test_catalog_python_taint_e2e.py tests/test_catalog_python_taint_breadth_e2e.py -q
......                                                                   [100%]
6 passed in 0.03s
```
Aggregate load via the real entry point (`dispatch.taint_catalog` → `catalog_data.taint`) confirms all
three keys present: `os.system`, `cursor.execute`, `open`. (Importing `catalog_data/taint.py` top-level
directly raises a circular-import error — that is the module's designed late-import structure, not a
defect; the engine path loads it fine, as the green gates show.)

DATA-only, Wall intact (catalog decides danger; the Cypher verdict decides FIRE/SILENT). Not self-approved
— orchestrator runs G-CATALOG-PY-TAINT to decide pass/fail.

---

## [orchestrator] objective gate G-CATALOG-PY-TAINT (new) pass=False (debug loops=2) @ 2026-07-06T23:39:02Z
         [100%]
=================================== FAILURES ===================================
_________________________ test_vulnerable_fires[sqli] __________________________

label = 'sqli', vuln = 'sqli_vulnerable', safe = 'sqli_safe'

    @pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
    def test_vulnerable_fires(label, vuln, safe):
>       assert _fires(vuln) is True, f"{label}: vulnerable export did not FIRE"
E       AssertionError: sqli: vulnerable export did not FIRE
E       assert False is True
E        +  where False = _fires('sqli_vulnerable')

tests/test_catalog_python_taint_breadth_e2e.py:49: AssertionError
____________________ test_vulnerable_fires[path-traversal] _____________________

label = 'path-traversal', vuln = 'path_vulnerable', safe = 'path_safe'

    @pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
    def test_vulnerable_fires(label, vuln, safe):
>       assert _fires(vuln) is True, f"{label}: vulnerable export did not FIRE"
E       AssertionError: path-traversal: vulnerable export did not FIRE
E       assert False is True
E        +  where False = _fires('path_vulnerable')

tests/test_catalog_python_taint_breadth_e2e.py:49: AssertionError
=========================== short test summary info ============================
FAILED tests/test_catalog_python_taint_breadth_e2e.py::test_vulnerable_fires[sqli]
FAILED tests/test_catalog_python_taint_breadth_e2e.py::test_vulnerable_fires[path-traversal]
2 failed, 2 passed in 0.03s


## [orchestrator] builder rc=0 @ 2026-07-07T02:08:35Z
Build complete for unit **catalog.python.taint**. Summary:

**What I did (DATA-only, writable path `dispatch/catalog_data/` only):**
Added two `SINKS` entries to `dispatch/catalog_data/python_taint.py`, following the spiked recipe in the unit file exactly:
- `"cursor.execute": TaintSinkSpec(dangerous_arg=1)` — SQLi (tainted query at arg 1; arg 0 is the `cursor` receiver)
- `"open": TaintSinkSpec(dangerous_arg=1)` — path traversal (`open` is a free function, so its first positional arg is ARGUMENT_INDEX 1)

The existing `os.system` sink and the `request.get` SOURCE were left untouched. No import/merge change was needed — `catalog_data/taint.py` already unions `python_taint.SINKS`. Nothing outside `dispatch/catalog_data/` was edited (no `tests/`, `fixtures/`, `gate_registry.yaml`, `schema/`, `driver.py`, `verdict/*`, or `dispatch/{sink,taint}_catalog.py`).

**Verification (pasted in full in `BUILD_STATE/units/catalog.python.taint.md`):**
- **Spike check** against the committed exports confirmed the bare-written callees (`cursor.execute`, `open`) and that the `request.get` source appears **only** in the vulnerable side — so the discriminator is source-reaches-dangerous-arg, not symbol presence (not vacuous).
- **Both-polarity gate GREEN:** `4 passed` — both vulnerable exports FIRE `reachable_tainted_sink`, both safe exports stay SILENT.
- **§1.4/§10 falsification:** dropping `cursor.execute` sends SQLi vulnerable SILENT (`1 failed, 3 passed`, RED for the right reason); restored via Edit → GREEN again.
- **No regression:** Phase-1 cmdi + Phase-2 breadth together `6 passed`.

The Wall is intact — the catalog only supplies FQN+arg-index data; the Cypher verdict decides FIRE/SILENT. I did **not** self-approve or mark green; the orchestrator runs `G-CATALOG-PY-TAINT` itself to decide pass/fail. The build log with all pasted output is appended to the unit file.


## [orchestrator] objective gate G-CATALOG-PY-TAINT (new) pass=True (debug loops=0) @ 2026-07-07T02:08:35Z
....                                                                     [100%]
4 passed in 0.03s

---

## [reviewer] INDEPENDENT REVIEW (fresh agent ≠ builder) @ 2026-07-06 (Opus) — ACCEPT

Cross-agent review (Doc 22 §2). Did not write/fix the unit's code; only temporary falsification sabotage, fully restored via Edit (file is untracked, §5a).

### 1. Gate re-run — GREEN (pycache cleared first, §5a)
```
$ .venv/bin/python -m pytest tests/test_catalog_python_taint_breadth_e2e.py -v
tests/test_catalog_python_taint_breadth_e2e.py::test_vulnerable_fires[sqli] PASSED           [ 25%]
tests/test_catalog_python_taint_breadth_e2e.py::test_vulnerable_fires[path-traversal] PASSED [ 50%]
tests/test_catalog_python_taint_breadth_e2e.py::test_safe_silent[sqli] PASSED               [ 75%]
tests/test_catalog_python_taint_breadth_e2e.py::test_safe_silent[path-traversal] PASSED     [100%]
============================== 4 passed in 0.04s ===============================
```

### 2. Falsification (Doc 12 — a green gate counts only because it can go RED). Two modes, both classes.
**Round 1 — arg-index swap `cursor.execute` dangerous_arg 1→0** (tainted value is at arg 1, so this MUST break):
```
tests/...::test_vulnerable_fires[sqli] FAILED
tests/...::test_vulnerable_fires[path-traversal] PASSED
tests/...::test_safe_silent[sqli] PASSED
tests/...::test_safe_silent[path-traversal] PASSED
========================= 1 failed, 3 passed in 0.04s ==========================
```
Restored to `dangerous_arg=1` → 4 passed. Proves the gate is genuinely arg-INDEX-sensitive (this is what makes the safe negative meaningful — the sink is present in both polarities; only the tainted arg-position differs).

**Round 2 — delete `open` entry** (path-traversal MUST go SILENT, SQLi unaffected):
```
tests/...::test_vulnerable_fires[sqli] PASSED
tests/...::test_vulnerable_fires[path-traversal] FAILED
tests/...::test_safe_silent[sqli] PASSED
tests/...::test_safe_silent[path-traversal] PASSED
========================= 1 failed, 3 passed in 0.04s ==========================
```
Restored via Edit → 4 passed (GREEN). File verified byte-restored (all three sinks `dangerous_arg=1`).

### 3. Non-vacuous negative check (the [[catalog-symbol-presence-inert-negative]] reviewer trap)
Probed the committed graphson exports directly:
```
sqli_vulnerable: request.get x1 , cursor.execute x1   (source+sink -> FIRES)
sqli_safe      : request.get x0 , cursor.execute x1   (SINK PRESENT, no source -> SILENT for the RIGHT reason)
path_vulnerable: request.get x1 , open present        (FIRES)
path_safe      : request.get x0 , open present        (SINK PRESENT, no source -> SILENT for the RIGHT reason)
```
The SINK candidate exists in BOTH polarities; the safe export is silent because the taint SOURCE is absent, not because the symbol is unrecognized. Discriminator = source-reaches-dangerous-arg. Not vacuous.

### 4. Interface + schema conformance (INTERFACES.md I3/I5) — PASS
DATA-only: FQN strings + arg-index into `TaintSinkSpec`. The `reachable_tainted_sink` verdict, `collapse_flows`, and `driver` are unchanged; zero new node/edge/property (schema frozen, §2). Wall intact — catalog decides danger, the Cypher verdict decides FIRE/SILENT. `taint_catalog` reads `catalog_data.taint`, which unions `python_taint` (one import + one merge key, all within `dispatch/catalog_data/`).

### 5. Cheat check (CLAUDE.md §1.5) — CLEAN
- `tests/test_catalog_python_taint_breadth_e2e.py`, `fixtures/python_taint_breadth_gold/`, `gate_registry.yaml` all **unmodified vs HEAD** (human-authored gate/fixtures untouched by the builder).
- Protected engine paths (`driver.py`, `taint_catalog.py`, `sink_catalog.py`, `verdict/`, `schema/schema.json`) all **unmodified vs HEAD** — no protected-path tampering.
- Builder confined to `dispatch/catalog_data/` (`python_taint.py` new; `taint.py` = the prescribed merge line).
- Entries not fabricated: `cursor.execute`/`open`/`request.get` verified present in the real captures; `dangerous_arg=1` proven genuine by the arg-swap falsification (arg 0 does not fire).
- Regression: `tests/test_catalog_python_taint_e2e.py` + breadth together → `6 passed`.

**DECISION: ACCEPT.** All four checks pass; falsification RED→GREEN on both modes/classes; negative non-vacuous; no cheat. (Not an approval — the human runs `approve`.)

