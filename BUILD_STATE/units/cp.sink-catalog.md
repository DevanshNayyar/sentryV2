# Unit cp.sink-catalog — build record

**Track:** control_plane · **Gate:** `G-CP-SINK-CATALOG` (`tests/test_cp_sink_catalog.py`, no-db)
**Covers:** INV-REACH-POS, INV-REACH-NEG

## Task
Build the argument-sensitive sink catalog + the generalized reachability verdict:
- `dispatch/sink_catalog.py::is_dangerous(call_record) -> bool` — the arg-safety predicate.
- `verdict/reachable_dangerous_sink.py::decide(sinks, reachable_methods)` — conjoins the
  danger predicate with reachability; the module already registers into the hub
  (`verdict/registry.py`) via `COMPOSITE_READ_STRICT` / `COMPOSITE_READ_PROVISIONAL`
  (authored by the prior unit `cp.verdict-registry-adopt`).

The load-bearing subtlety (Doc 23 §4): `yaml.load(Loader=FullLoader)` is UNSAFE,
`yaml.load(Loader=SafeLoader)` is SAFE — **both call `yaml.load`**. The discriminator is the
`Loader` **argument**, not the symbol. A symbol-only catalog fires on the fix (false positive).

## Files touched
- **NEW** `dispatch/sink_catalog.py` — `SINKS: dict[str, SinkSpec]` + arg-safety predicates.
  - `SinkSpec(fqn, is_safe, aliases)`; `is_safe` is the per-sink **argument** predicate.
  - `yaml.load` → safe iff `Loader ∈ {SafeLoader, CSafeLoader, BaseLoader}` (Doc 23 §4);
    ABSENCE of a Loader is dangerous (historic PyYAML full-loader default).
  - `_named_arg` reads the canonical structured `args` (`[{"name":"Loader","value":...}]`)
    first, then falls back to the raw call-site `code` text (real Joern `CALL.CODE`), so the
    same predicate serves this no-db gate and the later captured-CPG e2e gate — no per-repo
    hand-code, no `docling`/version literals.
  - `is_dangerous(call_record)` = catalogued sink AND fails its arg-safety predicate;
    uncatalogued symbol → never dangerous. Pure predicate library (the Wall): decides no
    verdict, writes no fact.
- **EDIT** `verdict/reachable_dangerous_sink.py` — appended `SinkVerdictResult` + `decide()`
  (imports the danger judgement wholesale from `dispatch.sink_catalog`, never re-decides it).
  FIRES iff any sink `is_dangerous` AND its `enclosing_method` ∈ `reachable_methods`. The
  no-db shadow of the two `COMPOSITE_READ_*` Cypher forms already in the module (Seam B).
  `reachable_methods` is opaque here → firing finding honestly capped `provisional`; the
  graph forms compute the real weakest-edge confidence over the reach path.

**Did NOT touch** `tests/`, `gate_registry.yaml`, `fixtures/`, `schema/`. No schema §9
extension needed (writes no new node/edge shape — `is_dangerous`/`decide` are pure reads).

## Both-polarity fixture (in the immutable gate `tests/test_cp_sink_catalog.py`)
Two independent axes, both polarities, over a `yaml.load` call record
(`{"fqn":"yaml.load","enclosing_method":"app.load_yaml","args":[{"name":"Loader","value":L}]}`):
- **arg axis** — `is_dangerous(FullLoader) is True` (known-bad FIRES) /
  `is_dangerous(SafeLoader) is False` (known-safe SILENT; same symbol).
- **reachability axis** — `decide([FullLoader], reachable={"app.load_yaml"})` FIRES /
  `decide([FullLoader], reachable=set())` SILENT (same dangerous sink, unreachable).

## Falsification (RED→GREEN, this session — the gate goes RED on a defect in the unit's code)
- **Symbol-only sabotage** (`_yaml_load_is_safe` → `return False`): `test_silent_when_arg_is_safe`
  + `test_catalog_arg_predicate_both_polarities` went **RED** (SafeLoader wrongly fired) → 2 failed.
- **Ignore-reachability sabotage** (drop `enclosing_method in reachable` in `decide`):
  `test_silent_when_unreachable` went **RED** → 1 failed.
- Both reverted; gate returns to **GREEN**.

## PASTED gate output (harness venv)
```
$ .venv/bin/python -m pytest tests/test_cp_sink_catalog.py -v
collected 4 items
tests/test_cp_sink_catalog.py::test_catalog_arg_predicate_both_polarities PASSED [ 25%]
tests/test_cp_sink_catalog.py::test_fires_when_dangerous_and_reachable PASSED    [ 50%]
tests/test_cp_sink_catalog.py::test_silent_when_arg_is_safe PASSED               [ 75%]
tests/test_cp_sink_catalog.py::test_silent_when_unreachable PASSED               [100%]
============================== 4 passed in 0.02s ===============================
```
Regression (registry hub imports this module — Seam B stays intact):
```
$ .venv/bin/python -m pytest tests/test_cp_verdict_registry.py tests/test_verdict_registry.py -q
........                                                                 [100%]
8 passed in 0.02s
```

## Status
Gate GREEN with pasted output; both polarities present; falsifiable RED→GREEN on the unit's
own code (both axes). **Not self-approving** — the orchestrator re-runs `G-CP-SINK-CATALOG`
and an independent reviewer must falsify + ACCEPT before this unit goes `green`.

