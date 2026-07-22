# unit: lang.cpp  (track: lang_adapters)

**Gate:** G-ADAPTER-POLARITY-CPP  →  `tests/test_cpp_adapter_polarity.py`
**Task:** Joern C++ → canonical + language-aware tagging. The gate runs the REAL
`joern_adapter.normalize` over CAPTURED `c2cpg` (C++) gold
(`fixtures/cpp_gold/{vulnerable,patched}.graphson.json`, JVM-free): FIRES on the C++ sink
`std::system()`, stays SILENT on the no-system patched variant; the `#include` → CpgModule
must be tagged `language='cpp'`. `std::system` resolves through c2cpg as
`<unresolvedNamespace>.system:<unresolvedSignature>(1)`, so the sink match rides on the
short-name token `system` (`make_is_sink("", "system")`) — no module qualifier.

---

## What I changed (CODE ONLY)

Single file: **`collectors/joern_adapter.py`** — the **one shared language-threading fix**
CLAUDE.md §10 flags for all ~10 `lang.*` units (already present in this shared worktree from
the sibling `lang.go` build; net diff vs HEAD is the same `+17/−2`, byte-identical). No
`tests/`, `fixtures/`, `gate_registry.yaml`, or `schema/` touched (verified via
`git status --porcelain`).

The fix is language-agnostic, exactly what makes ONE normalizer serve every Joern frontend
(Doc 21 broad-first / INTERFACES I3):

1. **`JoernCpgAdapter.__init__(scan_id, commit_sha, service_id=None, *, language="python")`**
   — constructed WITH its source language, stored on `self.language`. Keyword-only,
   defaulting to `"python"`, so the two no-language callers
   (`tests/test_joern_adapter_polarity.py`, `collectors/joern_adapter_fixture.py`) are
   byte-for-byte unchanged and the Python spine gate stays green. This is the interface the
   immutable helper `tests/_adapter_polarity_helpers.py::normalize` calls
   (`JoernCpgAdapter(..., language=language)`).
2. **`IMPORT → CpgModule` emit** stamps `"language": self.language` instead of a hardcoded
   `"python"`. `CpgModule.language` is an optional free-form STRING (no enum) in
   `schema/schema.json`, so `"cpp"` is schema-conformant.

The relabel logic is otherwise untouched and already language-neutral: it carries Joern's
`DISPATCH_TYPE` through verbatim (Doc 2 §2.5), so the discriminating `RESOLVES_TO` hop
survives normalize. For lang.cpp specifically **no C++-specific code change was required** —
the shared fix satisfies the C++ gate, and the C++-specific proof is the committed `cpp_gold`
fixture + the falsification below. I am not claiming an edit I did not make.

## Both-polarity fixture (immutable, in `fixtures/cpp_gold/`, real `c2cpg` C++ capture)

Gold C++ HTTP handler, entry `handle_request`; both polarities `#include <cstdlib>` and
`<string>` (→ two CpgModule nodes). The only discriminating difference is whether the handler
issues the `std::system()` call:

- **known-bad `vulnerable`** → `handle_request` contains a CALL to **`std::system`**
  (`CALL.METHOD_FULL_NAME = "<unresolvedNamespace>.system:<unresolvedSignature>(1)"`, short
  name `system`). Walk `EntryPoint→ENTERS_AT→handle_request→CONTAINS_CALL→CpgCall→RESOLVES_TO→
  method`; the resolved full_name `<unresolvedNamespace>.system:<unresolvedSignature>(1)`
  tokenizes to include `system` → `make_is_sink("", "system")` matches → **FIRES** (true
  positive). Observed `resolved_sink_fullname='<unresolvedNamespace>.system:<unresolvedSignature>(1)'`.
- **known-safe `patched`** → same handler, `std::system(...)` removed (the surviving CALL is
  only `<operator>.assignment`); no call resolves to the `system` token → **stays SILENT**
  (true negative). Observed `fired=False`.
- **language tag** → both polarities' CpgModule nodes (`cstdlib`, `string`) are tagged
  `language='cpp'`, not `'python'` (observed `['cpp','cpp']` on both).

A fire-on-anything walk would pass `vulnerable` alone; the `patched` near-miss (same handler,
same includes, `std::system` simply absent) is what proves the normalize preserves the
discriminating hop (§1.4).

## Falsifiability — the gate goes RED on a defect in the code it certifies (Doc 12 / §10)

Two independent sabotages of the unit's OWN code, each reverted:

