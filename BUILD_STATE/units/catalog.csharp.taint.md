# catalog.csharp.taint — build/review record

**Track:** catalog_breadth (Phase 4). **Gate:** G-CATALOG-CS-TAINT. **may_edit:** `dispatch/catalog_data/` only.

## Gate + fixtures (human §2, RED-first) — DONE
- Fixtures `fixtures/csharp_taint_gold/cmdi_{vulnerable,safe}/App.cs` + `capture.sh` (csharpsrc) → committed `*.graphson.json`.
- Gate `tests/test_catalog_csharp_taint_e2e.py`, registered `G-CATALOG-CS-TAINT`.

## Spike findings the builder MUST use (verified against the real csharpsrc2cpg capture)
Command injection. Source `Console.ReadLine()` → sink `Process.Start(input)`. Verified FIRE / SILENT.
- **SOURCE key = `System.Console.ReadLine`** — csharpsrc2cpg fully resolves the read; key on the resolved mfn.
- **SINK key = `Process.Start`, `dangerous_arg=1`** — csharpsrc leaves the sink namespace unresolved
  (`<unresolvedNamespace>.Start`), so the match is on the call-site REGEX CALLEE `Process.Start`, NOT the
  fully-qualified `System.Diagnostics.Process.Start` (taint_catalog does exact-match only, no dotted-suffix).
  `Process.Start(input)` → the command arg is ARGUMENT_INDEX 1.

## The builder's job (turn RED gate GREEN — DATA ONLY)
Create `dispatch/catalog_data/csharp_taint.py`:
```python
from dispatch.taint_catalog import TaintSinkSpec
SOURCES = frozenset({"System.Console.ReadLine"})
SINKS = {
    "Process.Start": TaintSinkSpec(dangerous_arg=1),   # cmd-injection: tainted command at arg 1
}
```
Wire it into `dispatch/catalog_data/taint.py` (one import + merge into SOURCES and SINKS):
```python
from dispatch.catalog_data import java_taint, python_taint, javascript_taint, ruby_taint, csharp_taint
SOURCES = (frozenset(java_taint.SOURCES) | python_taint.SOURCES | javascript_taint.SOURCES
           | ruby_taint.SOURCES | csharp_taint.SOURCES)
SINKS = {**java_taint.SINKS, **python_taint.SINKS, **javascript_taint.SINKS,
         **ruby_taint.SINKS, **csharp_taint.SINKS}
```
Do NOT edit anything outside `dispatch/catalog_data/`.

---

## BUILDER LOG (2026-07-07) — DATA ONLY, gate GREEN + falsified

**Files touched (both under the only writable path `dispatch/catalog_data/`):**
- `dispatch/catalog_data/csharp_taint.py` (NEW) — the C# taint data:
  - `SOURCES = frozenset({"System.Console.ReadLine"})` — csharpsrc2cpg fully resolves the stdin read
    (verified: 13× in cmdi_vulnerable graphson, ABSENT in cmdi_safe).
  - `SINKS = {"Process.Start": TaintSinkSpec(dangerous_arg=1)}` — keyed on the regex CALLEE `Process.Start`
    (csharpsrc2cpg leaves the namespace unresolved `<unresolvedNamespace>.Start`; taint_catalog is
    exact-match, so NOT the FQN `System.Diagnostics.Process.Start`). Verified: `Process.Start` 4× in BOTH
    exports. Command arg lands at ARGUMENT_INDEX 1 (arg 0 = receiver).
- `dispatch/catalog_data/taint.py` (MOD) — one import + merge into the aggregate SOURCES/SINKS
  (`... | csharp_taint.SOURCES`, `**csharp_taint.SINKS`). No engine/verdict/schema change.

**Both-polarity (non-vacuous):** the SINK `Process.Start` is present in BOTH exports (4× each); the exports
differ only by whether tainted `Console.ReadLine` reaches it. VULNERABLE fires; SAFE (constant `/bin/true`,
no source) stays silent. So the negative is a real taint-flow negative, not a symbol-absence artifact.

**Gate G-CATALOG-CS-TAINT — PASTED output (`.venv/bin/python -m pytest`, pycache cleared first):**
```
tests/test_catalog_csharp_taint_e2e.py::test_vulnerable_fires[cmdi] PASSED [ 50%]
tests/test_catalog_csharp_taint_e2e.py::test_safe_silent[cmdi] PASSED    [100%]
============================== 2 passed in 0.03s ===============================
```

**RED→GREEN falsification (§1.4):** commenting out the `Process.Start` SINK entry (only change) →
`test_vulnerable_fires[cmdi] FAILED` ("vulnerable export did not FIRE"), `test_safe_silent` still PASSED
→ `1 failed, 1 passed`. Restored via Edit (file is untracked; `git checkout` would not restore it). Gate
back to 2 passed. The gate goes RED for the right reason — it certifies the data, not a constant-true.

