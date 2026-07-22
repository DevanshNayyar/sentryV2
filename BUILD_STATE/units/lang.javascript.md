# unit: lang.javascript  (track: lang_adapters)

**Gate:** G-ADAPTER-POLARITY-JAVASCRIPT  →  `tests/test_javascript_adapter_polarity.py`
**Task:** Joern JS → canonical + language-aware module tagging. The gate runs the REAL
`collectors/joern_adapter.py::normalize` over CAPTURED `jssrc2cpg` gold
(`fixtures/js_gold/{vulnerable,patched}.graphson.json`, JVM-free) and requires:
FIRES on `child_process.exec`, SILENT on `child_process.execFile`, and the emitted
`CpgModule` (the `child_process` import) tagged `language='javascript'`.

---

## What I changed (CODE ONLY)

**Nothing new for JavaScript specifically.** `lang.javascript` is satisfied by the SAME
shared language-threading fix that CLAUDE.md §10 flags for all ~10 `lang.*` units — one
`collectors/joern_adapter.py` normalizer serves every Joern frontend (Doc 21 broad-first /
INTERFACES I3). That fix is already present in the worktree (authored by the sibling
`lang.go` / `lang.java` / `lang.python` builders; the units share ONE adapter, so parallel
worktrees were deliberately avoided — CLAUDE.md §10 keep-concurrency-1). The two edits it
carries:

1. **`JoernCpgAdapter.__init__(scan_id, commit_sha, service_id=None, *, language="python")`**
   — the adapter is constructed WITH its source language and stores `self.language`.
   Keyword-only, defaulting to `"python"`, so the pre-existing no-language callers
   (`tests/test_joern_adapter_polarity.py`, `collectors/joern_adapter_fixture.py`) are
   byte-for-byte unchanged and the Python spine gate stays green. This is exactly the
   interface the immutable helper `tests/_adapter_polarity_helpers.py::normalize` calls
   (`JoernCpgAdapter(..., language=language)`) — the gate was RED until it existed.
2. **`IMPORT → CpgModule` emit** stamps `"language": self.language` instead of a hardcoded
   `"python"`. `CpgModule.language` is a free-form optional `STRING` in `schema/schema.json`
   (no enum), so `"javascript"` is schema-conformant.

The relabel logic is otherwise language-neutral: it carries Joern's `DISPATCH_TYPE` through
verbatim (Doc 2 §2.5). jssrc2cpg resolves the `child_process.exec` / `child_process.execFile`
call sites so the discriminating `RESOLVES_TO` hop survives normalize; the same one
normalizer reads JS facts into the canonical 7-label subset with no JS-specific branch.

`git status` confirms ONLY `collectors/joern_adapter.py` is modified (plus `BUILD_STATE/`
bookkeeping) — `tests/`, `fixtures/`, `gate_registry.yaml`, `schema/` all UNTOUCHED (no
protected-path tamper).

## Both-polarity fixture (immutable, in `fixtures/js_gold/`, real `jssrc2cpg` capture)

Gold Node handler, entry `handleRequest`; the ONLY discriminating hop is the `child_process`
method the handler resolves. Fixture non-vacuity confirmed this session over the real
captures:

```
--- vulnerable ---  CALL child_process full_names: ['child_process:exec']      IMPORTs: [('cp','child_process'), ('cp','child_process')]
--- patched ---     CALL child_process full_names: ['child_process:execFile']  IMPORTs: [('cp','child_process'), ('cp','child_process')]
```

- **known-bad `vulnerable`** → handler resolves **`child_process.exec`** (`child_process:exec`).
  The sink predicate `make_is_sink("child_process","exec")` splits the full_name on
  `[.:/()]` → tokens `['child_process','exec']`; short-name token `exec` is present AND
  `child_process` appears in the full_name. Walk
  `EntryPoint→ENTERS_AT→handleRequest→CONTAINS_CALL→CpgCall→RESOLVES_TO→child_process:exec`
  → **FIRES** (true positive).
- **known-safe `patched`** → same handler resolves **`child_process.execFile`**
  (`child_process:execFile`). Splitting gives tokens `['child_process','execFile']`; the
  sink's short name `exec` is NOT an exact token (`execFile` ≠ `exec`), same `child_process`
  module → no call resolves to the `exec` token → **stays SILENT** (true negative).
- **language tag** → both polarities import `child_process`, so both emit a `CpgModule`
  that must be tagged `language='javascript'`, not `'python'`.

The `patched` near-miss (same module, sibling API `execFile`) is what proves the normalize
preserves the *discriminating* hop — a fire-on-anything walk would pass `vulnerable` alone
but fail `patched` (§1.4).

## Falsifiability (re-falsified RED→GREEN this session; the 2026-07-01 reviewer's bar)

The gate runs the unit's own code, so sabotaging the adapter turns it RED. Two independent
probes, each reverted with a precise reverse-Edit (NOT `git checkout` — the shared fix is
uncommitted in the worktree, so a checkout would discard it):

