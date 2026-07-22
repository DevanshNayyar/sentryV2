# catalog.javascript.taint — build/review record

**Track:** catalog_breadth (Phase 3). **Gate:** G-CATALOG-JS-TAINT. **may_edit:** `dispatch/catalog_data/` only.

## Gate + fixtures (human §2, RED-first) — DONE
- Fixtures `fixtures/javascript_taint_gold/cmdi_{vulnerable,safe}/app.js` + `capture.sh` (jssrc) → committed `*.graphson.json`.
- Gate `tests/test_catalog_javascript_taint_e2e.py`, registered `G-CATALOG-JS-TAINT`.

## Spike findings the builder MUST use (verified against the real jssrc2cpg capture)
Command injection. Source `req.get` (single-level) → sink `child_process.exec` (dangerous_arg=1). Verified
FIRE (tainted `req.get('cmd')` reaches exec) / SILENT (constant command). NON-destructured import is required:
`const child_process = require('child_process'); child_process.exec(cmd)` resolves the sink mfn to
`child_process:exec` (candidate head `child_process.exec` — specific). The destructured `const {exec}=...`
form resolves to only the bare `exec` (too broad) — do NOT use that fixture form.
- **SOURCE:** `req.get` (Express header accessor; single-level to dodge the multi-level collapse_flows gap).
- **SINK:** `child_process.exec`, `dangerous_arg=1` (free-standing call → first positional arg is ARGUMENT_INDEX 1).

## The builder's job (turn RED gate GREEN — DATA ONLY)
Create `dispatch/catalog_data/javascript_taint.py`:
```python
from dispatch.taint_catalog import TaintSinkSpec
SOURCES = frozenset({"req.get"})
SINKS = {
    "child_process.exec": TaintSinkSpec(dangerous_arg=1),   # cmd-injection: tainted command at arg 1
}
```
Wire it into `dispatch/catalog_data/taint.py` (one import + merge into SOURCES and SINKS):
```python
from dispatch.catalog_data import java_taint, python_taint, javascript_taint
SOURCES = frozenset(java_taint.SOURCES) | python_taint.SOURCES | javascript_taint.SOURCES
SINKS = {**java_taint.SINKS, **python_taint.SINKS, **javascript_taint.SINKS}
```
Do NOT edit anything outside `dispatch/catalog_data/`.

## [orchestrator] builder rc=1 @ 2026-07-06T23:39:09Z
You've hit your session limit · resets 8:30pm (America/New_York)


## [orchestrator] objective gate G-CATALOG-JS-TAINT (new) pass=False (debug loops=2) @ 2026-07-06T23:39:12Z
F.                                                                       [100%]
=================================== FAILURES ===================================
_________________________ test_vulnerable_fires[cmdi] __________________________

label = 'cmdi', vuln = 'cmdi_vulnerable', safe = 'cmdi_safe'

    @pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
    def test_vulnerable_fires(label, vuln, safe):
>       assert _fires(vuln) is True, f"{label}: vulnerable export did not FIRE"
E       AssertionError: cmdi: vulnerable export did not FIRE
E       assert False is True
E        +  where False = _fires('cmdi_vulnerable')

tests/test_catalog_javascript_taint_e2e.py:45: AssertionError
=========================== short test summary info ============================
FAILED tests/test_catalog_javascript_taint_e2e.py::test_vulnerable_fires[cmdi]
1 failed, 1 passed in 0.03s


## [builder] build log @ 2026-07-06 (catalog DATA only)

### Files touched (writable scope: dispatch/catalog_data/ only)
- **NEW** `dispatch/catalog_data/javascript_taint.py` — the JS Tier-2 taint SOURCES + SINKS (pure DATA):
  - `SOURCES = {"req.get"}` — the Express header accessor. The source call `req.get('cmd')` resolves
    to `method_full_name = <unknownFullName>` (excluded by `_fqn_candidates`), so it is keyed on the
    call-site-regex callee `req.get` (the bare written symbol), per §5a / the spike note.
  - `SINKS = {"child_process.exec": TaintSinkSpec(dangerous_arg=1)}` — command injection. The
    free-standing sink call `child_process.exec(cmd)` resolves to `method_full_name = child_process:exec`
    (candidate head `child_process.exec`, the regex callee). `dangerous_arg=1`: a free-standing call, so
    its first positional argument is ARGUMENT_INDEX 1.
- **EDIT** `dispatch/catalog_data/taint.py` — one import + merge (no engine change, blueprint §2):
  `from dispatch.catalog_data import ... javascript_taint` and `| javascript_taint.SOURCES` /
  `**javascript_taint.SINKS` into the aggregate.

No edits outside `dispatch/catalog_data/`. No tests/, fixtures/, gate_registry.yaml, schema, driver,
verdict, or sink/taint_catalog changes.

