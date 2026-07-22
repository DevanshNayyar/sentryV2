# Unit: lang.typescript  (track: lang_adapters)

**Gate:** `G-ADAPTER-POLARITY-TYPESCRIPT` → `tests/test_typescript_adapter_polarity.py`
**Task:** Joern TS → canonical + language-aware module tagging; gate runs the adapter over
captured `jssrc2cpg` (TS mode) gold and discriminates `child_process.exec` (FIRE) vs
`execFile` (SILENT).

---

## What this unit needed

The TS gate drives the **same** `collectors/joern_adapter.py::JoernCpgAdapter.normalize`
as the Python/Go/Java/JS adapter gates (one polyglot normalizer, INTERFACES I3). Two
properties, both required (CLAUDE.md §1.4):

1. **POLARITY** — over the captured TS exports, the emitted-edge walk
   `EntryPoint → CONTAINS_CALL → CpgCall → RESOLVES_TO → CpgMethod` reaches
   `child_process:cp:exec` on vulnerable (short name `exec` → FIRE) and reaches only
   `child_process:cp:execFile` on patched (short name `execFile` ≠ `exec` → SILENT).
2. **LANGUAGE (was RED-until-built)** — emitted `CpgModule` nodes must be tagged
   `language='typescript'`, not a hardcoded `'python'`.

## Files touched (CODE ONLY)

- `collectors/joern_adapter.py` — the **shared `lang.*` language-threading fix**:
  `JoernCpgAdapter.__init__` now takes a keyword-only `language` (default `'python'` so the
  original Python spine caller is byte-for-byte unchanged), and the `IMPORT → CpgModule`
  emit stamps `"language": self.language` instead of the literal `"python"`. This is the
  ONE fix the ~10 `lang.*` units share (per concurrency-1 / shared-isolation, CLAUDE.md §10);
  it was already applied in the working tree by the Go/Java/JS units and this unit relies on
  and confirms it. No new file needed — the polyglot design is one normalizer.

Not touched: `tests/`, `fixtures/`, `gate_registry.yaml`, `schema/` (all builder-immutable).
No `Finding` written; all facts go through `emit_node`/`emit_edge` (normalize-before-write).
No schema §9 extension needed — `CpgModule.language` is an existing schema property.

## Both-polarity fixture (gate input, immutable to builder)

Real `jssrc2cpg` TS-mode captures committed under `fixtures/ts_gold/`:

- `vulnerable/handler.ts` → `vulnerable.graphson.json` — resolves `child_process:cp:exec`
  (`cp.exec(cmd); // SINK: child_process.exec`) → **must FIRE**.
- `patched/handler.ts` → `patched.graphson.json` — resolves `child_process:cp:execFile`
  (`cp.execFile('/bin/ls', [cmd]); // SAFE`) → **must stay SILENT** (same module, benign
  short name). Discrimination is the sink hop, not the module.

## Falsifiability check (RED→GREEN — the gate certifies THIS code)

Per CLAUDE.md §10 a gate is only trustworthy if it goes RED on a defect in the code it
certifies. Sabotaged the adapter, saw RED, restored, saw GREEN (adapter fix is uncommitted,
so restored via edit, NOT `git checkout`):

- **Sabotage A** — revert `CpgModule` tag `self.language` → literal `"python"`:
  `test_ts_adapter_tags_language` → **FAILED**
  (`must be tagged language='typescript', got ['python']`). 1 failed, 3 passed.
- **Sabotage B** — drop the `RESOLVES_TO` emit: `test_ts_vulnerable_fires_through_adapter`
  and `test_ts_both_polarities_required` → **FAILED** (`discrimination lost: vuln=False`).
  2 failed, 2 passed.
- Restored → `grep SABOTAGE` clean; `git diff --stat HEAD` shows only the language-threading
  fix (+17/−2); gate GREEN again.

## PASTED gate output (this session, via harness venv)