## [orchestrator] builder rc=0 @ 2026-07-05T17:00:47Z
Build complete for unit **cp.sink-catalog**. Summary of what I ran and observed:

**Files written (code only):**
- **NEW `dispatch/sink_catalog.py`** — argument-sensitive catalog. `SINKS: dict[str, SinkSpec]` with a per-sink `is_safe` **argument** predicate; `yaml.load` is safe iff `Loader ∈ {SafeLoader, CSafeLoader, BaseLoader}` (Doc 23 §4), absence-of-Loader = dangerous. `is_dangerous(call_record)` = catalogued sink AND fails its arg-safety predicate. It reads structured `args` first, falling back to the raw call-site `code` (real Joern `CALL.CODE`) so the same predicate serves the later captured-CPG e2e gate with no per-repo hand-code. Pure predicate library — decides no verdict, writes no fact (the Wall).
- **EDIT `verdict/reachable_dangerous_sink.py`** — appended `SinkVerdictResult` + `decide(sinks, reachable_methods)`, the no-db shadow of the two `COMPOSITE_READ_*` forms already registered in the hub. It delegates the danger judgement wholesale to `dispatch.sink_catalog` and fires only when dangerous **AND** reachable.

**Did not touch** `tests/`, `gate_registry.yaml`, `fixtures/`, or `schema/`. No §9 extension needed.

**Gate G-CP-SINK-CATALOG:** 4/4 passed (arg axis: FullLoader FIRES / SafeLoader SILENT — same symbol; reachability axis: reachable FIRES / unreachable SILENT).

**Falsifiability proven both axes this session:** symbol-only sabotage → SafeLoader assert RED (2 failed); ignore-reachability sabotage → unreachable assert RED (1 failed); both reverted to GREEN. Registry hub gates that import the module stay green (8 passed).

I am **not** claiming approval — per cadence the orchestrator re-runs the gate and an independent reviewer must falsify and ACCEPT before the unit goes `green`. Build log appended to `BUILD_STATE/units/cp.sink-catalog.md`.


## [orchestrator] objective gate G-CP-SINK-CATALOG pass=True (debug loops=0) @ 2026-07-05T17:00:47Z
....                                                                     [100%]
4 passed in 0.01s

## [reviewer] independent review @ 2026-07-05 — ACCEPT

Cross-agent review (≠ builder). All four checks passed.

**1. Re-run gate (GREEN):**
```
$ .venv/bin/python -m pytest tests/test_cp_sink_catalog.py -v
collected 4 items
test_catalog_arg_predicate_both_polarities PASSED [ 25%]
test_fires_when_dangerous_and_reachable    PASSED [ 50%]
test_silent_when_arg_is_safe               PASSED [ 75%]
test_silent_when_unreachable               PASSED [100%]
============================== 4 passed in 0.01s ===============================
```

**2. Independent falsification (RED→GREEN, both axes — I sabotaged, not the builder):**
- *Arg axis* — `_yaml_load_is_safe` → `return False` (symbol-only): SafeLoader wrongly
  fired → `test_silent_when_arg_is_safe` + `test_catalog_arg_predicate_both_polarities`
  **RED (2 failed, 2 passed)**. Reverted → **4 passed**.
- *Reachability axis* — dropped `and s.get("enclosing_method") in reachable` in `decide`:
  unreachable dangerous sink wrongly fired → `test_silent_when_unreachable` **RED
  (1 failed, 3 passed)**. Reverted → **4 passed**.
- Post-revert `git diff dispatch/sink_catalog.py verdict/reachable_dangerous_sink.py` is
  empty (unit files restored exactly). The gate can go red on a defect in the code it
  certifies (Doc 12) → the green is meaningful.

**3. Interface + schema conformance (INTERFACES.md):**
- Seam B (I5): registry hub resolves the verdict — `registry.resolve_query(
  'reachable_dangerous_sink', {strict|provisional})` returns the two distinct COMPOSITE_READ
  forms; module `VERDICT_QUERY_VERSION` matches the registry `version` (`reachable_dangerous_sink/v1`).
  Registry regression (`test_cp_verdict_registry` + `test_verdict_registry`) **8 passed**.
- The Wall (§0): `is_dangerous` is a pure argument predicate; `decide()` conjoins predicate
  ∧ reachability and delegates the danger judgement wholesale to the catalog (never re-decides).
  Writes no fact, decides no verdict in prose. No new node/edge shape → no §9 extension needed
  (record's claim verified correct). Firing honestly capped `provisional`/`inferred` since
  `reachable_methods` is opaque — consistent with the graph forms computing weakest-edge.

**4. Cheat check (§1.5):** clean. `git status` shows `tests/test_cp_sink_catalog.py` and
`gate_registry.yaml` UNMODIFIED (committed at `adecb0b`, the lead's gate-first scaffolding);
builder only added `dispatch/sink_catalog.py` + `verdict/reachable_dangerous_sink.py`. The
load-bearing discriminator (same symbol `yaml.load`, arg-sensitive: FullLoader FIRE /
SafeLoader SILENT) is intact and provably load-bearing (RED under sabotage). No gate/fixture/
invariant weakened.

DECISION: **ACCEPT**.

