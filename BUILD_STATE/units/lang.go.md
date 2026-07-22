# unit: lang.go  (track: lang_adapters)

**Gate:** G-ADAPTER-POLARITY-GO  →  `tests/test_go_adapter_polarity.py`
**Task:** Joern Go → canonical + language-aware module tagging. Generalize the
`joern_adapter` off its hardcoded `python` so ONE normalizer serves every Joern
frontend (Doc 21 broad-first / INTERFACES I3). The gate runs the REAL adapter over
CAPTURED `gosrc2cpg` gold (`fixtures/go_gold/{vulnerable,patched}.graphson.json`,
JVM-free).

---

## What I changed (CODE ONLY)

Single file: **`collectors/joern_adapter.py`** (+17/−2). No `tests/`, `fixtures/`,
`gate_registry.yaml`, or `schema/` touched (verified via `git status`).

Two edits, both minimal and language-agnostic:

1. **`JoernCpgAdapter.__init__(scan_id, commit_sha, service_id=None, *, language="python")`**
   — the adapter is now constructed WITH its source language and stores it on
   `self.language`. Keyword-only, defaulting to `"python"`, so the two existing
   no-language callers (`tests/test_joern_adapter_polarity.py`,
   `collectors/joern_adapter_fixture.py`) are byte-for-byte unchanged and the Python
   spine gate stays green. This is the interface the immutable helper
   `tests/_adapter_polarity_helpers.py::normalize` already calls
   (`JoernCpgAdapter(..., language=language)`) — RED until it existed.

2. **`IMPORT → CpgModule` emit** now stamps `"language": self.language` instead of the
   hardcoded `"language": "python"`. `language` is a free-form optional STRING on
   `CpgModule` in `schema/schema.json` (no enum), so `"go"` is schema-conformant.

The relabel logic itself is untouched and already language-neutral: it carries Joern's
`DISPATCH_TYPE` through verbatim (Doc 2 §2.5), so Go's `STATIC_DISPATCH` calls resolve
with `provenance=proven` and the discriminating `RESOLVES_TO` hop survives normalize.
This is the shared fix CLAUDE.md §10 flags for all ~10 `lang.*` units.

## Both-polarity fixture (immutable, in `fixtures/go_gold/`, real `joern-parse --language golang`)

Gold Go HTTP service, entry `handleRequest`; the ONLY discriminating hop is the callee
the handler resolves in module `os/exec`:

- **known-bad `vulnerable`** → handler resolves **`os/exec.Command`** (short name
  `Command`). Walk `EntryPoint→ENTERS_AT→handleRequest→CONTAINS_CALL→CpgCall→RESOLVES_TO
  →os/exec.Command` → sink predicate `make_is_sink("exec","Command")` matches → **FIRES**
  (true positive).
- **known-safe `patched`** → same handler resolves **`os/exec.LookPath`** (short name
  `LookPath` ≠ `Command`, same module) → no call resolves to the `Command` token →
  **stays SILENT** (true negative).
- **language tag** → both polarities' `CpgModule` nodes (`net/http`, `os/exec`) must be
  tagged `language='go'`, not `'python'`.

A fire-on-anything walk would pass `vulnerable` alone; the `patched` near-miss is what
proves the normalize preserves the discriminating hop (§1.4).

## Falsifiability (re-falsified RED→GREEN this session; the 2026-07-01 reviewer's bar)

The gate runs the unit's own code, so sabotaging it turns it RED:

- Revert the module tag to hardcoded `"python"` → `test_go_adapter_tags_language`
  FAILS: `CpgModule nodes must be tagged language='go', got ['python','python']`.
- Drop the `RESOLVES_TO` emit → `discrimination lost: vuln=False patched=False`
  (vulnerable no longer reaches `os/exec.Command`) — FAILS.

Both sabotages reverted; gate GREEN again afterward.

## PASTED gate output (this session, harness venv)

