# cp.degrade-graceful — build record

**Gate:** `G-CP-DEGRADE` (`tests/test_cp_degrade_graceful.py`) — covers `INV-OBS-NOPROVEN`.
**Task:** frontend-less service → labeled Observation/indeterminate (never dropped, never crash, no phantom CpgMethod).

## What I built

Added `degrade_observations(inv, commit_sha=_NO_COMMIT)` + a small `_DegradeCollector`
to **`dispatch/driver.py`** (the only file touched — no `tests/`, `fixtures/`,
`gate_registry.yaml`, or schema edits).

- **The rule:** a service whose `primary_language` has **no wired Joern CPG frontend**
  (or is undetermined / `None`) cannot be mapped to `CpgMethod` facts, so it is
  **recorded as a labeled `Observation`** rather than dropped or forced through a frontend
  that cannot parse it. Never a phantom `CpgMethod`, never silence (Doc 21 L3).
- **The complement invariant:** the set of degradable languages is the exact complement of
  the router's dispatch set — I import `router._JOERN_FRONTENDS` (the single source of
  truth) so wiring a new frontend both starts dispatch **and** stops degradation for that
  language together. There is no second hard-coded language list to drift.
- **Seam / Wall respected:** the Observation is emitted **through `collectors/framework.py`**
  (`_DegradeCollector(framework.Collector).emit_node("Observation", …)`), i.e.
  normalize-before-write. Because `Observation.provenance_allowed` excludes `'proven'`,
  `framework.validate_node` structurally **rejects a proven degrade** (INV-OBS-NOPROVEN) —
  the honest cap is `'inferred'`. The driver authors no `CpgMethod` and decides no verdict.
- **Identity:** `uid = framework.synthesize_uid(scan_id, "degraded_service", root, 0, 0, name)`
  → deterministic, so a re-scan MERGEs the marker instead of duplicating it. `service_id`
  is stamped (an optional Observation prop) via the service binding.
- `commit_sha` defaults to the local sentinel because the L0 inventory carries no commit;
  the live scan can thread the resolved `ctx.commit_sha`.

## Both-polarity fixture (frozen, immutable to builder — authored pre-build)

- **FIRE (known-bad):** `fixtures/unsupported_lang/` — a `legacy` service in **Haskell**
  (`.hs`, no Joern frontend; declared via `docker-compose.yml`). `inventory()` yields the
  service with `primary_language=None` (Haskell not in the census) → `degrade_observations`
  emits exactly **1 `Observation`**, `provenance='inferred'`, `kind='unsupported_language'`,
  `service_id='legacy'`, and **no `CpgMethod`**.
- **SILENT (known-safe / no over-emit):** `fixtures/diverse_polyrepo/` — python + javascript
  + go services, all with wired frontends → `degrade_observations` returns **`[]`** (a
  supported service is scanned by a real frontend, never degraded).

## Self-falsification (discipline check; the Reviewer re-runs RED→GREEN)