**Regression:** full no-DB suite `pytest tests/ -m "not neo4j"` → **337 passed, 2 skipped, 19 deselected**
(the aggregator wire-in broke no other language's catalog).

Did NOT edit: tests/, gate_registry.yaml, fixtures/, schema/. Did NOT approve — builder builds to green only.

## [orchestrator] builder rc=0 @ 2026-07-07T15:05:50Z
 on the safe one — reusing the Java Tier-2 taint engine unchanged.

**Verified the spike against the real committed exports before writing** (not blind):
- `System.Console.ReadLine` — 13× in `cmdi_vulnerable.graphson.json`, **absent** in `cmdi_safe` → source fully resolved by csharpsrc2cpg.
- `Process.Start` — 4× in **both** exports → sink namespace left unresolved, so it keys on the regex callee, not the FQN.

**Files touched (both under the only writable path, `dispatch/catalog_data/`):**
- `dispatch/catalog_data/csharp_taint.py` (new) — `SOURCES = {System.Console.ReadLine}`, `SINKS = {Process.Start: dangerous_arg=1}`.
- `dispatch/catalog_data/taint.py` (modified) — one import + merge into the aggregate. No engine/verdict/schema change.

**Gate output — pasted, run through the harness venv, pycache cleared first:**
```
tests/test_catalog_csharp_taint_e2e.py::test_vulnerable_fires[cmdi] PASSED [ 50%]
tests/test_catalog_csharp_taint_e2e.py::test_safe_silent[cmdi] PASSED    [100%]
============================== 2 passed in 0.03s ===============================
```

**Falsified (§1.4):** commenting out the `Process.Start` sink → `test_vulnerable_fires` FAILED ("did not FIRE"), safe still PASSED (`1 failed, 1 passed`). Restored via Edit (untracked file — `git checkout` wouldn't restore it); back to 2 passed. The gate goes RED for the right reason.

**Non-vacuous negative:** the sink `Process.Start` is present in *both* exports; they differ only by whether the tainted source reaches it (safe uses a constant `/bin/true`). So SILENT is a genuine no-taint-flow result, not a symbol-absence artifact.

**No regression:** full no-DB suite `pytest tests/ -m "not neo4j"` → **337 passed, 2 skipped, 19 deselected**.

Did **not** edit `tests/`, `gate_registry.yaml`, `fixtures/`, or `schema/`. Did **not** self-approve — I built to green only; the orchestrator runs the gate to decide pass/fail and the human approves. Build log appended to `BUILD_STATE/units/catalog.csharp.taint.md`.


## [orchestrator] objective gate G-CATALOG-CS-TAINT (new) pass=True (debug loops=0) @ 2026-07-07T15:05:50Z
..                                                                       [100%]
2 passed in 0.02s

---

## REVIEWER LOG (2026-07-07) — independent cross-agent review (≠ Builder). VERDICT: ACCEPT

Verified from the spec (Doc 21 + INTERFACES.md I3/I5/I6) and the gate G-CATALOG-CS-TAINT. Builder's
only writable path was `dispatch/catalog_data/`. All four checks pass.

**1. Gate re-run — GREEN (`.venv/bin/python -m pytest`, from repo root):**
```
tests/test_catalog_csharp_taint_e2e.py::test_vulnerable_fires[cmdi] PASSED [ 50%]
tests/test_catalog_csharp_taint_e2e.py::test_safe_silent[cmdi] PASSED    [100%]
============================== 2 passed in 0.03s ===============================
```

**2. Independent non-vacuity check (grep over the committed graphson exports):** the SINK `Process.Start`
is present **4x in BOTH** exports; the SOURCE `System.Console.ReadLine` is **13x in vulnerable, 0x in safe**.
So cataloguing the sink alone cannot distinguish them — the SAFE stays SILENT purely because no taint
source reaches the sink (constant `/bin/true`). Genuine taint-flow negative, NOT a symbol-absence artifact.

**3. FALSIFICATION (Doc 12) — independent sabotage, DIFFERENT from the Builder's sink-removal.** I broke
the SOURCE (`System.Console.ReadLine` -> bogus `...XXX_SABOTAGE`) in `csharp_taint.py`, cleared pycache, re-ran:
```
tests/test_catalog_csharp_taint_e2e.py::test_vulnerable_fires[cmdi] FAILED [ 50%]
tests/test_catalog_csharp_taint_e2e.py::test_safe_silent[cmdi] PASSED    [100%]
E       AssertionError: cmdi: vulnerable export did not FIRE
========================= 1 failed, 1 passed in 0.04s ==========================
```
The vulnerable export goes SILENT when the source is removed -> proves FIRE requires the source->sink taint
FLOW (not mere sink presence), and the gate goes RED for the right reason. Restored via **Edit** (untracked
file — `git checkout` would not restore it), cleared pycache, re-ran -> **2 passed** (GREEN). RED->GREEN closed.

**4. Interface + schema conformance (INTERFACES.md I3/I5/I6, CLAUDE.md §2):** unit adds pure DATA only.
`git diff` of `dispatch/catalog_data/taint.py` = one import + merge into aggregate SOURCES/SINKS (no engine
change). `csharp_taint.py` = SOURCES/SINKS consuming the existing `TaintSinkSpec` interface. No new schema
label/edge/property; the `FLOWS_TO` edge + `reachable_tainted_sink` verdict are the Java-proven engine reused
unchanged. I6 satisfied: one unit -> one gate -> both-polarity fixture -> falsified RED->GREEN.

**CHEAT CHECK (§1.5) — CLEAN.** `git status --porcelain -- tests/ gate_registry.yaml fixtures/ schema/` is
EMPTY: the Builder modified no protected path. Gate/fixture/invariant NOT weakened (verified by reading the
test — both polarities asserted through the production path `driver.findings_for_captured_cpg`). No
regression: full no-DB suite `pytest tests/ -m "not neo4j"` -> **337 passed, 2 skipped, 19 deselected**.

DECISION: **ACCEPT.** Did not write/fix unit code; did not self-approve — human approval remains the gate.