```
$ .venv/bin/python -m pytest tests/test_go_adapter_polarity.py -v
collected 4 items

tests/test_go_adapter_polarity.py::test_go_vulnerable_fires_through_adapter PASSED [ 25%]
tests/test_go_adapter_polarity.py::test_go_patched_stays_silent_through_adapter PASSED [ 50%]
tests/test_go_adapter_polarity.py::test_go_both_polarities_required PASSED [ 75%]
tests/test_go_adapter_polarity.py::test_go_adapter_tags_language PASSED  [100%]

============================== 4 passed in 0.02s ===============================
```

Regression sweep — the shared adapter's other consumers (Python spine gate + all 9
sibling `lang.*` adapter gates unblocked by the same language-threading fix) + schema
conformance + fixture polarity + invariant gates + registry coverage:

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
61 passed in 0.46s
```

(The full `-m "not neo4j"` sweep also reports collection ERRORs in `test_route_*`,
`test_verdict_*`, `test_xsvc_*` — those are `ImportError` for collectors of OTHER,
not-yet-built units, not caused by this change.)

## Notes / carried-forward

- `CpgModule.provenance` stays `declared` (asserted by the import statement) — still NOT
  a Doc 2 §2.5 fixed rule; the explicit CpgModule-provenance rule remains owed (carried
  from the ast adapter / P3 review). No schema §9 extension was needed for this unit.
- I do not claim pass — the orchestrator runs G-ADAPTER-POLARITY-GO itself to decide.

## [orchestrator] builder rc=0 @ 2026-07-03T06:16:09Z
odule` (no enum), so `"go"` is schema-conformant.

The relabel logic itself was already language-neutral: Go's `STATIC_DISPATCH` calls carry `DISPATCH_TYPE` through verbatim, so the discriminating `RESOLVES_TO` hop survives normalize with `provenance=proven`.

## Both-polarity fixture (immutable, real `gosrc2cpg` capture)
Gold Go HTTP handler `handleRequest`; the only discriminating hop is the `os/exec` callee:
- **vulnerable** resolves `os/exec.Command` → walk reaches the `Command` sink → **FIRES**
- **patched** resolves `os/exec.LookPath` (same module, short name ≠ `Command`) → **SILENT**
- both polarities' `CpgModule` nodes must be tagged `language='go'`

## Falsifiability (re-verified this session)
- Reverting the tag to `"python"` → `test_go_adapter_tags_language` goes **RED**
- Dropping the `RESOLVES_TO` emit → `discrimination lost: vuln=False patched=False`, **RED**

Both sabotages reverted; gate green afterward.

## Gate output (harness venv, this session)
```
tests/test_go_adapter_polarity.py::test_go_vulnerable_fires_through_adapter PASSED
tests/test_go_adapter_polarity.py::test_go_patched_stays_silent_through_adapter PASSED
tests/test_go_adapter_polarity.py::test_go_both_polarities_required PASSED
tests/test_go_adapter_polarity.py::test_go_adapter_tags_language PASSED
============================== 4 passed in 0.02s ===============================
```
A regression sweep of every consumer of the shared adapter (Python gate + all 9 sibling `lang.*` gates the same fix unblocks) plus schema conformance, fixture polarity, invariant gates, and registry coverage: **61 passed**. (The full `not neo4j` sweep also shows `ImportError` collection errors in `test_route_*`/`test_verdict_*`/`test_xsvc_*` — collectors of other, not-yet-built units, unrelated to this change.)

I've appended the full build log to `BUILD_STATE/units/lang.go.md`. I'm **not** claiming pass — the orchestrator runs G-ADAPTER-POLARITY-GO itself to decide, and the output above is what I observed.


## [orchestrator] objective gate G-ADAPTER-POLARITY-GO pass=True (debug loops=0) @ 2026-07-03T06:16:09Z
....                                                                     [100%]
4 passed in 0.01s

---