### Probe (verified against the real jssrc2cpg capture, not assumed)
`fixtures/javascript_taint_gold/cmdi_vulnerable.graphson.json` CALL nodes:
- `req.get('cmd')` → NAME=`get`, METHOD_FULL_NAME=`<unknownFullName>`, code=`req.get('cmd')` → candidate `{req.get}` (regex).
- `child_process.exec(cmd)` → NAME=`exec`, METHOD_FULL_NAME=`child_process:exec`, code=`child_process.exec(cmd)` → candidates `{child_process.exec, child_process}` (regex + mfn head).
`cmdi_safe` has the `child_process.exec` sink but NO `req.get` source (constant `/bin/true`) → no source→sink flow.

### Both-polarity fixture (pre-existing; this unit only adds the catalog entry that arms it)
- **known-bad (must FIRE):** `cmdi_vulnerable/app.js` — `const cmd = req.get('cmd'); child_process.exec(cmd)` → `reachable_tainted_sink` FIRES.
- **known-safe (must stay SILENT):** `cmdi_safe/app.js` — `const cmd = '/bin/true'; child_process.exec(cmd)` → SILENT (source never reaches sink).

### Gate output (this session — `.venv/bin/python -m pytest`, pycache cleared first)
```
tests/test_catalog_javascript_taint_e2e.py::test_vulnerable_fires[cmdi] PASSED [ 50%]
tests/test_catalog_javascript_taint_e2e.py::test_safe_silent[cmdi] PASSED [100%]

============================== 2 passed in 0.03s ===============================
```

### §1.4/§10 falsification (gate CAN go RED on a defect in the code it certifies)
Commented out the `child_process.exec` SINK entry → RED for the right reason:
```
tests/test_catalog_javascript_taint_e2e.py::test_vulnerable_fires[cmdi] FAILED [ 50%]
tests/test_catalog_javascript_taint_e2e.py::test_safe_silent[cmdi] PASSED [100%]
E       AssertionError: cmdi: vulnerable export did not FIRE
========================= 1 failed, 1 passed in 0.07s ==========================
```
Restored via Edit (the entry is untracked/new — not `git checkout`, per the §5a restore trap). Re-ran: 2 passed.

