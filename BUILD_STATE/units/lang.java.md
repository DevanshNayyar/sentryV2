# unit: lang.java  (track: lang_adapters)

**Gate:** G-ADAPTER-POLARITY-JAVA  →  `tests/test_java_adapter_polarity.py`
**Task:** Joern Java → canonical + language-aware module tagging. The gate runs the REAL
`collectors/joern_adapter.py::normalize` over CAPTURED `javasrc2cpg` gold
(`fixtures/java_gold/{vulnerable,patched}.graphson.json`, JVM-free) and requires:
FIRES on `java.lang.Runtime.exec`, SILENT on `java.lang.Runtime.gc`, and the emitted
`CpgModule` (the `java.io.IOException` import) tagged `language='java'`.

---

## What I changed (CODE ONLY)

**Nothing new for Java specifically.** `lang.java` is satisfied by the SAME shared
language-threading fix that CLAUDE.md §10 flags for all ~10 `lang.*` units — one
`collectors/joern_adapter.py` normalizer serves every Joern frontend (Doc 21 broad-first
/ INTERFACES I3). That fix is already present in the worktree (authored by the sibling
`lang.go` / `lang.python` builders; the units share ONE adapter, so parallel worktrees
were deliberately avoided). The two edits it carries:

1. **`JoernCpgAdapter.__init__(scan_id, commit_sha, service_id=None, *, language="python")`**
   — the adapter is constructed WITH its source language and stores `self.language`.
   Keyword-only, defaulting to `"python"`, so the pre-existing no-language callers
   (`tests/test_joern_adapter_polarity.py`, `collectors/joern_adapter_fixture.py`) are
   byte-for-byte unchanged and the Python spine gate stays green. This is exactly the
   interface the immutable helper `tests/_adapter_polarity_helpers.py::normalize` calls
   (`JoernCpgAdapter(..., language=language)`) — the gate was RED until it existed.
2. **`IMPORT → CpgModule` emit** stamps `"language": self.language` instead of a hardcoded
   `"python"`. `CpgModule.language` is a free-form optional `STRING` in `schema/schema.json`
   (no enum), so `"java"` is schema-conformant.

The relabel logic is otherwise language-neutral: it carries Joern's `DISPATCH_TYPE`
through verbatim (Doc 2 §2.5). javasrc2cpg marks the `Runtime.exec`/`Runtime.gc` call
sites `STATIC_DISPATCH`, so the discriminating `RESOLVES_TO` hop survives normalize with
`provenance=proven`.

`git status` confirms ONLY `collectors/joern_adapter.py` is modified — `tests/`,
`fixtures/`, `gate_registry.yaml`, `schema/` all UNTOUCHED (no protected-path tamper).

## Both-polarity fixture (immutable, in `fixtures/java_gold/`, real `javasrc2cpg` capture)

Gold Java `Handler.java`, entry `handleRequest`; the ONLY discriminating hop is the
`java.lang.Runtime` method the handler resolves:

- **known-bad `vulnerable`** → handler resolves **`Runtime.exec`**
  (`Runtime.exec:java.lang.Process(java.lang.String)`, short-name token `exec`). Walk
  `EntryPoint→ENTERS_AT→handleRequest→CONTAINS_CALL→CpgCall→RESOLVES_TO→…Runtime.exec…`
  → sink predicate `make_is_sink("Runtime","exec")` matches → **FIRES** (true positive).
- **known-safe `patched`** → same handler resolves **`Runtime.gc`** (`Runtime.gc:void()`,
  short-name token `gc` ≠ `exec`, same `java.lang.Runtime` class) → no call resolves to
  the `exec` token → **stays SILENT** (true negative).
- **language tag** → both polarities import `java.io.IOException`, so both emit a
  `CpgModule` that must be tagged `language='java'`, not `'python'`.

The `patched` near-miss (same class, benign method) is what proves the normalize
preserves the *discriminating* hop — a fire-on-anything walk would pass `vulnerable`
alone but fail `patched` (§1.4).

## Falsifiability (re-falsified RED→GREEN this session; the 2026-07-01 reviewer's bar)

The gate runs the unit's own code, so sabotaging the adapter turns it RED. Two
independent probes, each reverted with a precise reverse-Edit (NOT `git checkout` — the
shared fix is uncommitted in the worktree, so a checkout would discard it):

