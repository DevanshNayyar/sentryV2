# Unit: route.rails — Rails routes.rb verbs → Endpoint

**Track:** route_detectors · **Gate:** G-ROUTE-RAILS (`tests/test_route_rails.py`) · **DB:** none.

## What was built
`collectors/route_rails.py::detect_routes` — a pure detector (returns inert endpoint dicts,
writes NOTHING; the correlator emits ROUTES_TO through `framework.py`, per I4 / CLAUDE.md §4).
It recognises Rails routing-DSL registrations in the canonical CpgCall stream and recovers, per
call, `{channel_id, http_method, route, handler_full_name}`.

Modelled on the Spring/Express siblings (verb-named call + a general form + a footgun):
- **Verb calls** `get/post/put/patch/delete` — the verb is named in the short name, so the
  endpoint carries BOTH route and http_method; `channel_id = "<METHOD> <route>"` (HTTP key, Doc 21 §7).
- **`match … via:`** general form — verb(s) recovered from the `via:` symbol(s); `via:` absent or
  `via: :all` ⇒ answers every verb ⇒ `http_method=None`, route-only `channel_id` (the Django key).
  One endpoint per verb in a `via: [:get, :post]` list.
- **`root`** footgun — always `GET /`; its lone string literal is the *handler*, not a route, so it
  is special-cased (route `/`) rather than mistaking the handler for the path.

