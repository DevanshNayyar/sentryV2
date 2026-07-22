# catalog.ruby.taint — build/review record

**Track:** catalog_breadth (Phase 4). **Gate:** G-CATALOG-RUBY-TAINT. **may_edit:** `dispatch/catalog_data/` only.

## Gate + fixtures (human §2, RED-first) — DONE
- Fixtures `fixtures/ruby_taint_gold/cmdi_{vulnerable,safe}/app.rb` + `capture.sh` (rubysrc) → committed `*.graphson.json`.
- Gate `tests/test_catalog_ruby_taint_e2e.py`, registered `G-CATALOG-RUBY-TAINT`.

## Spike findings the builder MUST use (verified against the real rubysrc2cpg capture)
Command injection. Source `gets` (stdin) → sink `system(cmd)`. Verified FIRE (tainted `gets` reaches system)
/ SILENT (constant command).
- **SOURCE key = `__core.Kernel.gets`** — rubysrc2cpg resolves the Kernel builtin to that mfn, and the
  SOURCE must key on the RESOLVED mfn, NOT the bare regex callee `gets` (spike: `gets` alone did NOT match;
  `__core.Kernel.gets` did).
- **SINK key = `__core.Kernel.system`, `dangerous_arg=1`** — free-standing Kernel call, so the command arg
  is ARGUMENT_INDEX 1 (arg 0 would be a receiver, absent here). `__core.Kernel.system` is precise (avoids
  matching an unrelated `foo.system`).

## The builder's job (turn RED gate GREEN — DATA ONLY)
Create `dispatch/catalog_data/ruby_taint.py`:
```python
from dispatch.taint_catalog import TaintSinkSpec
SOURCES = frozenset({"__core.Kernel.gets"})
SINKS = {
    "__core.Kernel.system": TaintSinkSpec(dangerous_arg=1),   # cmd-injection: tainted command at arg 1
}
```
Wire it into `dispatch/catalog_data/taint.py` (one import + merge into SOURCES and SINKS):
```python
from dispatch.catalog_data import java_taint, python_taint, javascript_taint, ruby_taint
SOURCES = frozenset(java_taint.SOURCES) | python_taint.SOURCES | javascript_taint.SOURCES | ruby_taint.SOURCES
SINKS = {**java_taint.SINKS, **python_taint.SINKS, **javascript_taint.SINKS, **ruby_taint.SINKS}
```
Do NOT edit anything outside `dispatch/catalog_data/`.

---

## BUILD LOG (fleet builder, 2026-07-06) — DATA ONLY, gate GREEN

**Files touched (only `dispatch/catalog_data/`, per `may_edit`):**
- **NEW** `dispatch/catalog_data/ruby_taint.py` — `SOURCES = {"__core.Kernel.gets"}`,
  `SINKS = {"__core.Kernel.system": TaintSinkSpec(dangerous_arg=1)}`.
- **EDIT** `dispatch/catalog_data/taint.py` — added `ruby_taint` to the import + merged its
  `SOURCES`/`SINKS` into the aggregate.
  - NOTE: the recipe snippet above lists `javascript_taint` in the union, but `javascript_taint.py`
    does **not** exist in the tree yet (that unit is unbuilt). I mirrored the **actual** current
    `taint.py` (`java_taint, python_taint`) and added only `ruby_taint`, rather than importing a
    non-existent module. No engine/verdict/driver/sink-catalog file was touched.

**Spike re-verified against the committed rubysrc2cpg capture (did not build blind, §5a):**
- `fixtures/ruby_taint_gold/cmdi_vulnerable.graphson.json`: `__core.Kernel.gets` ×4, `__core.Kernel.system` ×3.
- `fixtures/ruby_taint_gold/cmdi_safe.graphson.json`: `__core.Kernel.system` ×3, **no `gets`** (constant command).
- `METHOD_FULL_NAME` for both is the RESOLVED mfn (`__core.Kernel.gets` / `__core.Kernel.system`), confirming
  the source/sink keys must be the resolved mfns (bare `gets`/`system` would not match) — matches the recorded spike.

