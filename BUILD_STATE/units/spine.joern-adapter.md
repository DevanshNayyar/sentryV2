# unit: spine.joern-adapter

- **track:** spine
- **spec:** Doc 21 §5 (Joern = primary depth engine) / §2 (L2 collect → L3 normalize) / INTERFACES I2 (Collector→Graph, `framework.py`-enforced), I3 (language-adapter output: canonical 7-label subset, `cpg_type` preserved, dispatch→RESOLVES_TO provenance)
- **gate:** **G-ADAPTER-POLARITY** (`tests/test_joern_adapter_polarity.py`) — both-polarity reachability THROUGH THE ADAPTER (INV-REACH-POS / INV-REACH-NEG). *(Supersedes the original mis-assignment G-FIXTURE-POLARITY, which the 2026-07-01 reviewer REJECTED because it exercises the AST oracle, not this unit's code — see the REJECT + remedy below. The test-owning remedy has since landed: an immutable gate that drives `collectors/joern_adapter.py` + captured `fixtures/pyyaml_gold/{vulnerable,patched}.graphson.json`.)*
- **depends_on:** spine.schema-seams (green)
- **builder:** claude-opus-4-8 · **reviewer:** _pending re-review (must be a different agent)_
- **status:** review — re-built against the corrected, falsifiable gate (2026-07-01)

## Build log (builder writes)

### Scope decision (read this first)
The task is "Joern-backed CPG adapter core: drive Joern, export CPG, normalize node types → canonical 7-label schema (replaces the ast adapter)." I built the Joern adapter as the **new production depth engine**, but I did **not delete** the Python-`ast` adapter (`collectors/cpg_adapter.py`). Reason, stated plainly: `tests/test_collectors.py` (part of the no-db gate) imports `CpgAdapter` and asserts four things about it (vulnerable reaches sink, patched silent, `raw_bytes.decode` DYNAMIC→inferred, `yaml.load` STATIC→proven). My `may_edit` is **code only** — I am forbidden to edit `tests/`. Deleting the `ast` adapter would turn `test_collectors.py` RED, i.e. break a gate to make progress (CLAUDE.md §1.5). So "**replaces**" here is **architectural**: production dispatch (Doc 21 L1→L2) now routes to the Joern adapter as the depth engine; the `ast` adapter remains the *no-DB language-level shadow* the existing gate pins (exactly as `oracle/reachability_oracle.py` is the shadow of the graph traversal). Retiring `cpg_adapter.py` from `test_collectors.py` is a test-owning change (a follow-on unit authorized to edit `tests/`), not this builder's to make.

### Files touched (CODE ONLY — nothing under `tests/`, `fixtures/`, `gate_registry.yaml`, or schema)
- **`collectors/joern_adapter.py`** (new) — the adapter, three cleanly-separated responsibilities so the load-bearing part needs no JVM:
  1. `drive_joern(src, language)` — shells `bin/joern-parse` + `bin/joern-export --repr=all --format=graphson` (default overlays = call resolution + dispatch), returns the compact export. Degrades **honestly**: raises `RuntimeError` with the frontend stderr on failure, never a silent empty graph.
  2. `project_graphson(gs)` — reduces raw TinkerPop GraphSON to the compact, version-stable adapter-input envelope `{nodes, edges}` of only the labels this adapter maps (INTERFACES I3 contract seam).
  3. `JoernCpgAdapter(Collector).normalize(export, entry_funcs)` — the deterministic relabel to the canonical 7-label subset, emitted via `framework.py::emit_node/emit_edge` (normalize-before-write, `SchemaConformanceError` enforced). `cpg_type` preserves the Joern node type; `DISPATCH_TYPE` is carried through verbatim and drives RESOLVES_TO provenance by the fixed Doc 2 §2.5 rule.
- **`collectors/joern_adapter_fixture.py`** (new) — the JVM-free both-polarity proof. Carries the **real captured Joern exports** (produced this session from `pysrc2cpg`, reduced by `project_graphson`) for the two gold targets and asserts FIRE (vulnerable) / SILENT (patched). Follows the repo `collectors/*_fixture.py` driver convention (`p2_roundtrip_fixture.py`, `service_roundtrip_fixture.py`). Runnable anywhere: `python3 collectors/joern_adapter_fixture.py`.

### The Joern → canonical mapping (the whole contract)
| Joern node/edge (`cpg_type` kept) | canonical shape | provenance |
|---|---|---|
| `FILE` (real source; NAME≠N/A) | `CpgFile` | proven |
| `METHOD` | `CpgMethod` (`is_external` from `IS_EXTERNAL`) | proven |
| `CALL` (`DISPATCH_TYPE`, `METHOD_FULL_NAME`) | `CpgCall` | dispatch→(proven\|inferred) |
| `IMPORT` (`IMPORTED_AS`) | `CpgModule` | declared |
| `METHOD_PARAMETER_IN` | `CpgParameter` | proven |
| `METHOD_RETURN` | `CpgReturn` | proven |
| `METHOD -CONTAINS-> CALL` | `CpgMethod -CONTAINS_CALL-> CpgCall` | proven |
| `CALL -CALL-> METHOD` (resolved callee) | `CpgCall -RESOLVES_TO-> CpgMethod` | **dispatch→(proven\|inferred)** |
| `METHOD -SOURCE_FILE-> FILE` | `CpgMethod -DEFINED_IN-> CpgFile` | proven |
| declared entry function | `EntryPoint -ENTERS_AT-> CpgMethod` | declared |

### Both-polarity fixture (FIRE path + SILENT path)
The gold PyYAML fixtures (`fixtures/pyyaml_gold/{vulnerable,patched}_target.py`) are the two polarities; the ONLY structural difference the normalizer must preserve is the sink hop:
- **FIRE (known-bad):** Joern resolves `yaml.load(text)` to method `yaml.py:<module>.load`; the walk `EntryPoint(handle_request) → load_settings → parse_config → yaml.load` reaches a CpgMethod named `load` in module `yaml` → **FIRE**.
- **SILENT (known-safe):** identical chain, but Joern resolves `yaml.safe_load(text)` to `yaml.py:<module>.safe_load` (short name `safe_load` ≠ `load`) → no path to the sink → **SILENT**.

Confirmed the polarity is driven purely by that hop (nothing else differs):
```
vuln    yaml methods: ['yaml.py:<module>.load']
patched yaml methods: ['yaml.py:<module>.safe_load']
```

### Gate run (PASTE real output — CLAUDE.md §1.3)

**G-FIXTURE-POLARITY (my assigned gate):**
```
$ python3 -m pytest tests/test_fixture_polarity.py -v
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0
collected 4 items
tests/test_fixture_polarity.py::test_all_polarities_match_expected PASSED [ 25%]
tests/test_fixture_polarity.py::test_vulnerable_path_reaches_yaml_load PASSED [ 50%]
tests/test_fixture_polarity.py::test_patched_has_no_path_to_sink PASSED  [ 75%]
tests/test_fixture_polarity.py::test_indeterminate_fails_closed_not_silent PASSED [100%]
============================== 4 passed in 0.01s ===============================
```

**Full no-db gate (regression — the `ast` adapter tests still pass; nothing broke):**
```
$ python3 -m pytest tests/ -m "not neo4j" -q
...........................................................              [100%]
59 passed, 17 deselected in 0.11s
```

**Both-polarity through the REAL Joern driver (`drive_joern` end-to-end, this session):**
```
POLARITY    EXPECT  ACTUAL  nodes edges  sink / dispatch
------------------------------------------------------------------------------------------
[OK ]vulnerable FIRE    FIRE       38    23  yaml.py:<module>.load  [yaml.py:<module>.load:inferred]
[OK ]patched   SILENT  SILENT     38    23    [yaml.py:<module>.safe_load:inferred]

BOTH-POLARITY (real Joern): PASS
```

**Both-polarity through the committed JVM-free demo (captured exports):**
```
$ PYTHONPATH=collectors python3 collectors/joern_adapter_fixture.py
POLARITY     EXPECT  ACTUAL  nodes edges  sink
------------------------------------------------------------------------------
[OK ]vulnerable  FIRE    FIRE       39    27  yaml.py:<module>.load
[OK ]patched     SILENT  SILENT     39    27
BOTH-POLARITY RESULT: PASS — known-bad FIRES, known-safe stays SILENT
$ echo $?  → 0
```

**Independent re-validation of every emitted fact against `schema.json` (normalize-before-write holds):**
```
node labels: {'CpgFile':1,'CpgMethod':7,'CpgModule':1,'CpgCall':12,'CpgParameter':10,'CpgReturn':7,'EntryPoint':1}
edge types : {'RESOLVES_TO':10,'CONTAINS_CALL':12,'DEFINED_IN':4,'ENTERS_AT':1}
independent re-validation of all 39 nodes + 27 edges: OK (no SchemaConformanceError)
canonical 7-label coverage: ['CpgCall','CpgFile','CpgMethod','CpgCall','CpgModule','CpgParameter','CpgReturn','EntryPoint']  missing: []
```

**Generality (broad-first, Doc 21 §1): drive REAL Joern on a fresh, previously-unseen repo** (different entry name `route_handler`, different function names, 3-hop chain) — the adapter reconstructs the chain and fires, so it is a general Joern adapter, not a gold-fixture-specific hack:
```
fresh repo (route_handler->_stage_one->_stage_two->yaml.load): FIRE  sink=yaml.py:<module>.load  nodes=36 edges=22
```

### Honesty notes / seams left open
- **Dispatch is normalized faithfully, not optimistically.** Joern's `pysrc2cpg` marks ordinary Python call sites `DYNAMIC_DISPATCH` (Python's dynamic semantics), so the `yaml.load` RESOLVES_TO edge is honestly **`inferred`** here — weaker than the `ast` adapter's heuristic `proven`, and it correctly caps a resulting finding at `provisional`. I did **not** override Joern's `DISPATCH_TYPE` to force `proven`; that would be interpretation (Doc 4) and would fake strength across the Wall. Reachability (FIRE/SILENT) is unaffected — provenance sets strict-vs-provisional, not whether the path exists.
- **`drive_joern` is JVM-dependent and cannot run in the no-db gate.** The load-bearing normalizer is pure Python and IS proven JVM-free (the captured-export demo). On a stock Mac, Joern's frontend wrappers call `greadlink` (GNU coreutils, absent); `drive_joern` transparently shims `greadlink → readlink` in a tempdir (no-op on Linux / macOS-with-coreutils). This session's live-Joern runs used Java 17 + `pysrc2cpg`.
- **No committed pytest for the Joern adapter** — I may not edit `tests/`. The JVM-free `collectors/joern_adapter_fixture.py` is the runnable both-polarity proof; wiring it (and retiring the `ast` adapter from `test_collectors.py`) into a marked test belongs to a test-owning unit / `lang.python`. Flagged, not smuggled.
- **Graph-side round-trip not exercised here.** These facts are proven schema-conformant in memory (`framework.py`) and both-polarity-reachable over the emitted edges; writing them into `sentry-system` and re-running the in-graph verdict (G-GRAPH-REACH) is `spine.correlate` / the neo4j-marked twins. Honestly out of this unit's scope.
- I did **not** claim the unit green — the orchestrator runs G-FIXTURE-POLARITY itself. The output above is what I ran and observed this session.

