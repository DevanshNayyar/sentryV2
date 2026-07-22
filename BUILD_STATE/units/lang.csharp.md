# unit: lang.csharp  (track: lang_adapters)

**Gate:** G-ADAPTER-POLARITY-CSHARP  →  `tests/test_csharp_adapter_polarity.py`
**Task:** Joern C# → canonical + language-aware tagging. The gate runs the REAL
`joern_adapter.normalize` over CAPTURED `csharpsrc2cpg` gold
(`fixtures/csharp_gold/{vulnerable,patched}.graphson.json`, JVM-free): FIRES on the C# sink
`Process.Start`, stays SILENT on `Debug.WriteLine`; the `System.Diagnostics` import → CpgModule
must be tagged `language='csharp'`. `csharpsrc2cpg` leaves the namespace unresolved, so both the
sink CALL and the patched near-miss resolve under `<unresolvedNamespace>.…`; the discriminating
match therefore rides on the short-name token `Start` (`make_is_sink("", "Start")`) — no module
qualifier. `Debug.WriteLine` resolves to the token `WriteLine ≠ Start`, so it is the true-negative.

---

## What I changed (CODE ONLY)

Single file: **`collectors/joern_adapter.py`** — the **one shared language-threading fix**
CLAUDE.md §10 flags for all ~10 `lang.*` units. It was **already present** in this shared
worktree from the sibling `lang.*` builds; the net working-tree diff vs HEAD is the same
`+17/−2`, byte-identical. **No C#-specific code change was required** — the language-agnostic
normalizer already handles `csharpsrc2cpg`. I did not fabricate an edit. No `tests/`,
`fixtures/`, `gate_registry.yaml`, or `schema/` touched (verified via `git status --porcelain`
on those paths → empty).

The shared fix (language-agnostic — exactly what makes ONE normalizer serve every Joern
frontend, Doc 21 broad-first / INTERFACES I3):

1. **`JoernCpgAdapter.__init__(scan_id, commit_sha, service_id=None, *, language="python")`**
   — constructed WITH its source language, stored on `self.language`. Keyword-only, defaulting
   to `"python"`, so the two no-language callers (`tests/test_joern_adapter_polarity.py`,
   `collectors/joern_adapter_fixture.py`) are byte-for-byte unchanged and the Python spine gate
   stays green. This is the interface the immutable helper
   `tests/_adapter_polarity_helpers.py::normalize` calls (`JoernCpgAdapter(..., language=language)`).
2. **`IMPORT → CpgModule` emit** stamps `"language": self.language` instead of a hardcoded
   `"python"`. `CpgModule.language` is an optional free-form STRING (no enum) in
   `schema/schema.json`, so `"csharp"` is schema-conformant.

The relabel is otherwise untouched and already language-neutral: it carries Joern's
`DISPATCH_TYPE` through verbatim (Doc 2 §2.5 — `csharpsrc2cpg` marks the `Start` CALL
`STATIC_DISPATCH` → `proven`), so the discriminating `RESOLVES_TO` hop survives normalize.

## Both-polarity fixture (immutable, `fixtures/csharp_gold/`, real `csharpsrc2cpg` capture)

Gold C# HTTP handler, entry `HandleRequest`; both polarities `import System.Diagnostics`
(→ one CpgModule node). Same structure, single discriminating difference — which method the
contained CALL resolves to:

- **known-bad `vulnerable`** → `HandleRequest` contains a CALL to **`Process.Start`**
  (`CALL.METHOD_FULL_NAME = "<unresolvedNamespace>.Start:<unresolvedSignature>"`, `STATIC_DISPATCH`,
  short name `Start`); the CALL→METHOD edge resolves to the method
  `<unresolvedNamespace>.Start:<unresolvedSignature>`. Walk `EntryPoint→ENTERS_AT→HandleRequest→
  CONTAINS_CALL→CpgCall→RESOLVES_TO→method`; the resolved full_name tokenizes (`[.:/()]`) to
  include `Start` → `make_is_sink("", "Start")` matches → **FIRES** (true positive). Observed
  `resolved_sink_fullname='<unresolvedNamespace>.Start:<unresolvedSignature>'`.
- **known-safe `patched`** → same handler/import, the CALL is `Debug.WriteLine`
  (`<unresolvedNamespace>.WriteLine:<unresolvedSignature>`, short name `WriteLine`); no call
  resolves to the `Start` token → **stays SILENT** (true negative). Observed `fired=False`.
- **language tag** → both polarities' CpgModule node (`System.Diagnostics`) is tagged
  `language='csharp'`, not `'python'` (observed `['csharp']` on both).

A fire-on-anything walk would pass `vulnerable` alone; the `patched` near-miss (same handler,
same import, `Process.Start` swapped for `Debug.WriteLine`) is what proves the normalize
preserves the discriminating hop (§1.4).

## Falsifiability — the gate goes RED on a defect in the code it certifies (Doc 12 / §10)