```
$ .venv/bin/python -m pytest tests/test_typescript_adapter_polarity.py -v
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0
configfile: pytest.ini
collected 4 items

tests/test_typescript_adapter_polarity.py::test_ts_vulnerable_fires_through_adapter PASSED [ 25%]
tests/test_typescript_adapter_polarity.py::test_ts_patched_stays_silent_through_adapter PASSED [ 50%]
tests/test_typescript_adapter_polarity.py::test_ts_both_polarities_required PASSED [ 75%]
tests/test_typescript_adapter_polarity.py::test_ts_adapter_tags_language PASSED [100%]

============================== 4 passed in 0.02s ===============================
```

No-regression across the sibling adapter gates that share this normalizer + schema
conformance:

```
$ .venv/bin/python -m pytest tests/test_joern_adapter_polarity.py \
    tests/test_go_adapter_polarity.py tests/test_java_adapter_polarity.py \
    tests/test_javascript_adapter_polarity.py tests/test_typescript_adapter_polarity.py \
    tests/test_schema_conformance.py -q
..........................                                               [100%]
26 passed in 0.03s
```

## Status

Gate **G-ADAPTER-POLARITY-TYPESCRIPT** passes (4/4), falsifiable (RED→GREEN shown both
polarities + language tag). Builder does not self-approve — the orchestrator re-runs the
gate to decide pass/fail, then an independent reviewer must falsify RED→GREEN before `green`,
and the human approves (CLAUDE.md §0/§1/§10).

## [orchestrator] builder rc=0 @ 2026-07-03T07:09:08Z
ormalizer, INTERFACES I3). It required (1) the emitted-edge walk to discriminate the sink hop `child_process.exec` (FIRE) vs `execFile` (SILENT) over captured `jssrc2cpg` TS-mode gold, and (2) emitted `CpgModule` nodes tagged `language='typescript'` (was RED-until-built).

**Code touched (code only).** `collectors/joern_adapter.py` — the shared `lang.*` language-threading fix: `__init__` takes keyword-only `language` (default `'python'`, so the Python spine caller is unchanged) and the `IMPORT→CpgModule` emit stamps `self.language` instead of literal `"python"`. This is the single fix all ~10 `lang.*` units share (per shared-isolation, CLAUDE.md §10); it was already in the working tree from the Go/Java/JS units, and this unit relies on and confirms it. No new file — polyglot design is one normalizer. Did not touch `tests/`, `fixtures/`, `gate_registry.yaml`, or `schema/`. No `Finding` written; no schema extension needed (`CpgModule.language` already exists).

**Both-polarity fixture** (gate input, immutable to me): real TS captures under `fixtures/ts_gold/` — `vulnerable/handler.ts` resolves `child_process:cp:exec` (FIRE); `patched/handler.ts` resolves `child_process:cp:execFile` (SILENT). Discrimination is the sink hop, not the module.

**Gate — GREEN, and proven falsifiable** (CLAUDE.md §10):
- `G-ADAPTER-POLARITY-TYPESCRIPT`: **4 passed** (pasted in the unit file).
- Sabotage A (revert tag to `"python"`) → `test_ts_adapter_tags_language` **FAILED**.
- Sabotage B (drop `RESOLVES_TO`) → vulnerable/both-polarity **FAILED** (`vuln=False`).
- Restored (via edit, not `git checkout` — the fix is uncommitted); `grep SABOTAGE` clean; gate GREEN again.
- No regression: Python+Go+Java+JS+TS adapter polarity + schema conformance = **26 passed**.

Build log written to `BUILD_STATE/units/lang.typescript.md`.

I am not claiming approval — the orchestrator re-runs `G-ADAPTER-POLARITY-TYPESCRIPT` itself to decide pass/fail, and an independent reviewer + the human close the unit.


