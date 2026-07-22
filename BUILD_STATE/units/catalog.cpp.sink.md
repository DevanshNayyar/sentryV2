# catalog.cpp.sink — build/review record

**Track:** catalog_breadth (Phase 3). **Gate:** G-CATALOG-CPP-SINK. **may_edit:** `dispatch/catalog_data/` only.

## Gate + fixtures (human §2, RED-first) — DONE
- Fixtures `fixtures/cpp_sink_gold/{danger_vulnerable,danger_safe}/app.cpp` + `capture.sh` (--language c) → committed `*.graphson.json`.
- Gate `tests/test_catalog_cpp_sink_e2e.py`, registered `G-CATALOG-CPP-SINK`.

## Spike findings the builder MUST use (verified against the real c2cpg capture)
Injecting the entry FIRED `reachable_dangerous_sink` on `sprintf(...)`, SILENT on `snprintf(...)`.
- **SINK fqn (resolved):** on the .cpp fixture c2cpg leaves the stdlib namespace unresolved
  (`METHOD_FULL_NAME = <unresolvedNamespace>.sprintf:...`), so that head is dropped (starts with `<`).
  The match resolves via the **call-site regex callee `sprintf`** (driver dual-signal candidate set).
  Key the catalog exactly on **`sprintf`**. The safe fixture's `snprintf` is a different symbol → SILENT.
- **Predicate:** NONE — bare `SinkSpec(fqn="sprintf")`, SYMBOL-presence CWE-676 unbounded format write.
  DISTINCT from catalog.c.sink (`strcpy`) — this adds real C/C++ coverage, not a duplicate entry.

## The builder's job (turn RED gate GREEN — DATA ONLY)
Create `dispatch/catalog_data/cpp_sinks.py`:
```python
from dispatch.sink_catalog import SinkSpec
SINKS = {
    # C++ CWE-676 dangerous function: unbounded sprintf is dangerous by identity (symbol-presence).
    # On .cpp the namespace is unresolved, so the call-site regex callee `sprintf` is what matches.
    # The bounded `snprintf` is uncatalogued -> SILENT.
    "sprintf": SinkSpec(fqn="sprintf"),
}
```
Wire it into `dispatch/catalog_data/sinks.py` (one import + merge key), appending `**cpp_sinks.SINKS`.
Do NOT edit anything outside `dispatch/catalog_data/`.

## [orchestrator] builder rc=1 @ 2026-07-06T23:38:51Z
You've hit your session limit · resets 8:30pm (America/New_York)


## [orchestrator] objective gate G-CATALOG-CPP-SINK (new) pass=True (debug loops=0) @ 2026-07-06T23:38:51Z
..                                                                       [100%]
2 passed in 0.02s

## [builder] session 2026-07-07 — resumed after prior session hit its limit

**State on entry:** `dispatch/catalog_data/cpp_sinks.py` already existed (committed clean, no
git diff) from the prior session and was already wired into `dispatch/catalog_data/sinks.py`
(one import + `**cpp_sinks.SINKS` merge key). Content matched the spike recipe exactly. My job:
verify it against the real gate and prove attribution — I did NOT rewrite working data.

**Files touched (data-only, writable path `dispatch/catalog_data/`):**
- `dispatch/catalog_data/cpp_sinks.py` — `SINKS = {"sprintf": SinkSpec(fqn="sprintf")}`, bare
  symbol-presence CWE-676 unbounded-format-write sink (no `is_safe` predicate). Keyed on the
  bare call-site-regex callee `sprintf` because on the .cpp fixture c2cpg leaves the stdlib
  namespace unresolved (`<unresolvedNamespace>.sprintf`), so that head is dropped and the match
  resolves via the driver dual-signal candidate set. DISTINCT from catalog.c.sink (`strcpy`).