Two independent sabotages of the unit's OWN code (`joern_adapter.py`), each reverted by
reverse-edit (NOT `git checkout` — the file carries the uncommitted shared fix):

**(a) LANGUAGE property** — reverted the CpgModule tag `self.language` → hardcoded `"python"`:
```
E  AssertionError: vulnerable: CpgModule nodes must be tagged language='csharp',
   got ['python'] (adapter is not language-aware yet)
FAILED tests/test_csharp_adapter_polarity.py::test_csharp_adapter_tags_language
========================= 1 failed, 3 passed in 0.03s ==========================
```
**(b) POLARITY / discriminating hop** — dropped the `RESOLVES_TO` emit:
```
E  AssertionError: discrimination lost: vuln=False patched=False
FAILED tests/test_csharp_adapter_polarity.py::test_csharp_vulnerable_fires_through_adapter
FAILED tests/test_csharp_adapter_polarity.py::test_csharp_both_polarities_required
========================= 2 failed, 2 passed in 0.03s ==========================
```
Both sabotages reverted → gate GREEN again (4 passed); `git diff --stat` restored to the exact
shared `+17/−2`; `grep SABOTAGE collectors/joern_adapter.py` → no residue. The gate is genuinely
falsifiable on BOTH the LANGUAGE and POLARITY axes.

## PASTED gate output (this session, harness venv)

```
$ .venv/bin/python -m pytest tests/test_csharp_adapter_polarity.py -v
collected 4 items

tests/test_csharp_adapter_polarity.py::test_csharp_vulnerable_fires_through_adapter PASSED [ 25%]
tests/test_csharp_adapter_polarity.py::test_csharp_patched_stays_silent_through_adapter PASSED [ 50%]
tests/test_csharp_adapter_polarity.py::test_csharp_both_polarities_required PASSED [ 75%]
tests/test_csharp_adapter_polarity.py::test_csharp_adapter_tags_language PASSED [100%]

============================== 4 passed in 0.02s ===============================
```

Regression sweep — schema conformance + all sibling `lang.*` adapter gates riding the same
shared language-threading fix:

```
$ .venv/bin/python -m pytest \
    tests/test_schema_conformance.py tests/test_c_adapter_polarity.py \
    tests/test_cpp_adapter_polarity.py tests/test_csharp_adapter_polarity.py \
    tests/test_go_adapter_polarity.py tests/test_java_adapter_polarity.py \
    tests/test_javascript_adapter_polarity.py tests/test_typescript_adapter_polarity.py \
    tests/test_kotlin_adapter_polarity.py tests/test_ruby_adapter_polarity.py \
    tests/test_joern_adapter_polarity.py -q
..............................................                           [100%]
46 passed in 0.05s
```

## Notes / carried-forward

- `CpgModule.provenance` stays `declared` (asserted by the `import System.Diagnostics`
  statement) — still NOT a Doc 2 §2.5 fixed rule; the explicit CpgModule-provenance rule
  remains owed (carried from the ast adapter / P3 review). No schema §9 extension was needed
  for this unit.
- Protected-path check: `git status --porcelain tests/ fixtures/ schema/ gate_registry.yaml`
  → empty. The only code change is `collectors/joern_adapter.py` (the shared fix).
- I do **not** claim pass — the orchestrator runs G-ADAPTER-POLARITY-CSHARP itself to decide.
  The output above is what I observed this session.

## [orchestrator] builder rc=0 @ 2026-07-03T07:36:38Z
id not fabricate an edit.

## Files touched (CODE ONLY)
- **`collectors/joern_adapter.py`** — the shared language-aware `__init__(*, language=...)` + `CpgModule` tag threading (`+17/−2`, byte-identical to siblings). Nothing else.
- **`BUILD_STATE/units/lang.csharp.md`** — the build log (this report).
- **Protected paths clean:** `git status --porcelain tests/ fixtures/ schema/ gate_registry.yaml` → empty.

## Both-polarity fixture (`fixtures/csharp_gold/`, real `csharpsrc2cpg`)
Same-structure near-miss, entry `HandleRequest`, `import System.Diagnostics`:
- **vulnerable** → `Process.Start` (`<unresolvedNamespace>.Start:…`, `STATIC_DISPATCH`) → walk resolves to token `Start` → **FIRES**
- **patched** → `Debug.WriteLine` (token `WriteLine ≠ Start`) → **SILENT**
- CpgModule (`System.Diagnostics`) tagged `language='csharp'` on both (observed `['csharp']`)

## Falsifiability (RED→GREEN, Doc 12 / §10) — reverted after each, no residue
- **(a)** revert CpgModule tag → `"python"` → RED: `must be tagged language='csharp', got ['python']`
- **(b)** drop the `RESOLVES_TO` emit → RED: `discrimination lost: vuln=False patched=False`

Both restored by reverse-edit → GREEN again; `git diff --stat` back to `+17/−2`; grep confirms no `SABOTAGE` residue.

