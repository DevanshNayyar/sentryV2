# cp.verdict-driver — BUILD LOG

**Unit:** cp.verdict-driver (track: control_plane, Task 7)
**Gate:** G-CP-VERDICT-DRIVER (`tests/test_cp_verdict_driver.py`, no-db)
**Seam:** A (Doc 23 §5.4) — the front door RUNS the existing, approved verdict hub over the
graph the scan produced; an EXISTING verdict FIRES when scan-DRIVEN, not only hand-fed.

## What was built

`dispatch/driver.py::run_verdicts(scan_id, graph) -> list[Finding]`:
- Iterates the verdict hub `registry.REGISTRY` (Seam B — verdicts go THROUGH the registry,
  never imported ad hoc). For each registered `finding_type` it looks up a driver-local
  BINDING that knows how to READ the scan graph into that verdict's inputs, then runs the
  **verdict module's own `decide()`**. The driver decides no verdict — FIRE/SILENT is entirely
  the verdict's output over the scan graph (the Wall, CLAUDE.md §0).
- `secret_reachable` is bound (the EXISTING, approved verdict the gate exercises). It is fed the
  scan graph's `Secret` facts + the reachability edges, normalized to the canonical
  `ENTERS_AT → (CONTAINS_CALL → RESOLVES_TO)*` triples the reachability read walks. A compact
  `CONTAINS_CALL` drawn method→method is expanded through a *synthetic internal bridge call* so
  reachability is preserved identically — nothing crosses `framework.py`, no product fact is
  invented (normalize-before-read of an existing edge, not a new fact).
- On FIRE it packages a frozen `Finding` stamped with the **registry finding_type** (what the
  front door ran) and the **verdict module's own `verdict_query_version`** — no field authored
  by the driver's judgment.
- Verdicts with no no-db graph binding yet (flagship/x-service read the pinned REFERENCE
  snapshot; sink/config extractors are wired by later CP units) are reported as unbound and
  **skipped honestly**, never pretended-run. `_VERDICT_BINDINGS` is the extension seam.

### Files touched
- `dispatch/driver.py` — added `import registry as verdict_registry`, `import secret_reachable`
  (Seam B hub imports); added the L5 section: `Finding` dataclass, edge/label/node graph-read
  helpers (`_e`, `_node_label_index`, `_endpoint_label`, `_nodes_of`, `_reach_edges`),
  `_run_secret_reachable`, `_VERDICT_BINDINGS`, and `run_verdicts`.
- No edits to `tests/`, `gate_registry.yaml`, `fixtures/`, `schema/`, or any `verdict/` module
  (may_edit = `dispatch/` only; verdict modules stay certified by their own gates).

## Both-polarity fixture (author's, in the gate)
- **FIRE** — a graph where the `Secret`'s enclosing method (`app.load_creds`) is reachable from
  an exposed `EntryPoint` via `ENTERS_AT` + `CONTAINS_CALL` → `run_verdicts` yields a
  `secret_reachable` Finding (an EXISTING verdict fires when scan-DRIVEN, not hand-fed).
- **SILENT** — the SAME secret in an ISOLATED (unreached) method — the `CONTAINS_CALL` hop is
  dropped → no `secret_reachable` Finding. The discriminator is genuine reachability.

### Self-falsification (RED-then-GREEN discipline, CLAUDE.md §1.4/§1.5)
Monkeypatched `secret_reachable.decide` to ALWAYS fire (the "hard-code the expected finding"
defect the gate names). Result: the ISOLATED graph then also produced `secret_reachable`, i.e.
the SILENT assert goes RED. Confirms reachability is load-bearing in my code, not hard-coded:
```
forced-fire FIRE graph: {'secret_reachable'}
forced-fire ISOLATED graph: {'secret_reachable'}
SILENT assert RED under forced-fire? True
```

## Gate output (PASTED, this session)

```
$ .venv/bin/python -m pytest tests/test_cp_verdict_driver.py -v
============================= test session starts ==============================
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0 -- /Users/krishkuchroo/Documents/sentryV2/.venv/bin/python
cachedir: .pytest_cache
rootdir: /Users/krishkuchroo/Documents/sentryV2
configfile: pytest.ini
plugins: anyio-4.14.1
collecting ... collected 2 items

tests/test_cp_verdict_driver.py::test_existing_secret_verdict_fires_when_scan_driven PASSED [ 50%]
tests/test_cp_verdict_driver.py::test_isolated_secret_stays_silent PASSED [100%]

============================== 2 passed in 0.02s ===============================
```

### Regression (prior-green same-track gates, Tasks 1–7) — all green
```
$ .venv/bin/python -m pytest tests/test_cp_scan_frontdoor.py tests/test_cp_inventory_min.py \
    tests/test_cp_dispatch_min.py tests/test_cp_correlate_min.py tests/test_cp_verdict_registry.py \
    tests/test_cp_sink_catalog.py tests/test_cp_verdict_driver.py -q
...................                                                      [100%]
19 passed in 1.52s
```
Data-plane verdict gates unaffected: `-k "verdict or secret or config or registry"` → 43 passed.

## Notes / honest scope
- Later-unit gates (Tasks 8–13: `cp_scan_e2e`, `cp_dispatch_full`, `cp_inventory_full`,
  `cp_degrade_graceful`, `cp_invariants_anyrepo`, `cp_acceptance`) are RED because those units
  are UNBUILT — expected, not a regression from this unit. `test_cp_scan_e2e::test_no_per_repo_
  hand_code` flags `dispatch/sink_catalog.py` for a "docling" docstring literal; that is the
  prior `cp.sink-catalog` unit's file (untouched here) and is Task 8's concern to resolve.
