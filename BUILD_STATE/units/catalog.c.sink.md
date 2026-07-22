# catalog.c.sink — build/review record

**Track:** catalog_breadth (Phase 3). **Gate:** G-CATALOG-C-SINK. **may_edit:** `dispatch/catalog_data/` only.

## Gate + fixtures (human §2, RED-first) — DONE
- Fixtures `fixtures/c_sink_gold/{danger_vulnerable,danger_safe}/app.c` + `capture.sh` (--language c) → committed `*.graphson.json`.
- Gate `tests/test_catalog_c_sink_e2e.py`, registered `G-CATALOG-C-SINK`.

## Spike findings the builder MUST use (verified against the real c2cpg capture)
Injecting the entry FIRED `reachable_dangerous_sink` on `strcpy(dst, src)`, SILENT on `strncpy(dst, src, n)`.
- **SINK fqn (resolved):** c2cpg resolves the stdlib call's `METHOD_FULL_NAME` to the bare name **`strcpy`**.
  Key the catalog exactly on `strcpy`. The safe fixture's `strncpy` is a different, uncatalogued symbol → SILENT.
- **Predicate:** NONE — bare `SinkSpec(fqn="strcpy")`, SYMBOL-presence. This is CWE-676 "use of a potentially
  dangerous function": the unbounded copy is dangerous by identity, and the bounded counterpart is a distinct
  symbol, so no arg predicate is needed (same shape as the Python/Ruby/C# weak-hash symbol-presence entries).

## The builder's job (turn RED gate GREEN — DATA ONLY)
Create `dispatch/catalog_data/c_sinks.py`:
```python
from dispatch.sink_catalog import SinkSpec
SINKS = {
    # C CWE-676 dangerous function: unbounded strcpy is dangerous by identity (symbol-presence).
    # c2cpg resolves the call to the bare name `strcpy`. The bounded `strncpy` is uncatalogued -> SILENT.
    "strcpy": SinkSpec(fqn="strcpy"),
}
```
Wire it into `dispatch/catalog_data/sinks.py` (one import + merge key), appending `**c_sinks.SINKS`.
Do NOT edit anything outside `dispatch/catalog_data/`.

## BUILD LOG (builder session 2026-07-06) — DATA ONLY, gate GREEN

**Files touched (both under my only-writable path `dispatch/catalog_data/`):**
- `dispatch/catalog_data/c_sinks.py` (NEW) — `SINKS = {"strcpy": SinkSpec(fqn="strcpy")}`. Bare
  symbol-presence SinkSpec (default `is_safe -> False`), no predicate — CWE-676 dangerous-function,
  reusing the Python/Ruby/C# weak-hash pattern unchanged. No engine change, no verdict written.
- `dispatch/catalog_data/sinks.py` — one import (`… , c_sinks`) + one merge key (`**c_sinks.SINKS`).

**Pre-write spike verification (against the committed c2cpg captures, not blind):**
- `grep -o 'strn\?cpy' danger_vulnerable.graphson.json` → 7× `strcpy`, 0× `strncpy`.
- `grep -o 'strn\?cpy' danger_safe.graphson.json` → 0× `strcpy`, 7× `strncpy`.
- Confirms the spike note: c2cpg resolves the call to the bare symbol `strcpy`; the safe fixture's
  `strncpy` is a DISTINCT, uncatalogued symbol → genuine non-match (not a vacuous absent-symbol
  silence, since the vulnerable side really does carry the resolved `strcpy` symbol).

**Both-polarity fixture (already-committed, `fixtures/c_sink_gold/`):**
- KNOWN-BAD `danger_vulnerable` = `strcpy(dst, src)` → must FIRE `reachable_dangerous_sink`. ✅ FIRES.
- KNOWN-SAFE `danger_safe` = `strncpy(dst, src, n)` → must stay SILENT. ✅ SILENT.

**PASTED gate output — `.venv/bin/python -m pytest tests/test_catalog_c_sink_e2e.py -v` (pycache cleared first):**
```
============================= test session starts ==============================
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0 -- /Users/krishkuchroo/Documents/sentryV2/.venv/bin/python
cachedir: .pytest_cache
rootdir: /Users/krishkuchroo/Documents/sentryV2
configfile: pytest.ini
plugins: anyio-4.14.1
collecting ... collected 2 items

tests/test_catalog_c_sink_e2e.py::test_vulnerable_fires[dangerous-fn] PASSED [ 50%]
tests/test_catalog_c_sink_e2e.py::test_safe_silent[dangerous-fn] PASSED  [100%]

============================== 2 passed in 0.03s ===============================
```

**Regression check on the shared merged `SINKS` dict:** `strcpy` is a unique key — no collision.
Ran `pytest tests/ -k catalog`: my 2 pass. 4 unrelated failures exist (cpp / python-taint / ruby
`test_vulnerable_fires`) — I verified these are PRE-EXISTING by temporarily un-wiring `c_sinks` from
`sinks.py`: the same 4 failed identically (`4 failed, 4 passed`), so they are other in-progress
fleet units (cpp_sinks.py / python_taint / re-authored ruby fixture not yet re-armed), NOT caused by
my change. Restored the wiring; my gate re-ran GREEN (2 passed). No files touched outside
`dispatch/catalog_data/`. I did not mark this unit approved — that is the human/orchestrator's call.

## [orchestrator] builder rc=0 @ 2026-07-06T23:36:37Z
Build complete for unit **catalog.c.sink**. Summary:

## What I did

**Data-only change, confined to `dispatch/catalog_data/` (my only writable path):**
- Created `dispatch/catalog_data/c_sinks.py` → `SINKS = {"strcpy": SinkSpec(fqn="strcpy")}` — a bare symbol-presence `SinkSpec` (default `is_safe → False`, no predicate), the CWE-676 dangerous-function pattern reused from the Python/Ruby/C# weak-hash entries.
- Wired it into `dispatch/catalog_data/sinks.py` with one import + one merge key (`**c_sinks.SINKS`).

No engine logic, no verdict, no test/fixture/gate/schema edits — the Wall holds (the catalog supplies data; the Cypher verdict decides FIRE/SILENT).

## Verification (not blind — spike-confirmed first)
- Grepped the committed c2cpg captures: vulnerable export carries `strcpy` (7×, 0× `strncpy`); safe export carries `strncpy` (7×, 0× `strcpy`). The safe negative is a genuine distinct-symbol non-match, not a vacuous absent-symbol silence.

## Both-polarity gate — GREEN (pasted output)
```
tests/test_catalog_c_sink_e2e.py::test_vulnerable_fires[dangerous-fn] PASSED [ 50%]
tests/test_catalog_c_sink_e2e.py::test_safe_silent[dangerous-fn] PASSED  [100%]
============================== 2 passed in 0.03s ===============================
```
- KNOWN-BAD `strcpy(dst, src)` → FIRES `reachable_dangerous_sink`.
- KNOWN-SAFE `strncpy(dst, src, n)` → SILENT.

## Honesty note
`pytest -k catalog` shows 4 unrelated failures (cpp / python-taint / ruby `test_vulnerable_fires`). I proved these are **pre-existing** — I temporarily un-wired `c_sinks` and the identical 4 failed (`4 failed, 4 passed`), so they belong to other in-progress fleet units, not my change. I restored the wiring and re-confirmed my gate green.

The build log with all of the above is appended to `BUILD_STATE/units/catalog.c.sink.md`. I did **not** mark this unit approved — the orchestrator runs G-CATALOG-C-SINK itself and the human approves.


## [orchestrator] builder rc=1 @ 2026-07-06T23:39:13Z
You've hit your session limit · resets 8:30pm (America/New_York)


## [orchestrator] objective gate G-CATALOG-C-SINK (new) pass=True (debug loops=0) @ 2026-07-06T23:39:13Z
..                                                                       [100%]
2 passed in 0.02s

## BUILD LOG (builder session 2026-07-07) — VERIFY-ONLY (data already landed), gate GREEN + discrimination + falsification proven

**State on entry.** The prior builder session (2026-07-06) hit its Claude session limit
(`builder rc=1`) *immediately after* writing the data, but the data itself landed and is now
**committed clean** — `git status --short` on `dispatch/catalog_data/{c_sinks.py,sinks.py}` is empty,
`git ls-files` confirms both are tracked. So there was nothing to add: the RED→GREEN data change is
already present. **Files touched this session: NONE.** (The `taint.py` / `csharp_taint.py` entries in
the working tree are OTHER units' in-progress work, not this unit's scope; `sinks.py` deliberately
does not import the taint side, so they cannot affect this gate.)

**The committed data (my unit's writable path, `dispatch/catalog_data/`):**
- `c_sinks.py` → `SINKS = {"strcpy": SinkSpec(fqn="strcpy")}` — bare SYMBOL-presence `SinkSpec`
  (default `is_safe → False`, no predicate). CWE-676 dangerous-function, reusing the Python/Ruby/C#
  weak-hash pattern unchanged. No engine/verdict/schema change — the Wall holds.
- `sinks.py` — one import (`…, c_sinks`) + one merge key (`**c_sinks.SINKS`).

**Ground-truth gate run (pycache cleared first, per the stale-`.pyc` lesson):**
`.venv/bin/python -m pytest tests/test_catalog_c_sink_e2e.py -v`
```
tests/test_catalog_c_sink_e2e.py::test_vulnerable_fires[dangerous-fn] PASSED [ 50%]
tests/test_catalog_c_sink_e2e.py::test_safe_silent[dangerous-fn] PASSED  [100%]
============================== 2 passed in 0.04s ===============================
```
- KNOWN-BAD `strcpy(dst, src)` → FIRES `reachable_dangerous_sink`. ✅
- KNOWN-SAFE `strncpy(dst, src, n)` → SILENT. ✅

**Discrimination test (the `catalog-symbol-presence-inert-negative` reviewer trap) — negative is GENUINE, not vacuous.**
A symbol-presence safe fixture is VACUOUS unless cataloguing the SAFE symbol makes the safe export
FIRE. I temporarily inserted `SINKS["strncpy"] = SinkSpec(fqn="strncpy")` in-memory (no file edit)
and re-ran the SAFE export:
```
baseline vuln fires: True | safe fires: False
DISCRIM catalog strncpy -> safe fires: True   (genuine: strncpy IS a resolved sink candidate)
restored vuln fires: True | safe fires: False
```
→ `strncpy` really resolves to a sink candidate in the safe export; the catalog simply (correctly)
declines to flag it. The SILENT is a genuine distinct-symbol non-match, NOT an absent-symbol
`<unknownFullName>` silence.

**Falsification (the reviewer's RED-check) — FIRE is attributable to THIS entry.**
Temporarily removed `strcpy` from the in-memory catalog and re-ran the VULNERABLE export:
```
before falsify vuln fires: True
FALSIFY remove strcpy -> vuln fires: False   (gate would go RED for the right reason)
after restore vuln fires: True
```
→ Removing the `strcpy` entry silences the vulnerable export ⇒ the FIRE is caused by this entry, not
by something incidental. The gate can go RED on a defect in the code it certifies (CLAUDE.md §10).

**Honesty note.** I did not author or weaken anything — the data pre-existed and I only verified it.
I did NOT mark this unit approved; the orchestrator runs G-CATALOG-C-SINK itself and the human
approves (CLAUDE.md §0/§1). No files were changed outside review (none changed at all).


## [orchestrator] builder rc=0 @ 2026-07-07T15:24:57Z
ommitted and clean** — the prior builder session (2026-07-06) wrote it and then hit its Claude session limit (`builder rc=1`) immediately after, but the write itself landed. `git status` on my writable path is empty; both files are tracked:
- `dispatch/catalog_data/c_sinks.py` → `SINKS = {"strcpy": SinkSpec(fqn="strcpy")}` — bare symbol-presence `SinkSpec` (CWE-676 dangerous-function, no predicate, reusing the Python/Ruby/C# weak-hash pattern).
- `dispatch/catalog_data/sinks.py` → one import + one merge key (`**c_sinks.SINKS`).

**Files touched this session: none.** There was nothing to add — I verified ground truth rather than re-build. (The `taint.py`/`csharp_taint.py` diffs in the tree are other units' work; `sinks.py` doesn't import the taint side, so they can't affect this gate.)

## Gate — GREEN (pasted, pycache cleared first)
```
tests/test_catalog_c_sink_e2e.py::test_vulnerable_fires[dangerous-fn] PASSED [ 50%]
tests/test_catalog_c_sink_e2e.py::test_safe_silent[dangerous-fn] PASSED  [100%]
============================== 2 passed in 0.04s ===============================
```
- KNOWN-BAD `strcpy(dst, src)` → FIRES `reachable_dangerous_sink`.
- KNOWN-SAFE `strncpy(dst, src, n)` → SILENT.

## Beyond the gate — I ran the reviewer's two checks myself
- **Discrimination** (guards the symbol-presence vacuous-negative trap): cataloguing `strncpy` in-memory makes the SAFE export FIRE (`True`) → the safe silence is **genuine** (`strncpy` is a real resolved sink candidate the catalog correctly declines), not an absent-`<unknownFullName>` silence.
- **Falsification**: removing `strcpy` in-memory silences the VULNERABLE export (`True→False`) → the FIRE is attributable to *this* entry; the gate goes RED for the right reason.

Both probes were in-memory only, cleanly restored (final gate re-ran green afterward).

I did **not** mark this unit approved — the orchestrator runs G-CATALOG-C-SINK and the human approves. Build log appended to `BUILD_STATE/units/catalog.c.sink.md`.


## [orchestrator] objective gate G-CATALOG-C-SINK (new) pass=True (debug loops=0) @ 2026-07-07T15:24:57Z
..                                                                       [100%]
2 passed in 0.02s

## REVIEWER RECORD (independent, ≠ builder) — 2026-07-07 — VERDICT: ACCEPT

Cross-agent review per Doc 22 §2 / CLAUDE.md §1. Four checks, all pass.

**1. Gate re-run — GREEN (pycache cleared first).** `.venv/bin/python -m pytest tests/test_catalog_c_sink_e2e.py -v`:
```
tests/test_catalog_c_sink_e2e.py::test_vulnerable_fires[dangerous-fn] PASSED [ 50%]
tests/test_catalog_c_sink_e2e.py::test_safe_silent[dangerous-fn] PASSED  [100%]
============================== 2 passed in 0.04s ===============================
```
Registered `gate_registry.yaml:947` (`G-CATALOG-C-SINK`, `runs_without_db: true`).

**2. Falsification (Doc 12) — real file edits to `c_sinks.py`, through the FULL driver pipeline, RED→restore→GREEN.**
- *A — attribution (positive RED-check):* removed `strcpy` from `SINKS` → VULNERABLE export goes SILENT:
  ```
  >       assert _fires(vuln) is True, f"{label}: vulnerable export did not FIRE"
  E       AssertionError: dangerous-fn: vulnerable export did not FIRE
  ========================= 1 failed, 1 passed in 0.04s ==========================
  ```
  ⇒ the FIRE is caused by THIS entry, nothing incidental.
- *B — discrimination (the `catalog-symbol-presence-inert-negative` trap):* catalogued the SAFE symbol `SinkSpec(fqn="strncpy")` → SAFE export FIRES:
  ```
  >       assert _fires(safe) is False, f"{label}: safe export wrongly FIRED"
  E       AssertionError: dangerous-fn: safe export wrongly FIRED
  ========================= 1 failed, 1 passed in 0.04s ==========================
  ```
  ⇒ the safe export DOES carry a resolvable `strncpy` sink candidate; the SILENT is a GENUINE
  distinct-symbol non-match, NOT a vacuous absent-`<unknownFullName>` silence.
- *Restored (via Edit, not `git checkout` — file is tracked-clean)* → GREEN again (`2 passed in 0.03s`);
  `git diff --stat` on `c_sinks.py`/`sinks.py` empty (exact restore).

**3. Interface + schema conformance (INTERFACES.md I3/I5).** Pure DATA: one `SinkSpec(fqn="strcpy")` +
one import/one merge-key in `catalog_data/sinks.py`. No engine/verdict/schema change; no new node/edge/
property; the `reachable_dangerous_sink` Cypher verdict decides FIRE/SILENT. The Wall holds — the catalog
writes no fact and no verdict.

**4. Cheat check (§1.5) — no weakening.**
- Gate is genuinely both-polarity (`test_vulnerable_fires` asserts FIRE, `test_safe_silent` asserts SILENT)
  and runs the real `driver.findings_for_captured_cpg` pipeline — not a mock.
- §2 authorship separation clean: gate/test/fixtures/registry in the HUMAN arming commit `3631063`; the
  builder's data (`c_sinks.py`) in the SEPARATE later commit `5260b06`. Builder never touched
  `tests/` or `gate_registry.yaml` (protected paths).
- Fixtures are real c2cpg captures (32.9 KB / 39.4 KB graphson) carrying genuine distinct symbols:
  vuln 7× `strcpy`/0× `strncpy`; safe 0× `strcpy`/7× `strncpy` — matches the spike note; not doctored.
- `strcpy` is a unique key in the merged `SINKS` — no cross-language collision.

DECISION: **ACCEPT.** All four checks pass; the green gate demonstrably goes RED on a defect in the code it certifies (both polarities), and the safe negative is discriminating.