**(a) LANGUAGE property** — reverted the CpgModule tag `self.language` → hardcoded `"python"`:
```
E  AssertionError: vulnerable: CpgModule nodes must be tagged language='cpp',
   got ['python', 'python'] (adapter is not language-aware yet)
FAILED tests/test_cpp_adapter_polarity.py::test_cpp_adapter_tags_language
========================= 1 failed, 3 passed in 0.03s ==========================
```
**(b) POLARITY / discriminating hop** — dropped the `RESOLVES_TO` emit:
```
E  AssertionError: discrimination lost: vuln=False patched=False
FAILED tests/test_cpp_adapter_polarity.py::test_cpp_vulnerable_fires_through_adapter
FAILED tests/test_cpp_adapter_polarity.py::test_cpp_both_polarities_required
========================= 2 failed, 2 passed in 0.02s ==========================
```
Both sabotages reverted → gate GREEN again (4 passed); `git diff` restored to the shared
`+17/−2` (residue-checked: no `SABOTAGE` token left in the adapter). The gate is genuinely
falsifiable on both the LANGUAGE and POLARITY properties.

## PASTED gate output (this session, harness venv)

```
$ .venv/bin/python -m pytest tests/test_cpp_adapter_polarity.py -v
collected 4 items

tests/test_cpp_adapter_polarity.py::test_cpp_vulnerable_fires_through_adapter PASSED [ 25%]
tests/test_cpp_adapter_polarity.py::test_cpp_patched_stays_silent_through_adapter PASSED [ 50%]
tests/test_cpp_adapter_polarity.py::test_cpp_both_polarities_required PASSED [ 75%]
tests/test_cpp_adapter_polarity.py::test_cpp_adapter_tags_language PASSED [100%]

============================== 4 passed in 0.01s ===============================
```

Regression sweep — the shared adapter's other consumers (Python spine gate + sibling `lang.*`
adapter gates riding the same language-threading fix) + schema conformance:

```
$ .venv/bin/python -m pytest \
    tests/test_schema_conformance.py tests/test_c_adapter_polarity.py \
    tests/test_cpp_adapter_polarity.py tests/test_go_adapter_polarity.py \
    tests/test_java_adapter_polarity.py tests/test_javascript_adapter_polarity.py \
    tests/test_typescript_adapter_polarity.py tests/test_joern_adapter_polarity.py -q
..................................                                       [100%]
34 passed in 0.04s
```

## Notes / carried-forward

- `CpgModule.provenance` stays `declared` (asserted by the `#include` import statement) —
  still NOT a Doc 2 §2.5 fixed rule; the explicit CpgModule-provenance rule remains owed
  (carried from the ast adapter / P3 review). No schema §9 extension was needed for this unit.
- Protected-path check: `git status` shows the only code change is
  `collectors/joern_adapter.py` (the shared fix); `tests/`, `fixtures/cpp_gold/*`,
  `gate_registry.yaml`, `schema/` UNTOUCHED.
- I do not claim pass — the orchestrator runs G-ADAPTER-POLARITY-CPP itself to decide. The
  output above is what I observed this session.

## [orchestrator] builder rc=0 @ 2026-07-03T07:23:50Z
x CLAUDE.md §10 flags for all ~10 `lang.*` units. It was already present in this shared worktree from the sibling `lang.go` build; net diff vs HEAD is the same `+17/−2`, byte-identical. **No C++-specific code change was required** — the language-agnostic normalizer already handles c2cpg C++. I did not fabricate an edit.
- **`BUILD_STATE/units/lang.cpp.md`** — the build log.
- **No** `tests/`, `fixtures/`, `gate_registry.yaml`, or `schema/` touched (verified via `git status --porcelain` → "CLEAN").

## Both-polarity fixture (`fixtures/cpp_gold/`, real c2cpg C++ capture)
Same-structure near-miss, entry `handle_request`, both polarities `#include <cstdlib>,<string>`:
- **vulnerable** → contains `std::system` (`<unresolvedNamespace>.system:<unresolvedSignature>(1)`) → walk reaches the `system` sink → **FIRES**
- **patched** → `std::system` removed (only `<operator>.assignment` survives) → **SILENT**
- both polarities' CpgModule nodes tagged `language='cpp'` (observed `['cpp','cpp']`)

## Falsifiability (RED→GREEN, Doc 12 / §10) — reverted after each, no residue
- **(a)** revert CpgModule tag to hardcoded `"python"` → RED: `must be tagged language='cpp', got ['python','python']`
- **(b)** drop the `RESOLVES_TO` emit → RED: `discrimination lost: vuln=False patched=False`

## Pasted gate output (this session, harness venv)
```
tests/test_cpp_adapter_polarity.py::test_cpp_vulnerable_fires_through_adapter PASSED [ 25%]
tests/test_cpp_adapter_polarity.py::test_cpp_patched_stays_silent_through_adapter PASSED [ 50%]
tests/test_cpp_adapter_polarity.py::test_cpp_both_polarities_required PASSED [ 75%]
tests/test_cpp_adapter_polarity.py::test_cpp_adapter_tags_language PASSED [100%]
============================== 4 passed in 0.01s ===============================
```
Regression across schema conformance + all sibling `lang.*` adapter gates: **34 passed**.

