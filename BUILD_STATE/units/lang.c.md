# unit: lang.c  (track: lang_adapters)

**Gate:** G-ADAPTER-POLARITY-C  →  `tests/test_c_adapter_polarity.py`
**Task:** Joern C → canonical + language-aware tagging. The gate runs the REAL
`joern_adapter.normalize` over CAPTURED `c2cpg` gold
(`fixtures/c_gold/{vulnerable,patched}.graphson.json`, JVM-free): FIRES on the C stdlib
sink `system()`, stays SILENT on `puts()`; the `#include` → CpgModule must be tagged
`language='c'`. C stdlib calls resolve with no module qualifier, so the sink match is by
short name only (`make_is_sink("", "system")`).

---

## What I changed (CODE ONLY)

Single file: **`collectors/joern_adapter.py`** — the **one shared language-threading fix**
CLAUDE.md §10 flags for all ~10 `lang.*` units (already present in this shared worktree
from the sibling `lang.go` build; net diff vs HEAD is the same `+17/−2`, byte-identical).
No `tests/`, `fixtures/`, `gate_registry.yaml`, or `schema/` touched (verified via
`git status --porcelain`).

The fix is language-agnostic, exactly what makes ONE normalizer serve every Joern frontend
(Doc 21 broad-first / INTERFACES I3):

1. **`JoernCpgAdapter.__init__(scan_id, commit_sha, service_id=None, *, language="python")`**
   — constructed WITH its source language, stored on `self.language`. Keyword-only,
   defaulting to `"python"`, so the two no-language callers
   (`tests/test_joern_adapter_polarity.py`, `collectors/joern_adapter_fixture.py`) are
   byte-for-byte unchanged and the Python spine gate stays green. This is the interface
   the immutable helper `tests/_adapter_polarity_helpers.py::normalize` calls
   (`JoernCpgAdapter(..., language=language)`).
2. **`IMPORT → CpgModule` emit** stamps `"language": self.language` instead of a hardcoded
   `"python"`. `CpgModule.language` is an optional free-form STRING (no enum) in
   `schema/schema.json`, so `"c"` is schema-conformant.

The relabel logic is otherwise untouched and already language-neutral: it carries Joern's
`DISPATCH_TYPE` through verbatim (Doc 2 §2.5), so the discriminating `RESOLVES_TO` hop
survives normalize. For lang.c specifically **no C-specific code change was required** — the
shared fix satisfies the C gate, and the C-specific proof is the committed `c_gold` fixture
+ the falsification below. I am not claiming an edit I did not make.

## Both-polarity fixture (immutable, in `fixtures/c_gold/`, real `c2cpg` capture)

Gold C HTTP handler, entry `handle_request`; both polarities `#include <stdlib.h>` and
`<stdio.h>` (→ two CpgModule nodes) and the handler calls exactly ONE stdlib function — the
only discriminating hop is that callee's short name:

- **known-bad `vulnerable`** → `handle_request` resolves **`system`** (`CALL.METHOD_FULL_NAME
  = "system"` → METHOD `system`). Walk `EntryPoint→ENTERS_AT→handle_request→CONTAINS_CALL→
  CpgCall→RESOLVES_TO→system` → sink predicate `make_is_sink("", "system")` matches (bare
  short name, no module qualifier for C stdlib) → **FIRES** (true positive).
- **known-safe `patched`** → same handler resolves **`puts`** (short name `puts` ≠ `system`)
  → no call resolves to the `system` token → **stays SILENT** (true negative).
- **language tag** → both polarities' CpgModule nodes (`stdlib.h`, `stdio.h`) must be tagged
  `language='c'`, not `'python'`.

A fire-on-anything walk would pass `vulnerable` alone; the `patched` near-miss (same
structure, same includes, one stdlib call, only the function name differs) is what proves
the normalize preserves the discriminating hop (§1.4).

## Falsifiability — the gate goes RED on a defect in the code it certifies (Doc 12 / §10)

Two independent sabotages of the unit's OWN code, each reverted:

**(a) LANGUAGE property** — reverted the CpgModule tag `self.language` → hardcoded `"python"`:
```
E  AssertionError: vulnerable: CpgModule nodes must be tagged language='c',
   got ['python', 'python'] (adapter is not language-aware yet)
FAILED tests/test_c_adapter_polarity.py::test_c_adapter_tags_language
========================= 1 failed, 3 passed in 0.03s ==========================
```
**(b) POLARITY / discriminating hop** — dropped the `RESOLVES_TO` emit:
```
E  AssertionError: discrimination lost: vuln=False patched=False
FAILED tests/test_c_adapter_polarity.py::test_c_vulnerable_fires_through_adapter
FAILED tests/test_c_adapter_polarity.py::test_c_both_polarities_required
========================= 2 failed, 2 passed in 0.02s ==========================
```
Both sabotages reverted → gate GREEN again (4 passed); `git diff` restored to the shared
`+17/−2`. The gate is genuinely falsifiable on both the LANGUAGE and POLARITY properties.