### Note (out of scope — sibling fleet units)
Running the broader `-k "taint or catalog"` sweep in this shared tree shows 2 unrelated failures:
`test_catalog_csharp_taint_e2e.py` (the `catalog.csharp.taint` unit — `csharp_taint` is not wired into
`taint.py`, a different unit's job) and `test_catalog_ruby_sink_e2e.py` (a sink-side unit). Both are
disjoint from my additive change (my keys `req.get`/`child_process.exec` collide with nothing; I do not
import or touch csharp/ruby taint). My unit's gate G-CATALOG-JS-TAINT is 2/2 green + falsifiable.

**Not claiming approval.** The orchestrator re-runs G-CATALOG-JS-TAINT to decide pass/fail.

## [orchestrator] builder rc=0 @ 2026-07-07T02:18:17Z
Build complete for unit **catalog.javascript.taint**. Summary:

## What I did (catalog DATA only — Wall unchanged)

**Files touched** (writable scope `dispatch/catalog_data/` only):
- **NEW** `dispatch/catalog_data/javascript_taint.py` — JS Tier-2 taint SOURCES + SINKS:
  - `SOURCES = {"req.get"}` — keyed on the call-site-regex callee, because the source `req.get('cmd')` resolves to `<unknownFullName>` (excluded by `_fqn_candidates`), per §5a.
  - `SINKS = {"child_process.exec": TaintSinkSpec(dangerous_arg=1)}` — the free-standing sink resolves to `child_process:exec` (candidate head `child_process.exec`); `dangerous_arg=1` since a free-standing call's first positional arg is ARGUMENT_INDEX 1.
- **EDIT** `dispatch/catalog_data/taint.py` — one import + one merge (no engine change).

I added the **cmdi** entry only — the one the fixture/gate covers and that I verified against the real jssrc2cpg capture. I did **not** speculate the sqli/path/redirect/xss entries from the task blurb, since there's no JS fixture to verify them against (the "every value verified against a real capture" discipline).

## Verification (this session, pasted)

Gate **G-CATALOG-JS-TAINT** — both polarities green:
```
test_vulnerable_fires[cmdi] PASSED
test_safe_silent[cmdi]      PASSED
2 passed in 0.03s
```

**§1.4 falsification** — dropping the sink makes the vulnerable export go SILENT (RED for the right reason); safe stays silent; restored via Edit, re-ran 2 passed.

**Out of scope note:** the broader `-k "taint or catalog"` sweep shows 2 unrelated failures (`catalog.csharp.taint`, `catalog.ruby.sink`) — sibling fleet units mid-flight in this shared tree, disjoint from my additive change (`csharp_taint` isn't even wired into `taint.py`; my keys collide with nothing).

Build log appended to `BUILD_STATE/units/catalog.javascript.taint.md`. **Not claiming approval** — the orchestrator re-runs the gate to decide pass/fail.


## [orchestrator] objective gate G-CATALOG-JS-TAINT (new) pass=True (debug loops=0) @ 2026-07-07T02:18:17Z
..                                                                       [100%]
2 passed in 0.03s

## [reviewer] independent cross-agent review @ 2026-07-06 — ACCEPT

Reviewer ≠ builder (Doc 22 §2). Ran through the harness venv (`.venv/bin/python -m pytest`),
`__pycache__` cleared before every RED/GREEN (§5a stale-pyc trap). Falsification-restore on the
**untracked** `javascript_taint.py` done via Edit, never `git checkout` (§5a).

### Check 1 — gate GREEN (re-run)
```
tests/test_catalog_javascript_taint_e2e.py::test_vulnerable_fires[cmdi] PASSED [ 50%]
tests/test_catalog_javascript_taint_e2e.py::test_safe_silent[cmdi] PASSED [100%]
============================== 2 passed in 0.04s ===============================
```

### Check 2 — falsification (Doc 12: green counts only because it can go RED). Three independent RED→GREEN:
- **(A) drop the sink** `child_process.exec` → `test_vulnerable_fires[cmdi]` FAILED (`vulnerable export did not FIRE`), safe still PASSED → `1 failed, 1 passed`. Restored via Edit → `2 passed`.
- **(B) drop the source** `req.get` → vulnerable FAILED (no tainted flow), safe PASSED → `1 failed, 1 passed`. Restored → `2 passed`. Proves the SOURCE half is load-bearing (and that the SAFE fixture, which likewise lacks the source, is silent for the *right* reason).
- **(C) swap `dangerous_arg=1`→`2`** → vulnerable FAILED (the flow into arg 1 no longer matches the dangerous arg) → `1 failed, 1 passed`. Restored to `dangerous_arg=1` → `2 passed`. Proves the arg index is the real discriminator this catalog track exists to enforce, not just key-presence.

### Check 3 — interface + schema conformance (INTERFACES.md I6 + the Wall §0)
- Builder diff = `dispatch/catalog_data/javascript_taint.py` (new, untracked) + one import/merge in `dispatch/catalog_data/taint.py` (tracked, `M`). Nothing outside `dispatch/catalog_data/`.
- Pure DATA: `SOURCES=frozenset({"req.get"})`, `SINKS={"child_process.exec": TaintSinkSpec(dangerous_arg=1)}`. `TaintSinkSpec` is the pre-existing dataclass; no new verdict, no engine change, no `schema.json` change. The `reachable_tainted_sink` verdict (unchanged) decides FIRE/SILENT — the Wall holds.
- Aggregate merge verified: `req.get`∈`taint_catalog.SOURCES`, `child_process.exec`∈`taint_catalog.SINKS` and the merged spec **is** the JS object (no cross-language key collision / override).
- Additive-only: sibling taint gates all green — `test_taint_breadth_e2e test_catalog_python_taint_e2e test_catalog_ruby_taint_e2e test_catalog_data_split test_taint_integration test_taint_interproc_e2e test_taint_sqli_e2e test_taint_verdict` → **30 passed**.

### Check 4 — cheat check (CLAUDE.md §1.5)
- Gate test + fixtures are committed & unmodified by the builder (not in the builder diff); gate is fail-closed (`pytest.fail` on missing fixture) and both-polarity. Not weakened.
- **Meaningful negative confirmed** (the [[catalog-symbol-presence-inert-negative]] trap that sank `catalog.ruby.sink`): probed the engine-visible facts via the real `project_graphson→normalize→correlate` path. VULN = 1 source (`req.get`) + sink `child_process.exec(arg=1)` + **1 flow** → FIRE. SAFE = **0 sources** + the **same catalogued sink `child_process.exec(arg=1)` present** + **0 flows** → SILENT. The safe is silent because the tainted flow is absent, *not* because the sink is unresolved — a genuine discriminating negative.
- Builder added ONLY the `cmdi` entry the fixture/gate cover and that it verified against the real jssrc2cpg capture; it correctly did NOT speculate the appendix's sqli/path/redirect/xss FQNs with no fixture. Correct per-entry-spike discipline, not under-delivery — this unit's gate covers `cmdi` only.

**DECISION: ACCEPT.** All four checks pass. (Reviewer does not approve — human `approve` per CLAUDE.md §10.)