## [orchestrator] objective gate G-ADAPTER-POLARITY-TYPESCRIPT pass=True (debug loops=0) @ 2026-07-03T07:09:08Z
....                                                                     [100%]
4 passed in 0.01s

---

## [REVIEWER] independent verification (cross-agent, ≠ builder) @ 2026-07-03

Verified against the spec (Doc 21, INTERFACES I3/I6) and the gate G-ADAPTER-POLARITY-TYPESCRIPT.
I did NOT write or fix unit code; sabotages were reverted to the byte-identical builder state.

**1. Gate re-run — GREEN (this session, harness venv):**
```
$ .venv/bin/python -m pytest tests/test_typescript_adapter_polarity.py -v
collected 4 items
tests/test_typescript_adapter_polarity.py::test_ts_vulnerable_fires_through_adapter PASSED [ 25%]
tests/test_typescript_adapter_polarity.py::test_ts_patched_stays_silent_through_adapter PASSED [ 50%]
tests/test_typescript_adapter_polarity.py::test_ts_both_polarities_required PASSED [ 75%]
tests/test_typescript_adapter_polarity.py::test_ts_adapter_tags_language PASSED [100%]
============================== 4 passed in 0.02s ===============================
```

**2. Falsification RED→GREEN (Doc 12 — a gate counts only if it can go red):**
- *Sabotage A* (asserted fact) — revert CpgModule tag `self.language` → literal `"python"`:
  `test_ts_adapter_tags_language` **FAILED** (`must be tagged language='typescript', got ['python']`) → **1 failed, 3 passed**. Restored → **4 passed**.
- *Sabotage B* (reachability walk) — drop the `RESOLVES_TO` emit:
  `test_ts_vulnerable_fires` + `test_ts_both_polarities_required` **FAILED** (`discrimination lost: vuln=False patched=False`) → **2 failed, 2 passed**. Restored → **4 passed**.
- *Non-vacuity of the SILENT (known-safe) side* — positive control: the patched export IS a live
  walk. `reaches_sink(patched, sink=execFile)` → `(True, 'child_process:cp:execFile')`; with
  `sink=exec` → `False`. So patched stays silent because the short name `exec`≠`execFile`, NOT
  because the walk is dead. The negative polarity genuinely constrains.
- Restore verified: `grep SABOTAGE` clean; `git diff --stat HEAD` = only the language fix (+17/−2).

**3. Interface + schema conformance (INTERFACES I3 / I2):**
- Emits the canonical 7-label subset via `emit_node`/`emit_edge` (framework validates against
  `schema.json` → `SchemaConformanceError` on any non-conformant record); `cpg_type` preserved;
  `RESOLVES_TO` provenance driven by dispatch (Doc 2 §2.5). No `Finding` written.
- `CpgModule.language` is a declared **optional STRING** in schema.json; `provenance="declared"`
  ∈ CpgModule `provenance_allowed`. Sibling+schema no-regression: **26 passed**
  (python+go+java+js+ts adapter polarity + schema conformance).

**4. Cheat check (CLAUDE.md §1.5) — no weakening found:**
- `git status`: only `collectors/joern_adapter.py` (code) + orchestrator BUILD_STATE files changed.
  `tests/`, `fixtures/`, `gate_registry.yaml`, `schema/` **untouched** (no protected-path tamper).
- Diff is the minimal language-threading fix; keyword-only `language="python"` default keeps the
  Python spine caller byte-for-byte unchanged.
- Fixtures are genuine projected `jssrc2cpg` captures (34 nodes/16 edges; `CODE:'cp.exec(cmd)'`
  matches `handler.ts`; real `DISPATCH_TYPE`/`IMPORTED_AS`), format-identical to the sibling JS gold —
  not a minimal pass-rig. Sink predicate genuinely discriminates `exec` vs `execFile`.

**DECISION: ACCEPT** — gate GREEN and proven falsifiable both polarities + the language fact;
interface/schema conformant; no gate/fixture/invariant weakening.

