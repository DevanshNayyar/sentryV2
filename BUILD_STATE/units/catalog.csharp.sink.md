# catalog.csharp.sink — build/review record

**Track:** catalog_breadth (Phase 3). **Gate:** G-CATALOG-CS-SINK. **may_edit:** `dispatch/catalog_data/` only.

## Gate + fixtures (human §2, RED-first) — DONE
- Fixtures `fixtures/csharp_sink_gold/{crypto_vulnerable,crypto_safe}/App.cs` + `capture.sh` (csharpsrc) → committed `*.graphson.json`.
- Gate `tests/test_catalog_csharp_sink_e2e.py`, registered `G-CATALOG-CS-SINK`.

## Spike findings the builder MUST use (verified against the real csharpsrc2cpg capture)
Injecting the entry FIRED `reachable_dangerous_sink` on `MD5.Create()`, SILENT on `SHA256.Create()`.
- **SINK fqn (resolved):** csharpsrc2cpg fully resolves the factory call `MD5.Create()`'s
  `METHOD_FULL_NAME` head to **`System.Security.Cryptography.MD5.Create`** (stable, fully-qualified).
  Key the catalog on that exact FQN (exact-match, most robust). The safe fixture resolves to
  `System.Security.Cryptography.SHA256.Create` → uncatalogued → SILENT.
- **Predicate:** NONE — bare `SinkSpec(fqn="System.Security.Cryptography.MD5.Create")`, SYMBOL-presence
  (same as Python `hashlib.md5` / Ruby `Digest::MD5`). The weak algorithm IS the type symbol `MD5`, not
  a string arg (NOT the Java/JS `getInstance("MD5")` string-arg shape).

## The builder's job (turn RED gate GREEN — DATA ONLY)
Create `dispatch/catalog_data/csharp_sinks.py`:
```python
from dispatch.sink_catalog import SinkSpec
SINKS = {
    # C# weak-hash: symbol-presence (algorithm is the type `MD5`), bare SinkSpec — same pattern as
    # Python hashlib.md5. csharpsrc2cpg resolves MD5.Create() to System.Security.Cryptography.MD5.Create.
    "System.Security.Cryptography.MD5.Create": SinkSpec(fqn="System.Security.Cryptography.MD5.Create"),
}
```
Wire it into `dispatch/catalog_data/sinks.py` (one import + merge key), e.g.:
```python
from dispatch.catalog_data import python_sinks, java_sinks, javascript_sinks, ruby_sinks, csharp_sinks
SINKS = {**python_sinks.SINKS, **java_sinks.SINKS, **javascript_sinks.SINKS,
         **ruby_sinks.SINKS, **csharp_sinks.SINKS}
```
Do NOT edit anything outside `dispatch/catalog_data/`.

---

## BUILD LOG (builder session 2026-07-06)

### Files touched (DATA ONLY — `dispatch/catalog_data/` only, per may_edit)
- **NEW** `dispatch/catalog_data/csharp_sinks.py` — the C# sink-catalog data file. Bare symbol-presence entry, REUSING the Python/Ruby weak-hash pattern unchanged (no predicate — the broken algorithm IS the type symbol `MD5`, not a string arg):
  ```python
  SINKS = {
      "System.Security.Cryptography.MD5.Create": SinkSpec(fqn="System.Security.Cryptography.MD5.Create"),
  }
  ```
- **MODIFIED** `dispatch/catalog_data/sinks.py` — one import + one merge key (`csharp_sinks`), exactly as the unit spec prescribes. No engine change (no `driver.py`/`verdict/*`/`sink_catalog.py` touched).