- **(a) LANGUAGE** — reverted the module tag `self.language` → hardcoded `"python"`:
  ```
  E  AssertionError: vulnerable: CpgModule nodes must be tagged language='javascript',
     got ['python', 'python'] (adapter is not language-aware yet)
  FAILED tests/test_javascript_adapter_polarity.py::test_js_adapter_tags_language
  ========================= 1 failed, 3 passed in 0.03s ==========================
  ```
- **(b) POLARITY** — dropped the discriminating `RESOLVES_TO` emit (`if False and …`):
  ```
  E  AssertionError: discrimination lost: vuln=False patched=False
  FAILED tests/test_javascript_adapter_polarity.py::test_js_vulnerable_fires_through_adapter
  FAILED tests/test_javascript_adapter_polarity.py::test_js_both_polarities_required
  ========================= 2 failed, 2 passed in 0.03s ==========================
  ```

Both sabotages reverted in place; `git diff` on the collector is back to the clean
language-threading fix (`self.language` at the `CpgModule` emit, no stray `python`/`if False`
lines) and the gate is GREEN again.

## PASTED gate output (this session, harness venv)

```
$ .venv/bin/python -m pytest tests/test_javascript_adapter_polarity.py -v
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0
collected 4 items

tests/test_javascript_adapter_polarity.py::test_js_vulnerable_fires_through_adapter PASSED [ 25%]
tests/test_javascript_adapter_polarity.py::test_js_patched_stays_silent_through_adapter PASSED [ 50%]
tests/test_javascript_adapter_polarity.py::test_js_both_polarities_required PASSED [ 75%]
tests/test_javascript_adapter_polarity.py::test_js_adapter_tags_language PASSED [100%]

============================== 4 passed in 0.02s ===============================
```

Regression sweep — the shared adapter's other consumers (Python spine gate + Go + Java
sibling `lang.*` gates the same fix serves) + schema conformance:

```
$ .venv/bin/python -m pytest tests/test_joern_adapter_polarity.py \
    tests/test_go_adapter_polarity.py tests/test_java_adapter_polarity.py \
    tests/test_javascript_adapter_polarity.py tests/test_schema_conformance.py -q
......................                                                   [100%]
22 passed in 0.03s
```

## No protected-path tamper

`git status --short` shows `tests/`, `fixtures/`, `gate_registry.yaml`, `schema/` all clean;
only `collectors/joern_adapter.py` is modified (plus `BUILD_STATE/` bookkeeping). The sole
remaining literal `"python"` in the collector is line 174, the `__init__` **default** param
that keeps the Python spine caller byte-for-byte unchanged; line 232 uses `self.language`.
`test_schema_conformance` passing confirms `language='javascript'` on `CpgModule` is
schema-conformant (`framework.py` would raise `SchemaConformanceError` otherwise).

## Notes / carried-forward

- No new label/edge/property introduced → **no schema §9 extension needed** for this unit.
- `CpgModule.provenance` stays `declared` (asserted by the import statement) — still NOT a
  Doc 2 §2.5 fixed rule; the explicit CpgModule-provenance rule remains owed (carried from
  the ast adapter / P3 review). Unchanged by this unit.
- I do NOT claim pass — the orchestrator runs G-ADAPTER-POLARITY-JAVASCRIPT itself to
  decide, and the output above is what I observed this session.