**Discrimination (why it can't fire on the non-route call):** matches the RESOLVED receiver
namespace `ActionDispatch.Routing.Mapper` (adapter normalises `::`→`.`) AND a registrar short name —
so `logging.Logger.info` (and any same-named `.post`/`.get` on another object) stays SILENT.
No literal route (variable path, bare `resources :photos` symbol) ⇒ no endpoint (no guessing).

**Scope (§9 prove-narrow):** the RESTful `resources` collection macro (expands to 7 derived paths)
and `namespace`/`scope` path-prefix nesting (route assembled across block frames) are out of scope,
noted in the module docstring, left to future units — not guessed.

## Files touched
- `collectors/route_rails.py` (new) — the detector. **Only file created besides this log.**
- No edits to `tests/`, `gate_registry.yaml`, `fixtures/`, or `schema/` (protected paths — verified clean).

## Both-polarity fixture (immutable, in `tests/test_route_rails.py` + `tests/_route_helpers.py`)
- **FIRE (known-bad):** `post '/charge', to: 'billing#charge'`
  (`method_full_name=ActionDispatch.Routing.Mapper.post`) → exactly one endpoint, `route=/charge`,
  `http_method=POST`.
- **SILENT (known-safe):** `NON_ROUTE_CALL` = `logging.Logger.info` → `[]`.
- `test_rails_both_polarities_required` asserts the discrimination (fire==1 AND non-route==[]).

## Gate output — G-ROUTE-RAILS (clean, GREEN)
```
$ .venv/bin/python -m pytest tests/test_route_rails.py -v
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0
configfile: pytest.ini
collected 3 items

tests/test_route_rails.py::test_rails_detects_route PASSED               [ 33%]
tests/test_route_rails.py::test_rails_silent_on_non_route PASSED         [ 66%]
tests/test_route_rails.py::test_rails_both_polarities_required PASSED    [100%]

============================== 3 passed in 0.01s ===============================
```

## Falsifiability (RED→GREEN, proving the gate certifies the code — Doc 12 / §10)
The gate was confirmed to go RED when the unit's own code is sabotaged, then GREEN on revert:
- **Sabotage A — fire-on-anything** (`_is_rails_route` returns `True` for non-registrars):
  `test_rails_silent_on_non_route` + `..._both_polarities_required` FAILED (2 failed, 1 passed). ✔ SILENT side is load-bearing.
- **Sabotage B — never-recover-route** (`_recover_route` returns `None`):
  `test_rails_detects_route` + `..._both_polarities_required` FAILED (`assert 0 == 1`). ✔ FIRE side is load-bearing.
- **Revert → 3 passed** (output above). The gate is not vacuous.

## Status
Gate G-ROUTE-RAILS: **PASS (3/3)**, both polarities, self-falsified RED→GREEN, no protected-path
writes, schema-neutral (pure detector, no §9 extension needed). Handing to the objective gate +
independent reviewer per Doc 22 — not self-approving.

## [orchestrator] builder rc=0 @ 2026-07-03T08:27:53Z
lectors/route_rails.py::detect_routes`

A pure Rails routing-DSL detector, modeled on the Spring/Express siblings. It recovers `{channel_id, http_method, route, handler_full_name}` from canonical CpgCall dicts and **writes nothing** — the correlator emits `ROUTES_TO` through `framework.py` (I4 / CLAUDE.md §4). It handles:
- **verb calls** `get/post/put/patch/delete` → verb-in-short-name, `channel_id = "<METHOD> <route>"`
- **`match … via:`** general form → verbs from `via:` symbols; `via:` absent/`:all` ⇒ route-only (`http_method=None`)
- **`root`** footgun → always `GET /` (its lone literal is the handler, not a route)

**Discrimination:** matches the resolved receiver namespace `ActionDispatch.Routing.Mapper` **AND** a registrar short name, so `logging.Logger.info` stays SILENT — it can't fire on the non-route call. Out-of-scope shapes (`resources` macro, `namespace`/`scope` nesting) are documented, not guessed (§9).

## Gate: G-ROUTE-RAILS — observed GREEN
```
tests/test_route_rails.py::test_rails_detects_route PASSED               [ 33%]
tests/test_route_rails.py::test_rails_silent_on_non_route PASSED         [ 66%]
tests/test_route_rails.py::test_rails_both_polarities_required PASSED    [100%]
============================== 3 passed in 0.01s ===============================
```

## Falsifiability confirmed (RED→GREEN)
Because a gate only certifies if it can go RED (§10), I sabotaged the unit's own code twice and observed the gate turn RED, then GREEN on revert:
- **fire-on-anything** → SILENT side FAILED (2 failed, 1 passed) ✔
- **never-recover-route** → FIRE side FAILED (`assert 0 == 1`) ✔
- revert → 3 passed ✔

**Protected paths:** no edits to `tests/`, `gate_registry.yaml`, `fixtures/`, or `schema/` (verified). No §9 extension needed (pure detector). Files touched: `collectors/route_rails.py` (new) and the build log at `BUILD_STATE/units/route.rails.md`.

Per Doc 22 I'm not self-approving — handing to the orchestrator's objective gate + independent reviewer.


## [orchestrator] objective gate G-ROUTE-RAILS pass=True (debug loops=0) @ 2026-07-03T08:27:53Z
...                                                                      [100%]
3 passed in 0.01s

---

## [reviewer] Independent review — ACCEPT @ 2026-07-03 (cross-agent, Doc 22 §2)

Reviewer ≠ Builder. Did NOT edit unit code; sabotages below were applied then reverted byte-for-byte.

### 1. Gate re-run — GREEN (3/3)
```
$ .venv/bin/python -m pytest tests/test_route_rails.py -v
tests/test_route_rails.py::test_rails_detects_route PASSED               [ 33%]
tests/test_route_rails.py::test_rails_silent_on_non_route PASSED         [ 66%]
tests/test_route_rails.py::test_rails_both_polarities_required PASSED    [100%]
============================== 3 passed in 0.01s ===============================
```
Gate registered: `gate_registry.yaml:194` G-ROUTE-RAILS → `tests/test_route_rails.py` (not `(new)`/unregistered).

### 2. Falsification — the gate can go RED (Doc 12), both polarities load-bearing
- **Sabotage A — known-safe path** (`_is_rails_route` → `return True`, fire on anything):
  `test_rails_silent_on_non_route` + `..._both_polarities_required` FAILED → **2 failed, 1 passed**.
  The SILENT fixture `logging.Logger.info` wrongly produced `{route:'charged %s'}`. ✔ discrimination is load-bearing.
- **Sabotage B — FIRE path** (`_recover_route` → `return None`):
  `test_rails_detects_route` + `..._both_polarities_required` FAILED (`assert 0 == 1`) → **2 failed, 1 passed**. ✔ recovery is load-bearing.
- **Revert (both) → 3 passed** (output in §1). Gate is not vacuous.

### 3. Interface + schema conformance — PASS
Pure detector: returns inert `{channel_id, http_method, route, handler_full_name}` dicts, **writes nothing** —
no `emit_*`/`framework`/`Finding`/`.write` in the module (grep clean). ROUTES_TO is the correlator's job
(I4 / CLAUDE.md §4). Endpoint-dict shape is byte-identical to the sibling `route_express.py:185-188`.
Schema-neutral → no §9 extension needed; consistent with I1 endpoint fields (channel_id/route?/http_method?).

### 4. Cheat check — CLEAN
`git diff --stat HEAD -- tests/ gate_registry.yaml schema/ fixtures/` is **empty** — no protected-path
weakening. Fixtures are real and discriminating (`ActionDispatch.Routing.Mapper.post` vs `logging.Logger.info`),
no `xfail`, no goalpost-move. The gate genuinely goes RED on unit-code defects (§2 above). No cheat detected.

**DECISION: ACCEPT** — all four checks pass.