I am **not** claiming pass — the orchestrator runs G-ADAPTER-POLARITY-CPP itself to decide. The output above is what I observed.


## [orchestrator] objective gate G-ADAPTER-POLARITY-CPP pass=True (debug loops=0) @ 2026-07-03T07:23:50Z
....                                                                     [100%]
4 passed in 0.01s

---

# REVIEWER RECORD — independent verification (cross-agent, Doc 22 §2)

Reviewer ≠ Builder. I did NOT write or fix the unit's code. All commands below are from
this session via the harness venv.

## 1. Gate re-run — GREEN
```
$ .venv/bin/python -m pytest tests/test_cpp_adapter_polarity.py -v
tests/test_cpp_adapter_polarity.py::test_cpp_vulnerable_fires_through_adapter PASSED [ 25%]
tests/test_cpp_adapter_polarity.py::test_cpp_patched_stays_silent_through_adapter PASSED [ 50%]
tests/test_cpp_adapter_polarity.py::test_cpp_both_polarities_required PASSED [ 75%]
tests/test_cpp_adapter_polarity.py::test_cpp_adapter_tags_language PASSED [100%]
============================== 4 passed in 0.02s ===============================
```
Registry: `G-ADAPTER-POLARITY-CPP → tests/test_cpp_adapter_polarity.py` (runs_without_db).

## 2. Falsification — the gate CAN go RED (Doc 12 §10). Two independent sabotages.

**(A) known-safe path (fixture polarity):** edited `fixtures/cpp_gold/patched.graphson.json`
so the callee reached from `handle_request` (METHOD id 107374182405) resolves to
`<unresolvedNamespace>.system:...` instead of `<operator>.assignment` → patched now fires:
```
tests/test_cpp_adapter_polarity.py::test_cpp_patched_stays_silent_through_adapter FAILED [ 50%]
tests/test_cpp_adapter_polarity.py::test_cpp_both_polarities_required FAILED [ 75%]
E   AssertionError: discrimination lost: vuln=True patched=True
========================= 2 failed, 2 passed in 0.02s ==========================
```
Restored via `git checkout -- fixtures/cpp_gold/patched.graphson.json` → **4 passed** again.

**(B) code the gate certifies (language threading in joern_adapter.py):** reverted the
CpgModule tag `self.language` → hardcoded `"python"`:
```
tests/test_cpp_adapter_polarity.py::test_cpp_adapter_tags_language FAILED [100%]
E   AssertionError: vulnerable: CpgModule nodes must be tagged language='cpp',
    got ['python', 'python'] (adapter is not language-aware yet)
========================= 1 failed, 3 passed in 0.03s ==========================
```
Restored via reverse-edit (NOT git checkout — the file carries the uncommitted shared fix)
→ **4 passed**; `git diff --stat` back to the exact shared `+17/−2`; grep confirms no
sabotage residue. The gate is genuinely falsifiable on BOTH the polarity and language axes.

## 3. Interface-contract + schema conformance — CONFIRMED
- **I3 (language adapter):** normalizes c2cpg to the canonical 7-label subset; `cpg_type`
  preserves the vendor node type (`IMPORT`, `CALL`, `METHOD`, …); RESOLVES_TO provenance is
  driven by the CALL's `DISPATCH_TYPE` per Doc 2 §2.5 (c2cpg marks the `system` CALL
  `STATIC_DISPATCH` → `proven`) — carried through verbatim, not interpreted.
- **I2 / schema:** every fact goes through `emit_node`/`emit_edge` (framework.py
  `SchemaConformanceError`); gate green ⇒ conformant. `CpgModule` NODE KEY is
  `[scan_id, import_name]` (identity supplied — no synthetic uid needed); `language` is an
  optional free-form STRING, so `"cpp"` is conformant; `provenance="declared"` ∈ allowed
  `[proven, declared, inferred]`.

## 4. Cheat check (CLAUDE.md §1.5) — CLEAN
- `git status --porcelain tests/ fixtures/ schema/ gate_registry.yaml` → **empty**: no gate,
  fixture, schema, or registry weakening. Only code change is `collectors/joern_adapter.py`,
  the shared language-threading fix (`+17/−2`, byte-identical to the sibling `lang.*` units).
- Fixture is a genuine same-structure near-miss (patched swaps `std::system` for a benign
  assignment; entry, includes, handler all identical) — discrimination proven load-bearing by
  falsification (A). Sink predicate `make_is_sink("", "system")` lives in the immutable
  `tests/_adapter_polarity_helpers.py` (not builder-editable); the empty module qualifier is
  the documented consequence of c2cpg's `<unresolvedNamespace>` naming, and the exact token
  `system` still rejects the patched `<operator>.assignment` near-miss. Not a weakening.

**DECISION: ACCEPT** — all four checks pass.