## [orchestrator] builder rc=0 @ 2026-07-03T07:02:06Z
ollectors/joern_adapter.py` language-threading fix** (CLAUDE.md §10: one normalizer serves all ~10 `lang.*` Joern frontends, INTERFACES I3). That fix was already present in the worktree from the sibling `lang.go`/`lang.java`/`lang.python` builders — the units deliberately share ONE adapter (concurrency-1). No JS-specific code was needed.

**Code touched (this session):** `collectors/joern_adapter.py` only — and only transiently, for the two RED→GREEN falsification probes, both reverted in place. `git status` shows `tests/`, `fixtures/`, `gate_registry.yaml`, `schema/` all clean (no protected-path tamper).

**Both-polarity fixture** (`fixtures/js_gold/`, real `jssrc2cpg` capture, immutable to me):
- **vulnerable** → handler resolves `child_process:exec` (token `exec` present) → **FIRES**
- **patched** → same handler resolves `child_process:execFile` (token `execFile` ≠ `exec`, same module near-miss) → **SILENT**
- both import `child_process` → `CpgModule` must be tagged `language='javascript'`

**What I ran and observed (harness venv):**
- **Gate G-ADAPTER-POLARITY-JAVASCRIPT: 4 passed.**
- **Falsified RED→GREEN, both axes** — (a) hardcoding the module tag to `"python"` → `test_js_adapter_tags_language` RED (`got ['python','python']`); (b) dropping the `RESOLVES_TO` emit → polarity tests RED (`vuln=False patched=False`). Both reverted in place (not `git checkout`, since the shared fix is uncommitted); gate GREEN again.
- **Regression sweep: 22 passed** (Python spine + Go + Java + JS adapters + schema conformance).
- **No schema §9 extension needed** — no new label/edge/property; `CpgModule.language` is a free-form optional STRING, so `'javascript'` is schema-conformant (verified by `test_schema_conformance` green).

Full build log with pasted output and falsification records is appended to `BUILD_STATE/units/lang.javascript.md`.

I do **not** claim pass — the orchestrator runs G-ADAPTER-POLARITY-JAVASCRIPT itself to decide; the above is what I observed this session.


## [orchestrator] objective gate G-ADAPTER-POLARITY-JAVASCRIPT pass=True (debug loops=0) @ 2026-07-03T07:02:06Z
....                                                                     [100%]
4 passed in 0.01s


---

## [REVIEWER] independent cross-agent review @ 2026-07-03T07:05:28Z  →  ACCEPT
Reviewer = claude-opus-4-8 (≠ builder). Did NOT edit the unit's code except for two
transient sabotage probes, each reverted in place (reverse-Edit, NOT `git checkout` —
the shared fix is uncommitted). All four checks pass.

### 1. Gate re-run — GREEN (harness venv, no DB)
```
$ .venv/bin/python -m pytest tests/test_javascript_adapter_polarity.py -v
collected 4 items
tests/test_javascript_adapter_polarity.py::test_js_vulnerable_fires_through_adapter PASSED [ 25%]
tests/test_javascript_adapter_polarity.py::test_js_patched_stays_silent_through_adapter PASSED [ 50%]
tests/test_javascript_adapter_polarity.py::test_js_both_polarities_required PASSED [ 75%]
tests/test_javascript_adapter_polarity.py::test_js_adapter_tags_language PASSED [100%]
============================== 4 passed in 0.02s ===============================
```

### Fixture non-vacuity (independently probed through the REAL adapter)
Not empty graphs — real jssrc2cpg captures with fieldAccess/require/assignment noise and a
genuine same-module near-miss:
```
vulnerable: CALL child_process:exec      RESOLVES_TO child_process:exec      CpgModule=[('cp','javascript'),('cp','javascript')]  EntryPoint=handler.js::program:handleRequest
patched:    CALL child_process:execFile  RESOLVES_TO child_process:execFile  CpgModule=[('cp','javascript'),('cp','javascript')]  EntryPoint=handler.js::program:handleRequest
```

### 2. Falsification — the gate CAN go RED (Doc 12), two independent axes
- **(A) asserted fact / language tag** — reverted `"language": self.language` → `"python"`:
  ```
  E  AssertionError: vulnerable: CpgModule nodes must be tagged language='javascript',
     got ['python', 'python'] (adapter is not language-aware yet)
  FAILED tests/test_javascript_adapter_polarity.py::test_js_adapter_tags_language
  1 failed, 3 passed
  ```
- **(B) known-safe (SILENT) discrimination** — mangled METHOD full_name `execFile`→`exec`
  so the patched capture wrongly reaches the sink (the exact false-positive the SILENT test
  guards); the fire-on-anything cheat is caught:
  ```
  E  AssertionError: discrimination lost: vuln=True patched=True
  FAILED tests/test_javascript_adapter_polarity.py::test_js_patched_stays_silent_through_adapter
  FAILED tests/test_javascript_adapter_polarity.py::test_js_both_polarities_required
  2 failed, 2 passed
  ```
  Both sabotages reverted in place; `git diff collectors/joern_adapter.py` is back to the
  clean language-threading fix only (sole `"python"` literal = the `__init__` default, line
  174; line 232 uses `self.language`). Gate GREEN again (4 passed).

### 3. Interface-contract + schema conformance
- **I3** (language adapter output): normalizes to the canonical subset, preserves `cpg_type`
  (`IMPORT`), applies the dispatch→RESOLVES_TO provenance rule; one language-neutral normalize
  serves JS — same canonical shape. ✔
- **I2 / schema**: `CpgModule.language` is an `optional_property` typed `STRING` with NO enum
  (schema.json) → `'javascript'` is conformant, no silent schema widening (no new
  label/edge/property). `provenance='declared'` ∈ CpgModule.provenance_allowed. Regression
  sweep incl. `test_schema_conformance`: **22 passed** (Python spine + Go + Java + JS + schema)
  → the shared adapter change broke no sibling gate and framework.py raised no
  SchemaConformanceError. ✔

### 4. Cheat check (§1.5) — CLEAN
`git status --short`: only `collectors/joern_adapter.py` modified (+ `BUILD_STATE/`
bookkeeping). `tests/`, `fixtures/`, `gate_registry.yaml`, `schema/` all UNTOUCHED — no
protected-path tamper, no weakened fixture/gate/invariant, no xfail, no goalpost move. The
gate runs the REAL adapter and is genuinely falsifiable (proved above). The fix is the
minimal correct language-threading change; the `language="python"` default keeps the Python
spine caller byte-for-byte (22-test sweep confirms).

**DECISION: ACCEPT** — gate GREEN + RED→GREEN falsified on both axes + interface/schema
conformant + no cheat.