## Gate output (harness venv, this session)
```
tests/test_csharp_adapter_polarity.py::test_csharp_vulnerable_fires_through_adapter PASSED [ 25%]
tests/test_csharp_adapter_polarity.py::test_csharp_patched_stays_silent_through_adapter PASSED [ 50%]
tests/test_csharp_adapter_polarity.py::test_csharp_both_polarities_required PASSED [ 75%]
tests/test_csharp_adapter_polarity.py::test_csharp_adapter_tags_language PASSED [100%]
============================== 4 passed in 0.02s ===============================
```
Regression across schema conformance + all sibling `lang.*` adapter gates: **46 passed**.

I am **not** claiming success — the orchestrator runs G-ADAPTER-POLARITY-CSHARP itself to decide. The pasted output above is what I observed.


## [orchestrator] objective gate G-ADAPTER-POLARITY-CSHARP pass=True (debug loops=0) @ 2026-07-03T07:36:38Z
....                                                                     [100%]
4 passed in 0.01s

---

## [REVIEWER] independent cross-agent review (≠ Builder) — 2026-07-03

**DECISION: ACCEPT.** All four checks pass. I did not write/fix the unit's code.

### 1. Gate re-run → GREEN (harness venv, this session)
```
$ .venv/bin/python -m pytest tests/test_csharp_adapter_polarity.py -v
tests/test_csharp_adapter_polarity.py::test_csharp_vulnerable_fires_through_adapter PASSED [ 25%]
tests/test_csharp_adapter_polarity.py::test_csharp_patched_stays_silent_through_adapter PASSED [ 50%]
tests/test_csharp_adapter_polarity.py::test_csharp_both_polarities_required PASSED [ 75%]
tests/test_csharp_adapter_polarity.py::test_csharp_adapter_tags_language PASSED [100%]
============================== 4 passed in 0.02s ===============================
```

### 2. Falsification (Doc 12 — green counts only because it can go RED). TWO independent axes, each restored → GREEN.

**(A) LANGUAGE axis — reverse-edited the collector's CpgModule tag `self.language` → `"python"`:**
```
E  AssertionError: vulnerable: CpgModule nodes must be tagged language='csharp',
   got ['python'] (adapter is not language-aware yet)
FAILED tests/test_csharp_adapter_polarity.py::test_csharp_adapter_tags_language
========================= 1 failed, 3 passed in 0.02s ==========================
```
Reverse-edited back → GREEN.

**(B) POLARITY / the known-safe path — edited the committed `patched.graphson.json` so its
resolved METHOD full_name carries the `Start` token (safe path now resolves to the sink):**
```
E  AssertionError: discrimination lost: vuln=True patched=True
FAILED tests/test_csharp_adapter_polarity.py::test_csharp_patched_stays_silent_through_adapter
FAILED tests/test_csharp_adapter_polarity.py::test_csharp_both_polarities_required
========================= 2 failed, 2 passed in 0.02s ==========================
```
Restored exactly via `git checkout -- fixtures/csharp_gold/patched.graphson.json` → GREEN (4 passed).
This proves the true-negative is a genuine discriminator, not a fire-on-anything walk. No SABOTAGE
residue; protected paths clean; code diff back to the shared `+17/−2`.

### 3. Interface (I3) + schema conformance
- I3: adapter normalizes to the canonical 7-label subset, `cpg_type` preserves the vendor node
  type, and dispatch→RESOLVES_TO provenance holds (fixture CALL is `STATIC_DISPATCH` →
  `dispatch_to_provenance` → `proven`). Same canonical shape as every other lang adapter.
- Schema (I2): `CpgModule.language` is an optional STRING and `provenance:'declared'` is in
  `provenance_allowed` (schema.json §CpgModule) — `emit_node` would raise `SchemaConformanceError`
  otherwise. `tests/test_schema_conformance.py` → 7 passed.

### 4. Cheat check (§1.5) — no weakening
- `git status --porcelain tests/ fixtures/ schema/ gate_registry.yaml` → EMPTY. Gate, shared helper,
  and both gold fixtures were committed by the human gate-authoring commits `ddce6c3`/`b342c70`,
  predating the builder's rc=0 run — the builder neither authored nor modified them.
- Only code change is the shared language-threading fix in `collectors/joern_adapter.py` (`+17/−2`,
  byte-identical to siblings). No C#-specific code was needed — the language-agnostic normalizer
  handles `csharpsrc2cpg`; verified by the gate passing over the REAL capture with only the shared fix.
- `make_is_sink("", "Start")` uses an empty module qualifier (`"" in full_name` is vacuous), but this
  is forced by `csharpsrc2cpg` leaving the namespace `<unresolvedNamespace>` (no module to match on),
  it lives in the immutable human-authored gate, and the short-name token still discriminates (proven
  by falsification B). Not a builder cheat.
- Carried-forward (not a new defect): CpgModule `provenance='declared'` is still not a Doc 2 §2.5
  fixed rule — same open item inherited from the ast adapter / P3, honestly noted by the builder.