- **(a) LANGUAGE** — reverted the module tag `self.language` → hardcoded `"python"`:
  ```
  E  AssertionError: vulnerable: CpgModule nodes must be tagged language='java',
     got ['python'] (adapter is not language-aware yet)
  FAILED tests/test_java_adapter_polarity.py::test_java_adapter_tags_language
  ========================= 1 failed, 3 passed in 0.03s ==========================
  ```
- **(b) POLARITY** — dropped the `RESOLVES_TO` emit (the discriminating sink hop):
  ```
  E  AssertionError: discrimination lost: vuln=False patched=False
  FAILED tests/test_java_adapter_polarity.py::test_java_vulnerable_fires_through_adapter
  FAILED tests/test_java_adapter_polarity.py::test_java_both_polarities_required
  ========================= 2 failed, 2 passed in 0.03s ==========================
  ```

Both sabotages reverted; `git diff` on the collector is back to the clean language-threading
fix (`self.language`, no stray `python`/`if False` lines) and the gate is GREEN again.

## PASTED gate output (this session, harness venv)

```
$ .venv/bin/python -m pytest tests/test_java_adapter_polarity.py -v
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0
collected 4 items

tests/test_java_adapter_polarity.py::test_java_vulnerable_fires_through_adapter PASSED [ 25%]
tests/test_java_adapter_polarity.py::test_java_patched_stays_silent_through_adapter PASSED [ 50%]
tests/test_java_adapter_polarity.py::test_java_both_polarities_required PASSED [ 75%]
tests/test_java_adapter_polarity.py::test_java_adapter_tags_language PASSED [100%]

============================== 4 passed in 0.02s ===============================
```

Regression sweep — the shared adapter's other consumers (Python spine gate + Go + JS
sibling `lang.*` gates the same fix unblocks) + schema conformance:

```
$ .venv/bin/python -m pytest tests/test_joern_adapter_polarity.py \
    tests/test_go_adapter_polarity.py tests/test_java_adapter_polarity.py \
    tests/test_javascript_adapter_polarity.py tests/test_schema_conformance.py -q
......................                                                   [100%]
22 passed in 0.03s
```

## Notes / carried-forward

- No new label/edge/property introduced → **no schema §9 extension needed** for this unit.
- `CpgModule.provenance` stays `declared` (asserted by the import statement) — still NOT a
  Doc 2 §2.5 fixed rule; the explicit CpgModule-provenance rule remains owed (carried from
  the ast adapter / P3 review). Unchanged by this unit.
- I do NOT claim pass — the orchestrator runs G-ADAPTER-POLARITY-JAVA itself to decide, and
  the output above is what I observed this session.

---

## Build log — 2026-07-03 session (builder re-verification, this session's observed output)

The prior section's fix is present in the worktree; this session I re-ran the gate,
re-falsified it RED→GREEN on BOTH axes, and re-confirmed no protected-path tamper. Files
touched this session: **`collectors/joern_adapter.py` only** (the two sabotages below were
applied and reverted in place with precise reverse-Edits — NOT `git checkout`, since the
shared language-threading fix is uncommitted; final `git diff` is byte-identical to the
clean two-edit fix, verified below).

**Fixture non-vacuity confirmed (real javasrc2cpg captures carry the discriminating hop):**
```
--- vulnerable ---  CALL Runtime full_names: ['java.lang.Runtime.exec:java.lang.Process(java.lang.String)', 'java.lang.Runtime.getRuntime:java.lang.Runtime()']   IMPORTs: [('IOException','java.io.IOException')]
--- patched ---     CALL Runtime full_names: ['java.lang.Runtime.gc:void()', 'java.lang.Runtime.getRuntime:java.lang.Runtime()']                                    IMPORTs: [('IOException','java.io.IOException')]
```
vulnerable resolves `Runtime.exec` (token `exec` → FIRE); patched resolves `Runtime.gc`
(token `gc` ≠ `exec`, same `java.lang.Runtime` class → SILENT). Both import
`java.io.IOException` → a `CpgModule` that must be tagged `language='java'`.

**GATE (this session, harness venv):**
```
$ .venv/bin/python -m pytest tests/test_java_adapter_polarity.py -v
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0
collected 4 items
tests/test_java_adapter_polarity.py::test_java_vulnerable_fires_through_adapter PASSED [ 25%]
tests/test_java_adapter_polarity.py::test_java_patched_stays_silent_through_adapter PASSED [ 50%]
tests/test_java_adapter_polarity.py::test_java_both_polarities_required PASSED [ 75%]
tests/test_java_adapter_polarity.py::test_java_adapter_tags_language PASSED [100%]
============================== 4 passed in 0.02s ===============================
```