## [reviewer] independent cross-agent review @ 2026-07-03 — DECISION: ACCEPT

Reviewer ≠ Builder (Doc 22 §2). I did not edit the unit's code; every sabotage below was
reverted with a precise reverse-Edit (NOT `git checkout` — the builder's fix is uncommitted
in the worktree, so a checkout would have discarded it). Final `git diff HEAD` on the
collector is byte-identical to the builder's `+17/−2`.

### 1. Gate re-run — GREEN
```
$ .venv/bin/python -m pytest tests/test_go_adapter_polarity.py -v
tests/test_go_adapter_polarity.py::test_go_vulnerable_fires_through_adapter PASSED [ 25%]
tests/test_go_adapter_polarity.py::test_go_patched_stays_silent_through_adapter PASSED [ 50%]
tests/test_go_adapter_polarity.py::test_go_both_polarities_required PASSED [ 75%]
tests/test_go_adapter_polarity.py::test_go_adapter_tags_language PASSED  [100%]
============================== 4 passed in 0.01s ===============================
```

### 2. Falsification — the gate can go RED on a defect in the code it certifies (Doc 12)
Two independent sabotages of the unit's OWN code, each reverted:

**(a) language feature** — reverted CpgModule tag `self.language` → hardcoded `"python"`:
```
E  AssertionError: vulnerable: CpgModule nodes must be tagged language='go',
   got ['python', 'python'] (adapter is not language-aware yet)
FAILED tests/test_go_adapter_polarity.py::test_go_adapter_tags_language
========================= 1 failed, 3 passed in 0.03s ==========================
```
**(b) discriminating hop** — dropped the `RESOLVES_TO` emit:
```
E  AssertionError: discrimination lost: vuln=False patched=False
FAILED test_go_vulnerable_fires_through_adapter
FAILED test_go_both_polarities_required
========================= 2 failed, 2 passed in 0.03s ==========================
```
Both restored → gate GREEN again (4 passed). The gate is genuinely falsifiable on both the
LANGUAGE and POLARITY properties.

### 3. Interface + schema conformance (INTERFACES I2/I3)
- I3: normalize keeps the canonical 7-label subset, carries Joern's node type in `cpg_type`,
  and drives `RESOLVES_TO` provenance from `DISPATCH_TYPE` via `dispatch_to_provenance`
  (Doc 2 §2.5) — same canonical shape regardless of language; the `language` threading is
  exactly the I3 seam.
- I2/schema: `CpgModule.language` is an OPTIONAL free-form `STRING` (no enum) in
  schema.json, so `"go"` is conformant; `provenance="declared"` ∈ `provenance_allowed`.
  No new label/edge/property introduced — no §9 extension needed. Emits via
  emit_node/emit_edge (SchemaConformanceError guard intact).
- Regression (default-arg keyword-only keeps the Python spine caller byte-for-byte
  unchanged): `test_joern_adapter_polarity + test_go_adapter_polarity + schema_conformance
  + fixture_polarity + invariant_gates + registry_coverage` → **29 passed**.

### 4. Cheat check (CLAUDE.md §1.5) — no weakening
- `git status`/`git diff` shows ONLY `collectors/joern_adapter.py` changed (+17/−2, the two
  minimal edits). `tests/`, `tests/_adapter_polarity_helpers.py`, `fixtures/go_gold/*`,
  `gate_registry.yaml`, `schema/` all UNTOUCHED — no protected-path tamper.
- Fixture is a genuine same-module near-miss, not a gutted graph: `vulnerable` carries
  `os/exec.Command`, `patched` carries `os/exec.LookPath` (same `os/exec` module, different
  short name), 23 edges each. The `patched` true-negative is a real near-miss, so a
  fire-on-anything walk would not pass it (§1.4).
- No goalpost moved: the gate/fixture/invariant are unchanged from their gate-first commit
  (`7865439`); only the adapter changed to satisfy the fixed gate.

All four checks pass → ACCEPT.