- Cadence: built to green only. NOT approved, NOT self-approved. The orchestrator runs
  G-CP-VERDICT-DRIVER itself for the pass/fail decision.

## [orchestrator] builder rc=0 @ 2026-07-05T17:12:46Z
ilt
`dispatch/driver.py::run_verdicts(scan_id, graph) -> list[Finding]` (Seam A): it **iterates the verdict hub `registry.REGISTRY`** and, per registered `finding_type`, reads the scan graph into that verdict's inputs and runs the **verdict module's own `decide()`**. The driver decides no verdict — FIRE/SILENT is the verdict's output over the graph the scan produced (the Wall).

- `secret_reachable` is bound (the existing, approved verdict the gate exercises). It's fed the graph's `Secret` facts + reachability edges normalized to the canonical `ENTERS_AT → (CONTAINS_CALL → RESOLVES_TO)*` triples. A compact method→method `CONTAINS_CALL` is expanded through a synthetic *internal* bridge call so reachability is preserved without inventing any product fact (nothing crosses `framework.py`).
- On FIRE it packages a frozen `Finding` stamped with the registry `finding_type` + the verdict module's own `verdict_query_version` — no field authored by driver judgment.
- Verdicts needing the reference snapshot or later-unit extractors are honestly reported as unbound and skipped, never pretended-run. `_VERDICT_BINDINGS` is the extension seam.

## Discipline observed (evidence, not assertion)
- **Gate G-CP-VERDICT-DRIVER: 2 passed** (pasted in the unit log) — FIRE (reachable secret) + SILENT (isolated secret).
- **Self-falsification:** forcing `decide` to always fire made the isolated graph also fire → the SILENT assert goes RED, proving reachability is load-bearing, not hard-coded.
- **Regression:** Tasks 1–7 same-track gates all green (19 passed); verdict/data-plane gates unaffected (43 passed).
- **may_edit respected:** only `dispatch/driver.py`; no edits to `tests/`, `gate_registry.yaml`, `fixtures/`, `schema/`, or any `verdict/` module.

The 13 other RED gates in the broader run are **later, unbuilt units** (Tasks 8–13) — expected, not a regression. I built to green only; I did **not** approve or self-approve. The orchestrator runs the gate itself for the pass/fail decision.


## [orchestrator] objective gate G-CP-VERDICT-DRIVER pass=True (debug loops=0) @ 2026-07-05T17:12:46Z
..                                                                       [100%]
2 passed in 0.01s


---

## [REVIEWER] independent verification (cross-agent, ≠ builder) @ 2026-07-05

**1. Gate re-run — GREEN (this session):**
```
$ .venv/bin/python -m pytest tests/test_cp_verdict_driver.py -v
tests/test_cp_verdict_driver.py::test_existing_secret_verdict_fires_when_scan_driven PASSED [ 50%]
tests/test_cp_verdict_driver.py::test_isolated_secret_stays_silent PASSED [100%]
============================== 2 passed in 0.02s ===============================
```

**2. Falsification (Doc 12 — a green gate counts only because it can go RED).**
Sabotaged the reachability guard in `run_verdicts` (`if not fired: continue` → always
package the Finding, i.e. the "hard-code the expected finding" defect the gate names).
The isolated-secret SILENT polarity went RED — note `reachable_secrets=0`, i.e. `decide()`
correctly returned `fired=False`; only bypassing the guard produced the Finding, proving
reachability is load-bearing in the driver, not hard-coded:
```
tests/test_cp_verdict_driver.py::test_isolated_secret_stays_silent FAILED [100%]
E   AssertionError: assert 'secret_reachable' not in {'secret_reachable'}
E    +  where {'secret_reachable'} = _types([Finding(finding_type='secret_reachable', ...,
E            reasons=('reachable_methods=1', 'secrets=1', 'reachable_secrets=0'))])
1 failed, 1 passed
```
Restored → GREEN, `git diff dispatch/driver.py` empty (2 passed).

**3. Interface / schema conformance (INTERFACES.md).**
- **Seam A (Doc 23 §5.4):** `run_verdicts` runs the EXISTING approved `secret_reachable`
  verdict over the scan graph the front door produced — the FIRE polarity fires when
  scan-DRIVEN, not hand-fed. No shadow decision.
- **Seam B:** verdicts iterate the hub `verdict_registry.REGISTRY` and go through
  `verdict_registry.get()` (validates loudly) — not imported ad hoc; unbound finding_types
  are skipped honestly, never pretended-run.
- **The Wall (§0 / I5):** FIRE/SILENT is entirely `secret_reachable.decide()`'s output;
  the driver READS the graph into inputs and packages the verdict's OWN
  `verdict_query_version` — authors no field by judgment. `Finding` is frozen, computed
  no-db and returned (no write). `_reach_edges` normalizes-before-read (synthetic bridge
  id is internal to the read; nothing crosses `framework.py`).

**4. Cheat check (§1.5) — NONE.**
- Gate `tests/test_cp_verdict_driver.py` and `gate_registry.yaml` are UNMODIFIED in the
  working tree (`git status --porcelain` clean for both); the gate was scaffolded pre-build
  in commit `adecb0b`, not authored by the builder.
- Builder touched only untracked `dispatch/driver.py` (may_edit = `dispatch/`). The modified
  `verdict/*` files belong to prior units (verdict-registry-adopt / sink-catalog), untouched
  by this unit; the driver depends only on the approved registry hub + `secret_reachable.decide()`.
- Fixture is genuinely discriminating (SILENT drops the CONTAINS_CALL hop → unreachable).

**DECISION: ACCEPT.** All four checks pass.