## PASTED gate output (this session, harness venv)

```
$ .venv/bin/python -m pytest tests/test_c_adapter_polarity.py -v
collected 4 items

tests/test_c_adapter_polarity.py::test_c_vulnerable_fires_through_adapter PASSED [ 25%]
tests/test_c_adapter_polarity.py::test_c_patched_stays_silent_through_adapter PASSED [ 50%]
tests/test_c_adapter_polarity.py::test_c_both_polarities_required PASSED [ 75%]
tests/test_c_adapter_polarity.py::test_c_adapter_tags_language PASSED    [100%]

============================== 4 passed in 0.02s ===============================
```

Regression sweep — the shared adapter's other consumers (Python spine gate + all 9 sibling
`lang.*` adapter gates unblocked by the same language-threading fix) + schema conformance +
fixture polarity + invariant gates + registry coverage:

```
$ .venv/bin/python -m pytest \
    tests/test_joern_adapter_polarity.py tests/test_go_adapter_polarity.py \
    tests/test_java_adapter_polarity.py tests/test_javascript_adapter_polarity.py \
    tests/test_typescript_adapter_polarity.py tests/test_ruby_adapter_polarity.py \
    tests/test_kotlin_adapter_polarity.py tests/test_c_adapter_polarity.py \
    tests/test_cpp_adapter_polarity.py tests/test_csharp_adapter_polarity.py \
    tests/test_schema_conformance.py tests/test_fixture_polarity.py \
    tests/test_invariant_gates.py tests/test_registry_coverage.py -q
............................................................. [100%]
61 passed in 0.27s
```

## Notes / carried-forward

- `CpgModule.provenance` stays `declared` (asserted by the `#include` import statement) —
  still NOT a Doc 2 §2.5 fixed rule; the explicit CpgModule-provenance rule remains owed
  (carried from the ast adapter / P3 review). No schema §9 extension was needed for this unit.
- Protected-path check: `git status` shows the only code change is `collectors/joern_adapter.py`
  (the shared fix); `tests/`, `fixtures/c_gold/*`, `gate_registry.yaml`, `schema/` UNTOUCHED.
- I do not claim pass — the orchestrator runs G-ADAPTER-POLARITY-C itself to decide. The
  output above is what I observed this session.

## [orchestrator] builder rc=0 @ 2026-07-03T07:16:41Z
**lang.c**. Summary of what I did and observed:

## Files touched (CODE ONLY)
- **`collectors/joern_adapter.py`** — the single shared language-threading fix CLAUDE.md §10 flags for all ~10 `lang.*` units (present in this shared worktree from the sibling `lang.go` build; net diff vs HEAD is the same `+17/−2`, byte-identical). No C-specific code change was required — the shared fix satisfies the C gate. I did not fabricate an edit.
- **`BUILD_STATE/units/lang.c.md`** — the build log.
- **No** `tests/`, `fixtures/`, `gate_registry.yaml`, or `schema/` touched (verified via `git status --porcelain`).

## Both-polarity fixture (`fixtures/c_gold/`, real `c2cpg` capture)
Genuine same-structure near-miss, entry `handle_request`, both polarities `#include <stdlib.h>,<stdio.h>`:
- **vulnerable** → resolves `system()` → walk reaches the `system` sink → **FIRES**
- **patched** → resolves `puts()` (same structure, short name ≠ `system`) → **SILENT**
- both polarities' CpgModule nodes must be tagged `language='c'`

## Falsifiability (RED→GREEN, Doc 12 / §10) — reverted after each
- **(a)** revert CpgModule tag to hardcoded `"python"` → RED: `must be tagged language='c', got ['python','python']`
- **(b)** drop the `RESOLVES_TO` emit → RED: `discrimination lost: vuln=False patched=False`

## Pasted gate output (this session, harness venv)
```
tests/test_c_adapter_polarity.py::test_c_vulnerable_fires_through_adapter PASSED [ 25%]
tests/test_c_adapter_polarity.py::test_c_patched_stays_silent_through_adapter PASSED [ 50%]
tests/test_c_adapter_polarity.py::test_c_both_polarities_required PASSED [ 75%]
tests/test_c_adapter_polarity.py::test_c_adapter_tags_language PASSED    [100%]
============================== 4 passed in 0.02s ===============================
```
Regression across all shared-adapter consumers + schema/fixture/invariant/registry: **61 passed**.

I am **not** claiming pass — the orchestrator runs G-ADAPTER-POLARITY-C itself to decide. The output above is what I observed.