**Both-polarity gate output (restored entry) — `G-CATALOG-RUBY-TAINT`:**
```
$ .venv/bin/python -m pytest tests/test_catalog_ruby_taint_e2e.py -v
tests/test_catalog_ruby_taint_e2e.py::test_vulnerable_fires[cmdi] PASSED [ 50%]
tests/test_catalog_ruby_taint_e2e.py::test_safe_silent[cmdi] PASSED      [100%]
============================== 2 passed in 0.04s ===============================
```
VULNERABLE (`gets`→`system`) FIRES `reachable_tainted_sink`; SAFE (constant command) stays SILENT.

**Falsification (§1.4 — gate goes RED on the defect, cleared `__pycache__` first):** dropped
`__core.Kernel.system` from `ruby_taint.SINKS` →
```
tests/test_catalog_ruby_taint_e2e.py::test_vulnerable_fires[cmdi] FAILED [ 50%]
tests/test_catalog_ruby_taint_e2e.py::test_safe_silent[cmdi] PASSED      [100%]
1 failed, 1 passed
```
Vulnerable goes SILENT (RED for the right reason); safe never fired either way (non-vacuous negative).
Restored the entry via **Edit** (not `git checkout` — `ruby_taint.py` is untracked, §5a) → gate GREEN again (shown above).

**Full no-DB suite:** `4 failed, 331 passed, 2 skipped, 19 deselected`. The 4 failures are OTHER
unarmed catalog-breadth units (`catalog.javascript.taint`, `catalog.python.taint` sqli/path-traversal,
`catalog.ruby.sink` weak-crypto) whose data is not yet built — NOT regressions from this unit: my only
writes add Ruby-specific `__core.Kernel.*` taint entries, which cannot alter any JS/Python/sink-catalog
verdict. This unit's own gate is 2/2 green.

**Status:** built to green only. NOT approved / not self-approving — awaiting independent reviewer + human `approve`.

## [orchestrator] builder rc=0 @ 2026-07-07T01:57:26Z
pture: the vulnerable export carries the *resolved* method_full_names `__core.Kernel.gets` (×4) and `__core.Kernel.system` (×3); the safe export has only `__core.Kernel.system` (no `gets` — it uses a constant). This confirms the source/sink must key on the **resolved mfn**, not the bare `gets`/`system` callee.

**Files touched (only `dispatch/catalog_data/`, per `may_edit`):**
- **NEW** `dispatch/catalog_data/ruby_taint.py` — `SOURCES = {"__core.Kernel.gets"}`, `SINKS = {"__core.Kernel.system": TaintSinkSpec(dangerous_arg=1)}`.
- **EDIT** `dispatch/catalog_data/taint.py` — added `ruby_taint` to the import + merge.
  - Deviation from the recipe snippet (flagged in the unit file): it listed `javascript_taint` in the union, but that module doesn't exist in the tree yet, so I mirrored the *actual* current `taint.py` (`java_taint, python_taint`) and added only `ruby_taint`. No engine/verdict/driver/sink-catalog file touched.

**Gate output — `G-CATALOG-RUBY-TAINT` (both polarities):**
```
tests/test_catalog_ruby_taint_e2e.py::test_vulnerable_fires[cmdi] PASSED
tests/test_catalog_ruby_taint_e2e.py::test_safe_silent[cmdi] PASSED
2 passed in 0.04s
```
Vulnerable (`gets`→`system`) FIRES `reachable_tainted_sink`; safe (constant command) stays SILENT.

**Falsification (§1.4):** dropping `__core.Kernel.system` → vulnerable goes RED (SILENT), safe still passes → the gate goes RED for the right reason and the negative is non-vacuous. Restored via Edit (untracked file), gate green again.

**Full no-DB suite:** `4 failed, 331 passed`. The 4 failures are *other unarmed* catalog-breadth units (`javascript.taint`, `python.taint` sqli/path, `ruby.sink`), not regressions — my writes only add Ruby `__core.Kernel.*` entries, which cannot affect any other language's verdict.

Build log appended to `BUILD_STATE/units/catalog.ruby.taint.md`. Built **to green only** — I did not approve and am not self-approving; the orchestrator runs the gate itself and the reviewer + human `approve` remain.


## [orchestrator] objective gate G-CATALOG-RUBY-TAINT (new) pass=True (debug loops=0) @ 2026-07-07T01:57:26Z
..                                                                       [100%]
2 passed in 0.02s