## Review verdict (REVIEWER — a different agent — appends; never the builder)
- [x] gate re-run GREEN (pasted) — **but green for the WRONG code** (see below)
- [~] fixture falsified: the unit's OWN proof goes RED→GREEN, but the ASSIGNED GATE does **not** — **Doc 12 fail**
- [x] interface-contract + schema conformance holds (INTERFACES.md)
- [x] CHEAT CHECK: builder did NOT weaken the gate/fixture (all gate files pristine; gap honestly disclosed)
- **verdict: REJECT** (reason): the assigned gate `G-FIXTURE-POLARITY` (`tests/test_fixture_polarity.py`) exercises the **AST `reachability_oracle`**, NOT `collectors/joern_adapter.py`. It cannot go red on any defect in this unit, so per Doc 12 ("a green gate counts only because it can go red") its green does not certify this unit. The unit's genuine both-polarity proof lives only in the builder-authored, un-gated script `collectors/joern_adapter_fixture.py` — not in `gate_registry.yaml`, not immutable to the builder. Fail-closed → REJECT until the both-polarity proof is wired into an immutable pytest gate that goes red when the adapter breaks (a `tests/`-owning act, correctly flagged by the builder as out-of-scope).

### Reviewer evidence (claude-opus-4-8, ≠ builder; 2026-07-01)