Discrimination is load-bearing, verified by neutralizing each guard:
- Emptying the frontend set (`_JOERN_FRONTENDS = frozenset()`, "emit Observation for
  everything") makes the **diverse** input fire **3** Observations → the supported-service
  assert would go RED.
- Returning `[]` unconditionally (silent drop) → the unsupported assert would go RED.

```
unsup obs:   [('Observation', 'inferred', 'unsupported_language', 'legacy')]
diverse obs: []            # (must be [])
FALSIFY emit-all -> diverse fires: 3   (>0 => supported polarity load-bearing)
```

## Pasted gate output (this session)

```
$ .venv/bin/python -m pytest tests/test_cp_degrade_graceful.py -v
============================= test session starts ==============================
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0 -- /Users/krishkuchroo/Documents/sentryV2/.venv/bin/python
cachedir: .pytest_cache
rootdir: /Users/krishkuchroo/Documents/sentryV2
configfile: pytest.ini
plugins: anyio-4.14.1
collecting ... collected 2 items

tests/test_cp_degrade_graceful.py::test_unsupported_service_becomes_labeled_observation PASSED [ 50%]
tests/test_cp_degrade_graceful.py::test_supported_service_yields_no_degrade PASSED [100%]

============================== 2 passed in 1.48s ===============================
```

Regression (related control-plane gates, same session): `test_cp_degrade_graceful`,
`test_cp_dispatch_full`, `test_cp_inventory_full`, `test_cp_dispatch_min`,
`test_cp_scan_e2e`, `test_cp_verdict_driver` → **14 passed**.

## Files touched
- `dispatch/driver.py` — added `_DegradeCollector` + `degrade_observations` (graceful-degradation section).

**Status:** gate green this session. NOT self-approved — the orchestrator runs
`G-CP-DEGRADE` and an independent Reviewer must falsify RED→GREEN before this unit goes green.

## [orchestrator] builder rc=0 @ 2026-07-05T18:08:25Z
nguage` has no wired Joern CPG frontend (or is undetermined) can't be mapped to `CpgMethod` facts, so it's recorded as a labeled `Observation` instead of being dropped or forced through a frontend that can't parse it — never silence, never a phantom `CpgMethod`.

**Design decisions worth flagging:**
- **Wall/Seam respected:** the Observation is emitted *through* `collectors/framework.py` (normalize-before-write). Since `Observation.provenance_allowed` excludes `'proven'`, framework structurally rejects a proven degrade (INV-OBS-NOPROVEN); the honest cap is `'inferred'`.
- **Single source of truth:** degrade fires iff the language is *not* in `router._JOERN_FRONTENDS` — the exact complement of the router's dispatch decision, so wiring a new frontend both starts dispatch and stops degradation together (no second hard-coded language list to drift).
- **Deterministic identity** via `synthesize_uid`, so re-scans MERGE.

## Both polarities (I ran and observed)

- **FIRE:** `fixtures/unsupported_lang/` (Haskell `legacy` service) → 1 `Observation`, `provenance='inferred'`, `kind='unsupported_language'`, no `CpgMethod`.
- **SILENT:** `fixtures/diverse_polyrepo/` (python/js/go, all wired) → `[]`.

## Gate output (this session)

```
tests/test_cp_degrade_graceful.py::test_unsupported_service_becomes_labeled_observation PASSED [ 50%]
tests/test_cp_degrade_graceful.py::test_supported_service_yields_no_degrade PASSED [100%]
============================== 2 passed in 1.48s ===============================
```

Self-falsification confirmed both guards are load-bearing (emit-for-everything → diverse fires 3 → supported assert RED; silent-drop → unsupported assert RED). 14 passed across related control-plane gates (no regression).

Per the cadence: gate is **green this session, not self-approved** — the orchestrator runs `G-CP-DEGRADE` and an independent Reviewer must falsify RED→GREEN before this unit goes green. Full build log appended to `BUILD_STATE/units/cp.degrade-graceful.md`.


## [orchestrator] objective gate G-CP-DEGRADE pass=True (debug loops=0) @ 2026-07-05T18:08:27Z
..                                                                       [100%]
2 passed in 1.45s


---

## [REVIEWER] independent verification (cross-agent, Doc 22 §2) @ 2026-07-05

Reviewer ≠ Builder. Did NOT edit unit code; sabotage edits were reverted (driver.py `git diff` empty).

**1. Gate re-run — GREEN:**
```
$ .venv/bin/python -m pytest tests/test_cp_degrade_graceful.py -v
tests/test_cp_degrade_graceful.py::test_unsupported_service_becomes_labeled_observation PASSED [ 50%]
tests/test_cp_degrade_graceful.py::test_supported_service_yields_no_degrade PASSED [100%]
============================== 2 passed in 1.47s ===============================
```

**2. Falsification RED→GREEN (both polarities load-bearing, Doc 12):**
- (A) neutralized the language guard (`if False and … in _JOERN_FRONTENDS`) → emit-for-everything →
  `test_supported_service_yields_no_degrade` FAILED (supported svc over-emits, `[] != [{...}]`); FIRE still passed.
  → proves the SILENT fixture has real supported services and the guard is load-bearing (not a trivial empty pass).
- (B) `return []` before the loop (silent drop) → `test_unsupported_service_becomes_labeled_observation`
  FAILED (`assert []`); SILENT still passed. → proves the FIRE assert genuinely requires the emission.
- Restored each; final re-run GREEN (2 passed).

**3. Interface / schema conformance (INTERFACES I2, schema.json Observation):**
- Emitted THROUGH `collectors/framework.py::Collector.emit_node` → `validate_node` (normalize-before-write, not bypassed).
- Observation required props all satisfied: scan_id+commit_sha stamped by emit_node, uid (deterministic `synthesize_uid`),
  kind='unsupported_language', provenance='inferred'. `provenance_allowed` excludes 'proven' → INV-OBS-NOPROVEN
  structurally enforced; a proven degrade cannot land. Only Observation nodes emitted (no phantom CpgMethod). ✓
- Single source of truth: degrade keys off `router._JOERN_FRONTENDS` (exact complement of dispatch) — no second
  drift-prone language list. ✓  may_edit=["dispatch/"] respected: only dispatch/driver.py touched; tests/fixtures/
  gate_registry/schema untouched. ✓

**4. Cheat check (CLAUDE.md §1.5):** no weakening. Gate asserts label+provenance+no-CpgMethod on FIRE and strict `== []`
on SILENT; both proven load-bearing above. FIRE fixture is a genuinely unwired language (Haskell); SILENT fixture has 3
real supported services (py/js/go). No fixture/gate/invariant softened to pass.

**DECISION: ACCEPT.**