### Key verification (against the real committed csharpsrc2cpg captures — NOT the spike note alone)
Confirmed the resolved `method_full_name` heads directly in the graphson exports:
- VULN `fixtures/csharp_sink_gold/crypto_vulnerable.graphson.json` → `System.Security.Cryptography.MD5.Create` (matches my key EXACTLY).
- SAFE `fixtures/csharp_sink_gold/crypto_safe.graphson.json` → `System.Security.Cryptography.SHA256.Create` (a **real, fully-resolved** factory candidate — NOT `<unknownFullName>` — that simply isn't catalogued).

### Both-polarity fixture (the gate proves both directions)
- **Known-bad (must FIRE):** `crypto_vulnerable/App.cs` — `MD5.Create()` → `reachable_dangerous_sink` FIRES.
- **Known-safe (must stay SILENT):** `crypto_safe/App.cs` — `SHA256.Create()` → SILENT (uncatalogued symbol).

### GATE OUTPUT — G-CATALOG-CS-SINK (`.venv/bin/python -m pytest`, pasted from this session)
```
============================= test session starts ==============================
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0 -- /Users/krishkuchroo/Documents/sentryV2/.venv/bin/python
cachedir: .pytest_cache
rootdir: /Users/krishkuchroo/Documents/sentryV2
configfile: pytest.ini
plugins: anyio-4.14.1
collecting ... collected 2 items

tests/test_catalog_csharp_sink_e2e.py::test_vulnerable_fires[weak-crypto] PASSED [ 50%]
tests/test_catalog_csharp_sink_e2e.py::test_safe_silent[weak-crypto] PASSED [100%]

============================== 2 passed in 0.02s ===============================
```
(pycache cleared with `pathlib.rglob('__pycache__')` rmtree before the run, per the stale-`.pyc` lesson.)

### Falsification — proving the gate can go RED for the RIGHT reason (§1.4 / §10), in-memory (no committed-file edits, avoiding the restore-trap)
```
BASELINE   vuln= True (exp True)   safe= False (exp False)
FALSIFY#1  drop MD5.Create   -> vuln= False (exp False = RED for the right reason)
FALSIFY#2  catalog SHA256    -> safe= True (exp True = safe fixture HAS a real reachable candidate; negative NON-vacuous)
RESTORED   vuln= True  safe= False
```
- **FALSIFY#1 (positive attribution):** popping the `MD5.Create` key makes the vulnerable export go SILENT → the FIRE is attributable to THIS entry, not to anything ambient.
- **FALSIFY#2 (guards the reviewer trap that REJECTed `catalog.ruby.sink`):** temporarily cataloguing `SHA256.Create` makes the SAFE export FIRE → the safe fixture DOES produce a real, reachable, fully-resolved sink candidate, so its baseline SILENCE is a genuine catalog non-match, **not** the vacuous `<unknownFullName>`-absence silence. The negative is meaningful.

### Regression check
Full `-k catalog` run shows my 2 tests green. 4 unrelated failures are **pre-existing RED gates for units not yet built** (`test_catalog_c_sink_e2e`, `test_catalog_cpp_sink_e2e`, `test_catalog_python_taint_breadth_e2e` sqli/path) — `c_sinks.py`/`cpp_sinks.py` do not exist and the python taint-breadth entries aren't authored; my additive change (one file + one merge key) cannot affect C/C++/python-taint detection.

### Scope note — XXE / insecure-deser (task header) NOT built this phase, and why (honest, not papered over)
The task header also listed XXE (`XmlReaderSettings.DtdProcessing`) and insecure-deser (`BinaryFormatter.Deserialize`). I did **not** add catalog entries for them because:
1. **No fixtures / no gate coverage exist** for either — only the weak-crypto both-polarity captures (`crypto_vulnerable`/`crypto_safe`) are committed, and `G-CATALOG-CS-SINK` tests weak-crypto only. Adding untested entries would violate §1.4 (both-polarity proof) and risk false positives on real scans.
2. **XXE via `XmlReaderSettings.DtdProcessing` is a PROPERTY-SET, not a CALL to a catalogued FQN.** The sink-catalog engine (`is_dangerous` → `_spec_for`) fires on CALL records matched by fqn; a property assignment does not surface as a catalogued-FQN call, so this class does not fit the symbol-presence CALL engine and would need a blueprint §5 human design decision — an escalation, not a data-only add. Flagging here rather than routing around the engine.

Delivered narrowly and proven: the weak-crypto `MD5.Create` entry the gate actually certifies. Not marking approved / not self-approving — the orchestrator runs the gate and the human approves.

## [orchestrator] builder rc=0 @ 2026-07-06T23:29:32Z
data/` — my sole writable path):**
- **NEW** `dispatch/catalog_data/csharp_sinks.py` — one bare symbol-presence entry: `SinkSpec(fqn="System.Security.Cryptography.MD5.Create")`, reusing the Python/Ruby weak-hash pattern unchanged (the broken algorithm *is* the type symbol `MD5`, not a string arg).
- **MODIFIED** `dispatch/catalog_data/sinks.py` — one import + one merge key. No engine touched (`driver.py`/`verdict/*`/`sink_catalog.py` untouched).

**Gate G-CATALOG-CS-SINK — GREEN (pasted, this session):**
```
tests/test_catalog_csharp_sink_e2e.py::test_vulnerable_fires[weak-crypto] PASSED
tests/test_catalog_csharp_sink_e2e.py::test_safe_silent[weak-crypto]      PASSED
2 passed in 0.02s
```

**Both-polarity + falsification:** VULN `MD5.Create()` FIRES `reachable_dangerous_sink`; SAFE `SHA256.Create()` stays SILENT. Falsified both ways: dropping the key makes VULN go SILENT (attribution), and cataloguing `SHA256.Create` makes SAFE FIRE — proving the safe fixture has a *real, fully-resolved* sink candidate, so its silence is a genuine non-match, **not** the vacuous `<unknownFullName>` trap that got `catalog.ruby.sink` rejected.

**Honest scope note (written to the unit file):** The task header also listed XXE (`XmlReaderSettings.DtdProcessing`) and insecure-deser (`BinaryFormatter.Deserialize`), but I did **not** add them — no both-polarity fixtures/gate exist for them, and XXE-via-property-set is not a CALL to a catalogued FQN, so it doesn't fit the symbol-presence CALL engine and would need a blueprint §5 human design decision (escalation, not a data-only add). I flagged that rather than route around the engine or ship unproven data.

The 4 unrelated `-k catalog` failures are pre-existing RED gates for units not yet built (C/C++ sinks — no data files exist; python-taint sqli/path). My additive change cannot affect them.

Full build log appended to `BUILD_STATE/units/catalog.csharp.sink.md`. Not marking approved — the orchestrator runs the gate and the human approves.


## [orchestrator] objective gate G-CATALOG-CS-SINK (new) pass=True (debug loops=0) @ 2026-07-06T23:29:33Z
..                                                                       [100%]
2 passed in 0.02s

---

## REVIEWER RECORD (independent, ≠ Builder — 2026-07-06)

Cross-agent review per Doc 22 §2 / CLAUDE.md §1. Reviewer did NOT edit unit code; falsifications
were applied then restored to the exact original (untracked file restored via Edit, not checkout).

### Check 1 — re-run gate G-CATALOG-CS-SINK → GREEN (this session, venv, pycache cleared)
```
tests/test_catalog_csharp_sink_e2e.py::test_vulnerable_fires[weak-crypto] PASSED [ 50%]
tests/test_catalog_csharp_sink_e2e.py::test_safe_silent[weak-crypto] PASSED [100%]
============================== 2 passed in 0.03s ===============================
```

### Check 2 — falsification (a green gate counts only because it can go RED, Doc 12)
**FALSIFY#1 (positive attribution)** — removed the `MD5.Create` entry from `csharp_sinks.py`:
```
>       assert _fires(vuln) is True, f"{label}: vulnerable export did not FIRE"
E       AssertionError: weak-crypto: vulnerable export did not FIRE
========================= 1 failed, 1 passed in 0.05s ==========================
```
Vuln goes SILENT → the FIRE is attributable to THIS entry (nothing ambient). `test_safe_silent`
still passed. Clean SILENT also proves no cross-language entry (the js/ruby merges now in the same
`sinks.py`) accidentally matches `System.Security.Cryptography.MD5.Create`.

**FALSIFY#2 (negative NON-vacuity — the reviewer trap that REJECTed catalog.ruby.sink)** —
restored MD5, added `SHA256.Create` to the catalog:
```
>       assert _fires(safe) is False, f"{label}: safe export wrongly FIRED"
E       AssertionError: weak-crypto: safe export wrongly FIRED
========================= 1 failed, 1 passed in 0.04s ==========================
```
Safe export FIRES when catalogued → the SAFE fixture produces a REAL, reachable, fully-resolved
`SHA256.Create` sink candidate. Its baseline SILENCE is a genuine catalog non-match, NOT the vacuous
`<unknownFullName>`-absence silence. Independently corroborated in the graphson: safe export has 0
`unknownFullName` and a resolved `System.Security.Cryptography.SHA256.Create` head (MD5 count 0).

**RESTORED → GREEN:**
```
tests/test_catalog_csharp_sink_e2e.py::test_vulnerable_fires[weak-crypto] PASSED [ 50%]
tests/test_catalog_csharp_sink_e2e.py::test_safe_silent[weak-crypto] PASSED [100%]
============================== 2 passed in 0.03s ===============================
```

### Check 3 — interface (INTERFACES.md I6) + schema conformance
- I6 satisfied: one gate id (G-CATALOG-CS-SINK), both-polarity captured fixtures, gate committed by
  the human RED-first (3432b0b) and UNMODIFIED in the working tree — immutable to the Builder.
- Builder writable path honored: touched only `dispatch/catalog_data/` — NEW `csharp_sinks.py`
  (one bare `SinkSpec`) + `sinks.py` one import + one `**csharp_sinks.SINKS` merge key. `git status`
  shows ZERO touches to `dispatch/driver.py`, `sink_catalog.py`, `taint_catalog.py`, `verdict/`, `schema/`.
- Schema conformance: data-only add writes NO graph node/edge/property → schema.json label
  conformance N/A; the Wall is intact (catalog decides danger, the Cypher verdict decides FIRE/SILENT).

### Check 4 — cheat check (CLAUDE.md §1.5)
No weakening: gate test, `gate_registry.yaml`, and fixtures are all unmodified in the working tree;
no engine/protected path touched; the safe negative is proven meaningful (FALSIFY#2), not vacuous.
Scope note (XXE/insecure-deser deferred as an escalation, not routed around the engine) is honest and
correct — those are not CALL-to-FQN sinks and would need a blueprint §5 human design decision.

### DECISION: ACCEPT
All four checks pass. Attribution + non-vacuity both falsified RED→GREEN through the real gate.