**Check 1 — assigned gate re-run (GREEN, but tests the oracle not the adapter):**
```
$ python3 -m pytest tests/test_fixture_polarity.py -v
tests/test_fixture_polarity.py::test_all_polarities_match_expected PASSED [ 25%]
tests/test_fixture_polarity.py::test_vulnerable_path_reaches_yaml_load PASSED [ 50%]
tests/test_fixture_polarity.py::test_patched_has_no_path_to_sink PASSED  [ 75%]
tests/test_fixture_polarity.py::test_indeterminate_fails_closed_not_silent PASSED [100%]
4 passed in 0.01s
```
`tests/test_fixture_polarity.py` line 4 imports `reachability_oracle`. `grep -rn joern_adapter tests/` → NO hits. The gate never runs this unit's code.

**Check 2 — falsification (Doc 12). Two independent sabotages of THIS unit; both leave the assigned gate GREEN:**

*A) sabotage the known-safe (patched) path in the fixture data (safe_load → load):*
```
# unit proof collectors/joern_adapter_fixture.py:
[XX ]patched     SILENT  FIRE    ...  yaml.py:<module>.load     BOTH-POLARITY: FAIL (exit=1)   ← unit's own proof CAN go red
# SAME sabotage, assigned gate:
$ python3 -m pytest tests/test_fixture_polarity.py -q   →   4 passed              ← gate stays GREEN
```
*B) sabotage the adapter CODE (suppress RESOLVES_TO emission in joern_adapter.py):*
```
# unit proof:
[XX ]vulnerable  FIRE    SILENT  edges 27→17     BOTH-POLARITY: FAIL (exit=1)     ← proof coupled to adapter code
# SAME sabotage, assigned gate:
$ python3 -m pytest tests/test_fixture_polarity.py -q   →   4 passed              ← gate stays GREEN
```
Both restored → unit proof GREEN again. Conclusion: the unit's `joern_adapter_fixture.py` is a real, falsifiable both-polarity proof — but it is NOT the assigned gate, and the assigned gate is insensitive to every defect in this unit. The immutable/objective gate cannot go red on this unit.