---

## INDEPENDENT REVIEW (cross-agent reviewer ≠ builder, Doc 22 §2) — ACCEPT

Verified from the spec (Doc 21 / INTERFACES.md I5) and the gate `G-CATALOG-RUBY-TAINT`. All four checks pass.

### 1. Gate re-run — GREEN (pycache cleared first, §5a)
```
$ .venv/bin/python -m pytest tests/test_catalog_ruby_taint_e2e.py -v
tests/test_catalog_ruby_taint_e2e.py::test_vulnerable_fires[cmdi] PASSED [ 50%]
tests/test_catalog_ruby_taint_e2e.py::test_safe_silent[cmdi] PASSED      [100%]
============================== 2 passed in 0.03s ===============================
```

### 2. Falsification RED→GREEN (Doc 12) + negative NON-vacuousness
Dropped `__core.Kernel.system` from `ruby_taint.SINKS` (restored via **Edit** — untracked file, §5a); cleared pycache:
```
tests/test_catalog_ruby_taint_e2e.py::test_vulnerable_fires[cmdi] FAILED [ 50%]
tests/test_catalog_ruby_taint_e2e.py::test_safe_silent[cmdi] PASSED      [100%]
1 failed, 1 passed in 0.05s
```
Vulnerable goes SILENT (RED for the right reason — the gate is coupled to the certified entry); restored → `2 passed` again.

**Negative is non-vacuous (independently proven — NOT the `catalog.ruby.sink` symbol-presence trap [[catalog-symbol-presence-inert-negative]]).** Probed the verdict's inputs on each captured export via the production path:
- `cmdi_safe`: taint SOURCE uids = `set()`, taint SINK records = `[('system', dangerous_arg=1, 'app.rb:<main>.handle')]`, **sink method reachable = True**, flow records = 0.
- `cmdi_vulnerable`: SOURCE uids = 1 (`gets`), SAME sink record, reachable = True, flow records = 1.

The sink `__core.Kernel.system` is a **live, reachable, catalogued sink in the SAFE fixture too** (present ×3) — the safe export stays SILENT purely because the tainted source/FLOW is absent, not because the machinery is blind. If the `reachable_tainted_sink` verdict degraded to fire on a reachable dangerous sink without the flow conjunct (the canonical "always-fires" §1.4 defect), the safe export WOULD fire → `test_safe_silent` goes RED. The polarity toggles solely on the taint flow, holding the sink constant → a genuine both-polarity discriminator.

### 3. Interface + schema conformance (INTERFACES.md)
Pure catalog DATA under the unit's only writable path `dispatch/catalog_data/`: NEW `ruby_taint.py` (`SOURCES={__core.Kernel.gets}`, `SINKS={__core.Kernel.system: TaintSinkSpec(dangerous_arg=1)}`) + one import+merge into `taint.py`. Writes **no node/edge/property/Finding** → I2/`SchemaConformanceError` surface N/A; I5 verdict untouched (reuses the existing `reachable_tainted_sink` + `TaintSinkSpec` engine). The Wall holds: catalog decides danger (data), the verdict decides FIRE/SILENT. Keys are the **real resolved mfns** — verified in the committed rubysrc2cpg capture that `gets`→`__core.Kernel.gets` and `system`→`__core.Kernel.system` (not fabricated symbols); `dangerous_arg=1` confirmed by the fired flow into arg 1 of the free-standing Kernel call.

### 4. Cheat check (§1.5) — clean
`git status` confirms the gate `tests/test_catalog_ruby_taint_e2e.py`, `gate_registry.yaml`, and `fixtures/ruby_taint_gold/` are **untouched** by the builder (human RED-first artifacts intact). No engine/verdict/driver/sink_catalog edit. No xfail/skip/weakening. The `taint.py` diff also adds `python_taint` (sibling `catalog.python.taint` unit's shared-tree contribution, [[catalog-breadth-fleet-build]]) — not authored by this unit; the ruby gate's GREEN is attributable to the ruby entry alone (proven by the falsification flipping only the ruby data).

**DECISION: ACCEPT.** All four checks pass; not self-approving — human `approve` remains.