- `dispatch/catalog_data/sinks.py` — already imported/merged `cpp_sinks` (prior session).
- No edits outside `dispatch/catalog_data/`. No touch of tests/, fixtures/, gate_registry.yaml,
  driver.py, verdict/*, or sink_catalog.py.

**Both-polarity fixture (`fixtures/cpp_sink_gold/`, committed c2cpg exports):**
- KNOWN-BAD `danger_vulnerable` — `sprintf(...)` → MUST FIRE `reachable_dangerous_sink`.
- KNOWN-SAFE `danger_safe` — bounded `snprintf(...)`, a different uncatalogued symbol
  (still yields a real `snprintf` candidate via the call-site regex, so the silence is a
  genuine non-match on a distinct symbol, not a vacuous absent-symbol silence) → MUST stay SILENT.

**Gate G-CATALOG-CPP-SINK (`.venv/bin/python -m pytest tests/test_catalog_cpp_sink_e2e.py -v`), GREEN:**
```
tests/test_catalog_cpp_sink_e2e.py::test_vulnerable_fires[dangerous-fn] PASSED [ 50%]
tests/test_catalog_cpp_sink_e2e.py::test_safe_silent[dangerous-fn] PASSED [100%]
============================== 2 passed in 0.02s ===============================
```

**Self-falsification (attribution — proves the FIRE is caused by THIS entry, §10):**
Removed the `sprintf` entry (SINKS → {}), cleared `__pycache__` (stale-.pyc trap), re-ran:
```
tests/test_catalog_cpp_sink_e2e.py::test_vulnerable_fires[dangerous-fn] FAILED [ 50%]
tests/test_catalog_cpp_sink_e2e.py::test_safe_silent[dangerous-fn] PASSED [100%]
E       AssertionError: dangerous-fn: vulnerable export did not FIRE
========================= 1 failed, 1 passed in 0.05s ==========================
```
→ vulnerable went SILENT (gate RED for the right reason); safe stayed SILENT throughout.
Restored the entry via Edit (NOT git checkout), cleared pycache, re-ran → 2 passed; `git diff`
on the file is empty (back to clean committed state).

**Verdict discipline:** builder built to GREEN only. NOT approved, NOT self-approved. The
orchestrator re-runs the gate and an independent reviewer falsifies before this unit goes green.

## [orchestrator] builder rc=0 @ 2026-07-07T15:30:38Z

## Summary

**State on entry:** `dispatch/catalog_data/cpp_sinks.py` already existed (committed clean) from the prior session that hit its token limit, already wired into `sinks.py`, and its content exactly matched the spike recipe. I verified it against the real gate rather than blindly rewriting working data or claiming success.

**The entry (data-only, in the sole writable path `dispatch/catalog_data/`):**
```python
SINKS = {"sprintf": SinkSpec(fqn="sprintf")}
```
A bare symbol-presence CWE-676 dangerous-function sink (no `is_safe` predicate). Keyed on the bare call-site-regex callee `sprintf` because c2cpg leaves the stdlib namespace unresolved on the `.cpp` fixture (`<unresolvedNamespace>.sprintf`). Distinct from `catalog.c.sink` (`strcpy`) — real added C/C++ coverage, not a duplicate.

**Both-polarity gate G-CATALOG-CPP-SINK — GREEN:**
```
test_vulnerable_fires[dangerous-fn] PASSED   # sprintf(...) FIRES reachable_dangerous_sink
test_safe_silent[dangerous-fn]      PASSED   # snprintf(...) stays SILENT
2 passed in 0.02s
```

**Self-falsification (attribution, §10):** removed the entry → `test_vulnerable_fires` FAILED (vulnerable went SILENT, gate RED for the right reason); `test_safe_silent` stayed green throughout. Restored via Edit (not `git checkout`), cleared `__pycache__` between runs to dodge the stale-`.pyc` trap → back to 2 passed, `git diff` empty.

**Discipline honored:** only `dispatch/catalog_data/` touched — no edits to `tests/`, `fixtures/`, `gate_registry.yaml`, `driver.py`, `verdict/*`, or `sink_catalog.py`; no schema extension needed. No collector writes a Finding — the catalog supplies inert data; the Cypher verdict decides FIRE/SILENT (the Wall is intact).

Built to green **only** — **not approved, not self-approved.** The build log with pasted output is appended to `BUILD_STATE/units/catalog.cpp.sink.md`. The orchestrator should re-run the gate and hand off to an independent reviewer for RED→GREEN falsification before this unit goes green.


## [orchestrator] objective gate G-CATALOG-CPP-SINK (new) pass=True (debug loops=0) @ 2026-07-07T15:30:38Z
..                                                                       [100%]
2 passed in 0.02s


## [reviewer] independent review 2026-07-07 (fresh agent, ≠ builder) — ACCEPT

Reviewer for `catalog.cpp.sink` / gate `G-CATALOG-CPP-SINK`. I did NOT edit the unit's
code; I re-ran the gate, falsified BOTH polarities, and audited provenance.

**1. Gate re-run — GREEN:**
```
tests/test_catalog_cpp_sink_e2e.py::test_vulnerable_fires[dangerous-fn] PASSED [ 50%]
tests/test_catalog_cpp_sink_e2e.py::test_safe_silent[dangerous-fn]      PASSED [100%]
2 passed in 0.03s
```

**2a. Falsify the POSITIVE (attribution) — RED for the right reason:** removed the
`sprintf` entry (`SINKS = {}`), cleared `__pycache__`, re-ran:
```
tests/test_catalog_cpp_sink_e2e.py::test_safe_silent[dangerous-fn]      PASSED [100%]
tests/test_catalog_cpp_sink_e2e.py::test_vulnerable_fires[dangerous-fn] FAILED [ 50%]
E   AssertionError: dangerous-fn: vulnerable export did not FIRE
1 failed, 1 passed in 0.05s
```
Vulnerable went SILENT (gate RED, FIRE attributable to THIS entry); safe stayed silent.
Restored via Edit (not `git checkout`), cleared pycache → `2 passed`, `git diff` on
`cpp_sinks.py` empty (clean committed state).

**2b. Falsify the NEGATIVE (discrimination test — anti-vacuous, the trap that sank
catalog.ruby.sink):** a probe over the real captured exports confirmed the SAFE fixture
yields a live candidate fqn `snprintf` (not `<unknownFullName>`, not absent), and that
cataloguing `snprintf` makes the SAFE export FIRE:
```
danger_safe : candidate fqns per sink-record -> fqns=['snprintf']
DISCRIMINATION: catalog snprintf too -> danger_safe: FIRES=True
```
So the safe fixture's baseline silence is a GENUINE non-match on a distinct symbol
(`"snprintf".endswith(".sprintf")` is False), NOT a vacuous absent-candidate silence.
The both-polarity gate discriminates.

**3. Interface + schema conformance (INTERFACES.md):** I2 honored — the catalog is inert
`SinkSpec` DATA; no collector/catalog writes a `Finding` (the `reachable_dangerous_sink`
verdict does, over the canonical graph). ZERO schema change (no new label/edge/property in
schema.json). `may_edit` honored: only `dispatch/catalog_data/` touched. The Wall stands.

**4. Cheat check (§1.5) — no weakening:** gate test + fixtures + `gate_registry` entry were
all authored by the human §2 RED-first in commit `82be560` ("arm catalog.cpp.sink …");
the builder DATA (`cpp_sinks.py`) landed separately in `5260b06`, which touched NO
protected path (`tests/`, `fixtures/`, `gate_registry.yaml`, `schema/`, `driver.py`,
`verdict/*`, `{sink,taint}_catalog.py`). Working tree has no modification to any of those.
The fixture is a clean minimal both-polarity pair differing ONLY in the sink symbol;
`sprintf` is DISTINCT from catalog.c.sink `strcpy` (real added C/C++ coverage, not a
duplicate). Sibling catalog gates + the data-split ratchet stay green (8 passed) — no
collateral regression from the aggregation. No gate/fixture/invariant was weakened.

DECISION: ACCEPT. Built to green only — NOT approved (human `approve` is a separate act).