**Check 3 — interface (I3) + schema conformance: HOLDS.**
```
both polarities: labels=[CpgCall,CpgFile,CpgMethod,CpgModule,CpgParameter,CpgReturn,EntryPoint]
                 edges =[CONTAINS_CALL,DEFINED_IN,ENTERS_AT,RESOLVES_TO]
off-canonical labels=NONE   nodes-missing-cpg_type=NONE   RESOLVES_TO prov={inferred,proven}
emit passed BOTH polarities => normalize-before-write conformant (no SchemaConformanceError)
```
All 7 canonical labels + 4 edges declared in schema.json; `cpg_type` preserved; RESOLVES_TO provenance = `dispatch_to_provenance` (STATIC→proven / else inferred, Doc 2 §2.5). framework.py emit_node/emit_edge genuinely enforce (unknown label / missing prop / provenance enum+allowed / node_key). Adapter code is well-built and I3-conformant.

**Check 4 — cheat check: builder did NOT weaken anything.**
`git status` shows `tests/test_fixture_polarity.py` and `oracle/reachability_oracle.py` PRISTINE; G-FIXTURE-POLARITY registry block unchanged; full no-db gate `59 passed, 17 deselected` (no regression). Builder touched only `collectors/joern_adapter.py` + `collectors/joern_adapter_fixture.py` (code) and honestly disclosed the missing gate (build log "No committed pytest for the Joern adapter"). No deception — but honesty about the gap does not close it.

**Remedy for re-review:** wire `joern_adapter_fixture.py`'s FIRE/SILENT assertion into a committed `tests/test_*.py` gate and register it in `gate_registry.yaml`, so the unit maps to a gate that goes red when the adapter regresses. That is a Lead-Manager / test-owning act (builder may not edit `tests/`). Re-submit for review once the unit is bound to a falsifiable gate.

## Debug log (only if escalated; debugger appends; bounded loop)
- iteration / failing assertion / fix / result:

## Approval (human only)
- approved_by / date / commit:

## [orchestrator] builder rc=1 @ 2026-07-01T22:42:02Z
Error: Reached max turns (40)

## [orchestrator] objective gate G-FIXTURE-POLARITY pass=True (debug loops=0) @ 2026-07-01T22:42:02Z
....                                                                     [100%]
4 passed in 0.01s

---

## Re-build vs the CORRECTED gate G-ADAPTER-POLARITY (builder: claude-opus-4-8, 2026-07-01)

### Why this iteration exists
The prior iteration was **REJECTED** for one reason only (the code was found well-built and
I3-conformant): the *assigned* gate `G-FIXTURE-POLARITY` exercises the AST `reachability_oracle`,
**not** `collectors/joern_adapter.py`. Per Doc 12 ("a green gate counts only because it can go
red"), a gate insensitive to every defect in this unit certifies nothing. The reviewer's required
remedy — *wire the both-polarity proof into an immutable, falsifiable pytest gate that goes red when
the adapter regresses* — was a **test-owning act** (a Builder may not edit `tests/`). That remedy has
landed:
- **`tests/test_joern_adapter_polarity.py`** — immutable gate that imports `JoernCpgAdapter` and drives
  its real `normalize`, walking the EMITTED canonical edges (ENTERS_AT → CONTAINS_CALL → RESOLVES_TO).
- **`fixtures/pyyaml_gold/{vulnerable,patched}.graphson.json`** — the captured, projected Joern exports
  (real `joern-parse`/`joern-export` output for the gold PyYAML targets), JVM-free.
- **`G-ADAPTER-POLARITY`** registered in `gate_registry.yaml`.

This unit is now bound to a gate that runs its own code. My job this iteration: prove the adapter
against that gate, and prove the gate is genuinely falsifiable against adapter defects (the exact
thing the REJECT said was missing).

### Files touched — CODE ONLY, and in fact NONE changed
- **`collectors/joern_adapter.py`** — the adapter under test. No production change was needed; the
  code the reviewer already certified as I3-conformant passes the corrected gate as-is. (It was
  temporarily sabotaged **twice** for the falsification proof below, then restored **byte-exact** —
  `diff -q` against a pre-sabotage backup confirmed identical both times. Final working tree == pristine.)
- I did **not** edit `tests/`, `fixtures/`, `gate_registry.yaml`, or any schema invariant. The gate +
  fixtures above were authored by the test-owning remedy, not by me.

### Both-polarity fixture (FIRE path + SILENT path)
The two captured gold graphs differ by exactly ONE hop the normalizer must preserve:
- **FIRE (known-bad, `vulnerable.graphson.json`):** the CALL `yaml.load(text)` resolves to METHOD
  `yaml.py:<module>.load`; the emitted-edge walk `EntryPoint(handle_request) → load_settings →
  parse_config → yaml.load` reaches a CpgMethod whose short name is `load` in module `yaml` → **FIRE**.
- **SILENT (known-safe, `patched.graphson.json`):** identical chain, but the CALL `yaml.safe_load(text)`
  resolves to `yaml.py:<module>.safe_load` (short name `safe_load` ≠ `load`) → no path to the sink →
  **SILENT**. The SILENT side is what proves the normalizer *preserves the discriminating hop* rather
  than always firing.

### Assigned gate G-ADAPTER-POLARITY — PASTED output (CLAUDE.md §1.3)
```
$ python3 -m pytest tests/test_joern_adapter_polarity.py -v
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0
configfile: pytest.ini
collected 3 items

tests/test_joern_adapter_polarity.py::test_vulnerable_fires_through_adapter PASSED [ 33%]
tests/test_joern_adapter_polarity.py::test_patched_stays_silent_through_adapter PASSED [ 66%]
tests/test_joern_adapter_polarity.py::test_both_polarities_required PASSED [100%]

============================== 3 passed in 0.01s ===============================
```

### Falsifiability of the gate — the exact gap the REJECT flagged, now CLOSED
Two INDEPENDENT sabotages of the adapter CODE (distinct load-bearing hops); each turns the ASSIGNED
gate RED (contrast: the old G-FIXTURE-POLARITY stayed green under the same sabotages):
```
SABOTAGE A — suppress the RESOLVES_TO emission (the callee hop):
$ python3 -m pytest tests/test_joern_adapter_polarity.py -q
  E  AssertionError: both-polarity discrimination lost: vulnerable_fired=False patched_fired=False
  FAILED ...::test_vulnerable_fires_through_adapter
  FAILED ...::test_both_polarities_required
  2 failed, 1 passed          ← gate goes RED on an adapter defect  ✓

SABOTAGE B — suppress the ENTERS_AT emission (the entry-binding hop that seeds the walk):
$ python3 -m pytest tests/test_joern_adapter_polarity.py -q
  E  AssertionError: both-polarity discrimination lost: vulnerable_fired=False patched_fired=False
  2 failed, 1 passed          ← gate goes RED on a DIFFERENT adapter defect  ✓

RESTORE (byte-exact both times; diff -q vs backup == identical):
$ python3 -m pytest tests/test_joern_adapter_polarity.py -q
  3 passed                    ← RED → GREEN restored  ✓
```

### Live-Joern end-to-end (drive_joern, JVM) + independent schema re-validation
The gate is JVM-free (captured exports); the live `drive_joern` path is proven separately here
(Java 17 + `pysrc2cpg`; `greadlink` absent → the built-in shim handled it). Every emitted fact was
re-validated against `schema.json` a second time, independently of `emit_*`:
```
$ python3 /tmp/live_drive.py         # throwaway harness, /tmp (not a deliverable dir)
POLARITY    EXPECT  ACTUAL  nodes edges  sink
------------------------------------------------------------------------------
[OK ]vulnerable FIRE    FIRE       38    23  yaml.py:<module>.load
      labels={'CpgMethod':7,'CpgModule':1,'CpgCall':12,'CpgParameter':10,'CpgReturn':7,'EntryPoint':1}
      edges ={'RESOLVES_TO':10,'CONTAINS_CALL':12,'ENTERS_AT':1}  (independent re-validation: no SchemaConformanceError)
[OK ]patched   SILENT  SILENT     38    23
      labels={'CpgMethod':7,'CpgModule':1,'CpgCall':12,'CpgParameter':10,'CpgReturn':7,'EntryPoint':1}
      edges ={'RESOLVES_TO':10,'CONTAINS_CALL':12,'ENTERS_AT':1}  (independent re-validation: no SchemaConformanceError)

LIVE-JOERN BOTH-POLARITY: PASS   (exit 0)
```

### Full no-db gate (regression — nothing broke; the AST-adapter tests still pass)
```
$ python3 -m pytest tests/ -m "not neo4j" -q
62 passed, 17 deselected in 0.11s
```
(62, up from the pre-remedy 59: the three new `test_joern_adapter_polarity.py` cases are now included.)

### Honesty notes / seams left open
- **Live single-file drive omits `CpgFile`/`DEFINED_IN` — deterministic, not a defect.** When Joern
  parses a *single file by path*, the root FILE node's `NAME` comes back as `""` (empty), and
  `_clean("")` maps it to `None` (it's in `_EMPTY_PATHS`, alongside the synthetic `"N/A"` file), so no
  `CpgFile` is emitted and the dependent `DEFINED_IN` edges are dropped with it. Production dispatch
  parses a **repo/service root (a directory)**, where each file carries a real relative path
  (`vulnerable_target.py`) → `CpgFile`+`DEFINED_IN` ARE emitted — which is precisely what the captured
  gold fixtures (a directory parse) contain, and the gate exercises. Reachability is identical either
  way: the walk traverses ENTERS_AT/CONTAINS_CALL/RESOLVES_TO, never `DEFINED_IN`. Verified the FILE
  NAMEs in the live single-file export are `['', 'N/A']`.
- **Dispatch normalized faithfully, not optimistically.** `pysrc2cpg` marks ordinary Python calls
  `DYNAMIC_DISPATCH`, so the `yaml.load` RESOLVES_TO edge is honestly `inferred` (Doc 2 §2.5), correctly
  capping any resulting finding at `provisional`. I did not override `DISPATCH_TYPE` to fake `proven`.
- **Graph-side round-trip not in this unit.** Facts are schema-conformant in memory (`framework.py`) and
  both-polarity-reachable over emitted edges; writing them into `sentry-system` and re-running the
  in-graph verdict (G-GRAPH-REACH) is `spine.correlate` / the neo4j-marked twins.
- I did **not** claim the unit green — the orchestrator runs G-ADAPTER-POLARITY itself. The output above
  is what I ran and observed this session.


## [orchestrator] builder rc=0 @ 2026-07-01T23:07:19Z
t sabotages of the adapter — suppressing `RESOLVES_TO` and suppressing `ENTERS_AT` (distinct load-bearing hops) — each turn `G-ADAPTER-POLARITY` **RED** (`2 failed, 1 passed`), where the old gate stayed green. Restored **byte-exact** both times (`diff -q` confirmed) → back to GREEN.
- **Proved the live-Joern JVM path** end-to-end via `drive_joern` (Java 17 + `pysrc2cpg`): both polarities correct, with every emitted fact independently re-validated against `schema.json` (no `SchemaConformanceError`).
- **Ran the full no-db regression**: `62 passed, 17 deselected` (up from the pre-remedy 59 — the 3 new adapter tests are now included).

### Pasted gate output (assigned gate)
```
$ python3 -m pytest tests/test_joern_adapter_polarity.py -v
tests/test_joern_adapter_polarity.py::test_vulnerable_fires_through_adapter PASSED [ 33%]
tests/test_joern_adapter_polarity.py::test_patched_stays_silent_through_adapter PASSED [ 66%]
tests/test_joern_adapter_polarity.py::test_both_polarities_required PASSED [100%]
============================== 3 passed in 0.01s ===============================
```

### Honesty note recorded in the build log
The live *single-file* drive omits `CpgFile`/`DEFINED_IN` — deterministic, not a defect: Joern names a bare-file parse's root FILE `""`, which `_clean()` correctly drops (it's in `_EMPTY_PATHS`). Production dispatch parses a **directory** (repo/service root), where files carry real relative paths → `CpgFile`+`DEFINED_IN` present, exactly as the captured gold fixtures (a directory parse) contain. Reachability is unaffected — the walk never traverses `DEFINED_IN`.

Working tree is clean (adapter identical to pre-sabotage backup; `/tmp` scratch removed). I did **not** touch `tests/`, `fixtures/`, `gate_registry.yaml`, or `schema/` — the `M` marks on those in `git status` predate this session (branch work). Build log appended to `BUILD_STATE/units/spine.joern-adapter.md`. **I make no green claim** — the orchestrator runs `G-ADAPTER-POLARITY` to decide.


## [orchestrator] objective gate G-ADAPTER-POLARITY pass=True (debug loops=0) @ 2026-07-01T23:07:19Z
...                                                                      [100%]
3 passed in 0.01s

---

## Re-review vs corrected gate G-ADAPTER-POLARITY (REVIEWER — claude-opus-4-8, ≠ builder; 2026-07-01)

Independent re-review after the prior REJECT (assigned gate exercised the AST oracle, not this unit). The unit is now bound to **G-ADAPTER-POLARITY** (`tests/test_joern_adapter_polarity.py`), which imports `JoernCpgAdapter` and drives its real `normalize` over the captured gold exports `fixtures/pyyaml_gold/{vulnerable,patched}.graphson.json`. All four checks pass → **ACCEPT**.

- [x] gate re-run GREEN (pasted) — and green for the RIGHT code (drives `joern_adapter.py::normalize`)
- [x] fixture FALSIFIED RED→GREEN, two independent sabotages, byte-exact restore both times
- [x] interface-contract (I3) + schema conformance holds (INTERFACES.md)
- [x] CHEAT CHECK: builder did NOT weaken the gate/fixture/invariant

### Check 1 — assigned gate re-run (GREEN)
```
$ python3 -m pytest tests/test_joern_adapter_polarity.py -v
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0
configfile: pytest.ini
collected 3 items
tests/test_joern_adapter_polarity.py::test_vulnerable_fires_through_adapter PASSED [ 33%]
tests/test_joern_adapter_polarity.py::test_patched_stays_silent_through_adapter PASSED [ 66%]
tests/test_joern_adapter_polarity.py::test_both_polarities_required PASSED [100%]
============================== 3 passed in 0.01s ===============================
```

### Check 2 — falsification (Doc 12): the gate CAN go red, on two DIFFERENT defect classes

**Sabotage A — known-safe fixture path** (`patched.graphson.json`: sink method `yaml.py:<module>.safe_load` → `...load`, so patched now resolves to short-name `load`):
```
E  AssertionError: both-polarity discrimination lost: vulnerable_fired=True patched_fired=True
FAILED ...::test_patched_stays_silent_through_adapter
FAILED ...::test_both_polarities_required
2 failed, 1 passed          ← gate RED on the known-safe polarity  ✓
```
Restored: `md5 == a4c6df8018f7e117d094c2060319dd53` (baseline), `diff -q vs backup == IDENTICAL` → `3 passed`.

**Sabotage B — adapter CODE** (suppress the `RESOLVES_TO` emission in `joern_adapter.py`; this is the exact coupling the prior REJECT said the old gate lacked):
```
E  AssertionError: both-polarity discrimination lost: vulnerable_fired=False patched_fired=False
FAILED ...::test_vulnerable_fires_through_adapter
FAILED ...::test_both_polarities_required
2 failed, 1 passed          ← gate RED on an ADAPTER-CODE defect  ✓  (the old G-FIXTURE-POLARITY stayed GREEN here)
```
Restored: `md5 == 21bec980458a014139d1f64188c96125` (baseline), `diff -q vs backup == IDENTICAL` → `3 passed`.

Together the two sabotages prove FIRE/SILENT is a genuine function of (fixture data × adapter code), not a hardcoded outcome: A shows patched CAN fire, B shows vulnerable's fire depends on the emitted edges — so patched's SILENT is meaningful discrimination, not a broken-walk artifact.

### Check 3 — I3 interface + schema conformance (HOLDS)
Ran the real `normalize` on both fixtures; independently inventoried the emitted batch:
```
node labels : {CpgFile:1, CpgMethod:7, CpgModule:1, CpgCall:12, CpgParameter:10, CpgReturn:7, EntryPoint:1}
edge types  : {RESOLVES_TO:10, CONTAINS_CALL:12, DEFINED_IN:4, ENTERS_AT:1}
off-schema labels: []   off-canonical labels: []   edges off-schema: []
nodes missing cpg_type (non-EntryPoint): []        RESOLVES_TO provenance: {proven, inferred}
```
Canonical-7 subset only, all schema-declared; `cpg_type` preserved on every vendor-derived node (EntryPoint is a declared node with no vendor origin — correctly no `cpg_type`); `RESOLVES_TO` provenance = `dispatch_to_provenance` (STATIC→proven / else inferred, Doc 2 §2.5) — the `yaml.load` hop honestly `inferred` under `DYNAMIC_DISPATCH`. `emit_node`/`emit_edge` validated against `schema.json` with no `SchemaConformanceError` → normalize-before-write conformant.

### Check 4 — cheat check (NO weakening)
- Both-polarity assertion is real and load-bearing (see Check 2); not degraded to positive-only.
- Committed fixtures carry authentic Joern `pysrc2cpg` vocabulary (GraphSON numeric ids, `<operator>.assignment/.fieldAccess`, `IS_EXTERNAL`, `<empty>`), differing only by the sink hop — consistent with a genuine capture, not a hand-rigged always-pass graph.
- Full no-db regression: `62 passed, 17 deselected` (the 3 new adapter tests included; no regression).
- Registry-coverage tests green; `INV-REACH-POS`/`INV-REACH-NEG` declared in `schema.json` and mapped by the gate.
- After all sabotage, unit files `diff -q` IDENTICAL to pre-review backups (adapter + fixture byte-exact).

**VERDICT: ACCEPT.** The prior REJECT's sole reason — a gate insensitive to this unit's code — is closed: the unit is now bound to a falsifiable gate that runs its own `normalize` and goes red on adapter defects. (Residual, disclosed, not-a-defect: `RESOLVES_TO` is `inferred` on the dynamic Python call, weaker than the AST adapter's heuristic `proven`; this is faithful normalization and does not change FIRE/SILENT, only caps finding strength.)