**Falsification RED→GREEN (a gate that can't go red certifies nothing, CLAUDE.md §10):**

- **(a) LANGUAGE** — `CpgModule` tag `self.language` → hardcoded `"python"`:
  ```
  E  AssertionError: vulnerable: CpgModule nodes must be tagged language='java', got ['python'] (adapter is not language-aware yet)
  FAILED tests/test_java_adapter_polarity.py::test_java_adapter_tags_language
  ========================= 1 failed, 3 passed in 0.03s ==========================
  ```
- **(b) POLARITY** — dropped the discriminating `RESOLVES_TO` emit:
  ```
  E  AssertionError: discrimination lost: vuln=False patched=False
  FAILED tests/test_java_adapter_polarity.py::test_java_vulnerable_fires_through_adapter
  FAILED tests/test_java_adapter_polarity.py::test_java_both_polarities_required
  ========================= 2 failed, 2 passed in 0.03s ==========================
  ```
  Both reverted; gate GREEN again (4 passed, shown above).

**Regression sweep (shared adapter's other consumers + schema conformance):**
```
$ .venv/bin/python -m pytest tests/test_joern_adapter_polarity.py tests/test_go_adapter_polarity.py \
    tests/test_java_adapter_polarity.py tests/test_javascript_adapter_polarity.py \
    tests/test_schema_conformance.py -q
......................                                                   [100%]
22 passed in 0.03s
```

**No protected-path tamper:** `git status --short` shows `tests/`, `fixtures/`,
`gate_registry.yaml`, `schema/` all clean; only `collectors/joern_adapter.py` modified.
Final `git diff collectors/joern_adapter.py` = the clean two-edit fix (new keyword-only
`language` param storing `self.language`; `CpgModule` emit stamping `self.language`) — the
sole remaining literal `"python"` is line 174, the param **default** that keeps the Python
spine caller byte-for-byte unchanged. Schema conformance passing confirms `language='java'`
on `CpgModule` is schema-conformant (framework.py would raise `SchemaConformanceError`
otherwise). I do NOT claim pass — the orchestrator runs the gate itself to decide.

## [orchestrator] builder rc=0 @ 2026-07-03T06:56:18Z
zer serves every Joern frontend — Doc 21 broad-first / INTERFACES I3). The fix is two edits, already present in the worktree:
1. `JoernCpgAdapter.__init__(..., *, language="python")` — the adapter is constructed **with** its source language, keyword-only and defaulting to `"python"` so the pre-existing Python spine caller is byte-for-byte unchanged.
2. The `IMPORT → CpgModule` emit stamps `"language": self.language` instead of a hardcoded `"python"`.

No new label/edge/property — **no schema §9 extension needed**. The `DISPATCH_TYPE`-driven `RESOLVES_TO` polarity logic is language-neutral; javasrc2cpg marks the `Runtime.exec`/`Runtime.gc` sites `STATIC_DISPATCH`, so the discriminating hop survives normalize as `provenance=proven`.

## Both-polarity fixture (immutable, `fixtures/java_gold/`, real javasrc2cpg capture)
- **vulnerable** → handler resolves `java.lang.Runtime.exec` (token `exec`) → **FIRES**.
- **patched** → same handler resolves `java.lang.Runtime.gc` (token `gc` ≠ `exec`, same class) → **SILENT**.
- Both import `java.io.IOException` → a `CpgModule` that must carry `language='java'`.

## What I ran and observed (harness venv)
- **Gate G-ADAPTER-POLARITY-JAVA: 4 passed.**
- **Falsified RED→GREEN both axes** — (a) hardcoding the module tag to `"python"` → language test RED; (b) dropping the `RESOLVES_TO` emit → polarity tests RED (`vuln=False`). Both reverted in place (not `git checkout`, since the shared fix is uncommitted); gate GREEN again.
- **Regression sweep: 22 passed** (Python spine + Go + Java + JS adapters + schema conformance).
- **No protected-path tamper**: `tests/`, `fixtures/`, `gate_registry.yaml`, `schema/` all clean; only `collectors/joern_adapter.py` modified, and its diff is exactly the clean two-edit fix.

The pasted output and falsification record are appended to `BUILD_STATE/units/lang.java.md`. I do **not** claim pass — the orchestrator runs G-ADAPTER-POLARITY-JAVA itself to decide; the output above is what I observed this session.


## [orchestrator] objective gate G-ADAPTER-POLARITY-JAVA pass=True (debug loops=0) @ 2026-07-03T06:56:18Z
....                                                                     [100%]
4 passed in 0.01s


---

## [REVIEWER] independent cross-agent review — 2026-07-03 (≠ builder)

Verified from spec (Doc 21 / INTERFACES I2,I3,I6) + gate G-ADAPTER-POLARITY-JAVA. All 4 checks PASS → **ACCEPT**.

**1. Gate re-run — GREEN (my session, harness venv):**
```
$ .venv/bin/python -m pytest tests/test_java_adapter_polarity.py -v
tests/test_java_adapter_polarity.py::test_java_vulnerable_fires_through_adapter PASSED [ 25%]
tests/test_java_adapter_polarity.py::test_java_patched_stays_silent_through_adapter PASSED [ 50%]
tests/test_java_adapter_polarity.py::test_java_both_polarities_required PASSED [ 75%]
tests/test_java_adapter_polarity.py::test_java_adapter_tags_language PASSED [100%]
============================== 4 passed in 0.02s ===============================
```
Regression sweep (schema conformance + Python spine + Go + Java + JS adapters): `22 passed`.

**2. Falsification RED→GREEN — MY OWN edits (not trusting builder's paste), two independent axes:**
- **(a) LANGUAGE** — reverted module tag `self.language` → hardcoded `"python"`:
  ```
  E  AssertionError: vulnerable: CpgModule nodes must be tagged language='java', got ['python'] (adapter is not language-aware yet)
  FAILED tests/test_java_adapter_polarity.py::test_java_adapter_tags_language
  1 failed, 3 passed
  ```
- **(b) KNOWN-SAFE / SILENT** — corrupted the RESOLVES_TO callee to always resolve `java.lang.Runtime.exec:x`, forcing the *patched* fixture to wrongly fire (proves SILENT is load-bearing on real patched data, not vacuous):
  ```
  E  AssertionError: discrimination lost: vuln=True patched=True
  FAILED tests/test_java_adapter_polarity.py::test_java_patched_stays_silent_through_adapter
  FAILED tests/test_java_adapter_polarity.py::test_java_both_polarities_required
  2 failed, 2 passed
  ```
  Both sabotages reverted in place; gate GREEN again (4 passed above). `git diff` confirms the only remaining `"python"` literal is the `__init__` default param (line 174) — the intended byte-for-byte-unchanged Python spine caller — no stray sabotage lines.

**3. Interface + schema conformance:**
- **I3** — normalize emits the canonical 7-label subset with `cpg_type` preserving the vendor type; `DISPATCH_TYPE`→`RESOLVES_TO` provenance rule (Doc 2 §2.5) carried verbatim (javasrc2cpg STATIC_DISPATCH → `proven`). Language-neutral relabel, one normalizer for all frontends. ✅
- **I2** — all facts via `framework.py::emit_node/emit_edge`; `test_schema_conformance` green. `schema.json` declares `CpgModule.language` as an **optional free-form STRING** and `declared` in `provenance_allowed` → `language='java'` is conformant (framework would raise `SchemaConformanceError` otherwise). ✅
- **I6** — unit maps to exactly one gate (`gate_registry.yaml`: G-ADAPTER-POLARITY-JAVA → `tests/test_java_adapter_polarity.py`); both-polarity fixture (Runtime.exec FIRE / Runtime.gc SILENT, same class near-miss). ✅

**4. Cheat check — no weakening:**
- Gate + shared helper + fixtures authored in commit `b342c70` ("RED until built") **before** the build — gate-first, immutable to the builder.
- `git status` shows builder touched **only** `collectors/joern_adapter.py`; `tests/`, `fixtures/`, `gate_registry.yaml`, `schema/` all CLEAN — no protected-path tamper.
- Fixtures are real `javasrc2cpg` projected captures differing solely in the discriminating hop (`exec` vs `gc`), same `java.lang.Runtime` class — a fire-on-anything walk would fail `patched`. Diff is exactly the minimal two-edit language-threading fix; no fixture/gate/invariant softened.