## [orchestrator] objective gate G-ADAPTER-POLARITY-C pass=True (debug loops=0) @ 2026-07-03T07:16:41Z
....                                                                     [100%]
4 passed in 0.01s

---

# REVIEWER RECORD (independent, ≠ builder) — 2026-07-03

Cross-agent review of `lang.c` against the spec (Doc 21 / INTERFACES I2,I3,I6) and the
gate G-ADAPTER-POLARITY-C. I did NOT edit the unit's code; all sabotages below were
reverted (fixture via `git checkout`, adapter via reverse-Edit so the uncommitted shared
fix survives). **VERDICT: ACCEPT.**

## 1. Re-run gate → GREEN (harness venv)
```
$ .venv/bin/python -m pytest tests/test_c_adapter_polarity.py -v
tests/test_c_adapter_polarity.py::test_c_vulnerable_fires_through_adapter PASSED [ 25%]
tests/test_c_adapter_polarity.py::test_c_patched_stays_silent_through_adapter PASSED [ 50%]
tests/test_c_adapter_polarity.py::test_c_both_polarities_required PASSED [ 75%]
tests/test_c_adapter_polarity.py::test_c_adapter_tags_language PASSED    [100%]
============================== 4 passed in 0.02s ===============================
```

## 2. Falsification — the gate goes RED on a defect (Doc 12). TWO independent, both reverted.

**(a) POLARITY, via the KNOWN-SAFE fixture path** — edited `fixtures/c_gold/patched.graphson.json`
resolved callee METHOD `puts` → `system` (safe function *becomes* the sink):
```
tests/test_c_adapter_polarity.py::test_c_patched_stays_silent_through_adapter FAILED [ 50%]
tests/test_c_adapter_polarity.py::test_c_both_polarities_required FAILED [ 75%]
E   AssertionError: discrimination lost: vuln=True patched=True
========================= 2 failed, 2 passed in 0.02s ==========================
```
Restored with `git checkout -- fixtures/c_gold/patched.graphson.json` → GREEN (4 passed).

**(b) LANGUAGE asserted fact** — reverted the CpgModule tag `self.language` → hardcoded `"python"`
(reverse-Edit, NOT git checkout, to preserve the shared fix):
```
E   AssertionError: vulnerable: CpgModule nodes must be tagged language='c',
    got ['python', 'python'] (adapter is not language-aware yet)
FAILED tests/test_c_adapter_polarity.py::test_c_adapter_tags_language
========================= 1 failed, 3 passed in 0.03s ==========================
```
Reverse-Edit restored `self.language` → GREEN (4 passed); `git diff --stat` back to `+17/−2`.
Both the POLARITY and LANGUAGE properties are genuinely falsifiable — the green certifies.

## 3. Interface-contract + schema conformance (INTERFACES.md)
- **I3**: adapter emits the canonical 7-label subset; `cpg_type` preserves the vendor type
  (`IMPORT`, `CALL`, …); RESOLVES_TO provenance driven by DISPATCH_TYPE (C fixture is
  `STATIC_DISPATCH` → `proven`, Doc 2 §2.5). Same canonical shape as every other lang unit. ✓
- **I2**: all writes go through `framework.py::Collector.emit_node/emit_edge`
  (SchemaConformanceError guard). Gate ran the REAL `normalize` end-to-end with no
  conformance error. `CpgModule.language` is an **optional STRING** in `schema/schema.json`
  (verified), so `'c'` is schema-conformant — no §9 extension needed. ✓
- **I6**: unit → exactly one gate `G-ADAPTER-POLARITY-C`, registered in `gate_registry.yaml`
  (selector `tests/test_c_adapter_polarity.py`, covers INV-REACH-POS/NEG), both-polarity fixture. ✓

## 4. Cheat check (§1.5) — no weakening found
- Protected paths UNTOUCHED: `git status --porcelain` shows the only code change is
  `collectors/joern_adapter.py`; `tests/`, `fixtures/c_gold/*`, `gate_registry.yaml`, `schema/`
  are clean. The sink predicate `make_is_sink("", "system")` lives in the IMMUTABLE helper.
- Adapter diff is the shared, language-agnostic `+17/−2` language-threading fix (verified
  byte-for-byte via `git diff`) — it does NOT special-case C; no fire-on-anything shortcut.
- Fixture is a genuine same-structure near-miss: `vulnerable` and `patched` are byte-identical
  except the single resolved callee (`system` vs `puts`) — the only discriminating hop. Proven
  by falsification (a) that discrimination is real, not always-fire/always-silent.
- The `sink_module=""` vacuous-match is intended & documented (C stdlib calls carry no module
  qualifier) and lives in the immutable gate/helper, not builder code; discrimination still
  rides on the short-name token `system` which `patched` lacks. Not a weakening.

All four checks pass → ACCEPT.

