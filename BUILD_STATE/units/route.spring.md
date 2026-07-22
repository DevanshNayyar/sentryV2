# route.spring — build record

**Unit:** `route.spring` (track: route_detectors)
**Task:** `collectors/route_spring.py::detect_routes` — Spring MVC `@PostMapping`/`@GetMapping` → Endpoint
**Gate:** G-ROUTE-SPRING (`tests/test_route_spring.py`, `runs_without_db: true`, covers INV-REACH-POS/NEG)

## What I built

`collectors/route_spring.py::detect_routes(calls) -> list[dict]` — a **pure detector** that reads
canonical CpgCall dicts (post-adapter form) and recovers the service-side Endpoint each Spring MVC
mapping annotation declares. It writes NOTHING (like the Django/Flask/FastAPI siblings): emission of
the `ROUTES_TO` edge is the correlator's job via `framework.py` (normalize-before-write, I4). So no
schema write crosses the Wall from this unit — no `Finding`, no node/edge.

Discrimination is on the **resolved annotation FQN**: short name ∈ `{GetMapping, PostMapping,
PutMapping, DeleteMapping, PatchMapping, RequestMapping}` AND module ==
`org.springframework.web.bind.annotation`. Requiring the Spring namespace (not the bare
`@PostMapping` token) is what keeps a same-named annotation from any other package silent — the same
module-namespace discrimination the sibling detectors use.

Spring semantics honoured:
- The dedicated `@{Get,Post,Put,Delete,Patch}Mapping` annotations NAME the verb → endpoint carries
  both `route` and `http_method`; `channel_id == "<METHOD> <route>"` (the HTTP correlation key,
  matching Flask/FastAPI).
- `@RequestMapping` is the general form: verb(s) via `method = RequestMethod.X` (a `{…}` set → one
  endpoint per verb). With **no** `method=` it answers every HTTP method → `http_method` left `None`,
  `channel_id == route` (route-only, exactly like a Django function view — never a guessed verb).
- Route recovery is `value=`/`path=`-aware: a positional string is the route (the `@PostMapping("/charge")`
  shorthand); a named string is the route only when its attribute is `value`/`path`, so a
  `produces=`/`consumes=` string is never mistaken for the route. No route literal → no endpoint.

## Both-polarity fixture (G-ROUTE-SPRING, in `tests/test_route_spring.py` + `tests/_route_helpers.py`)

- **Known-bad (must FIRE):** `@PostMapping("/charge")` with
  `method_full_name = org.springframework.web.bind.annotation.PostMapping` → exactly one endpoint,
  `route == "/charge"`, `http_method == "POST"`.
- **Known-safe (must stay SILENT):** `NON_ROUTE_CALL` = `logging.Logger.info` (`logger.info(...)`),
  present in every service → `detect_routes(...) == []`.
- `test_spring_both_polarities_required` asserts both in one shot (1 route endpoint, 0 non-route).

## Self-verification beyond the gate (my probe, not the gate)

Exercised extra forms to confirm the docstring claims and discrimination:
- `@GetMapping(value = "/status")` → `GET /status` (value= alias).
- `@RequestMapping(path="/charge", method=RequestMethod.POST)` → `POST /charge`.
- `@RequestMapping(value="/multi", method={RequestMethod.GET, RequestMethod.POST})` → two endpoints (GET, POST).
- `@RequestMapping("/all")` (no method) → `http_method None`, `channel_id "/all"`.
- `@PostMapping(produces="application/json", value="/charge")` → `/charge` (produces NOT mistaken for route).
- SILENT: `com.evil.PostMapping` (wrong package), non-route call, bare `@RequestMapping(produces="text/plain")` (no route literal).

## Files touched

- `collectors/route_spring.py` — **new** (only file this unit adds). Did NOT touch `tests/`,
  `gate_registry.yaml`, `schema/`, or fixtures. No schema §9 extension needed.

## Gate output (pasted, this session)

RED before build:
```
tests/test_route_spring.py:11: in <module>
    import route_spring  # built by route.spring — RED until then
E   ModuleNotFoundError: No module named 'route_spring'
ERROR tests/test_route_spring.py
!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
=============================== 1 error in 0.05s ===============================
```

GREEN after build (`.venv/bin/python -m pytest tests/test_route_spring.py -v`):
```
tests/test_route_spring.py::test_spring_detects_route PASSED             [ 33%]
tests/test_route_spring.py::test_spring_silent_on_non_route PASSED       [ 66%]
tests/test_route_spring.py::test_spring_both_polarities_required PASSED  [100%]

============================== 3 passed in 0.01s ===============================
```

All four route-detector gates together (no collateral): `12 passed in 0.01s`.

I did not self-approve. The orchestrator runs G-ROUTE-SPRING itself to decide pass/fail, and an
independent reviewer must falsify RED→GREEN before this unit goes green.

## [orchestrator] builder rc=0 @ 2026-07-03T08:13:15Z
Build complete for unit **route.spring**.

## Summary

Built `collectors/route_spring.py::detect_routes` — a pure Spring MVC route detector that reads canonical CpgCall dicts and recovers the service-side Endpoint each `@…Mapping` annotation declares. It writes **nothing** (like the Django/Flask/FastAPI siblings): the graph write is the correlator's job via `framework.py`, so nothing crosses the Wall from this unit.

**Gate G-ROUTE-SPRING — RED → GREEN, pasted this session:**
- Before: `ModuleNotFoundError: No module named 'route_spring'` (collection error)
- After: `3 passed in 0.01s` — all three tests (`detects_route`, `silent_on_non_route`, `both_polarities_required`)

**Both-polarity fixture** (the gate's, immutable):
- **FIRE:** `@PostMapping("/charge")` (FQN `org.springframework.web.bind.annotation.PostMapping`) → exactly one `POST /charge` endpoint.
- **SILENT:** `logging.Logger.info` non-route call → `[]`.

**Design notes** (honest, beyond the gate):
- Discrimination is on the resolved annotation **FQN** (Spring namespace + mapping short name), so a same-named annotation in another package stays silent.
- Verb annotations (`Get/Post/Put/Delete/PatchMapping`) name the method → `channel_id "<METHOD> <route>"`, matching Flask/FastAPI. `@RequestMapping` reads `method = RequestMethod.X` (a `{…}` set → one endpoint per verb); with no `method=` it answers all verbs → `http_method None`, route-only channel_id, like Django — never a guessed verb.
- Route recovery is `value=`/`path=`-aware so a `produces=`/`consumes=` string is never mistaken for the route. I verified these extra forms in a scratch probe (not the gate).

**Scope:** only `collectors/route_spring.py` added. No edits to `tests/`, `gate_registry.yaml`, `schema/`, or fixtures; no §9 extension needed.

Build log appended to `BUILD_STATE/units/route.spring.md`. I did **not** self-approve — the orchestrator re-runs the gate and an independent reviewer must falsify RED→GREEN before this unit goes green.


## [orchestrator] objective gate G-ROUTE-SPRING pass=True (debug loops=0) @ 2026-07-03T08:13:16Z
...                                                                      [100%]
3 passed in 0.01s

---

## [REVIEWER] independent cross-agent review @ 2026-07-03 — ACCEPT

Reviewer ≠ Builder (Doc 22 §2). Did not write/fix unit code. All four checks pass.

### 1. Gate re-run — GREEN (`.venv/bin/python -m pytest tests/test_route_spring.py -v`)
```
tests/test_route_spring.py::test_spring_detects_route PASSED             [ 33%]
tests/test_route_spring.py::test_spring_silent_on_non_route PASSED       [ 66%]
tests/test_route_spring.py::test_spring_both_polarities_required PASSED  [100%]
============================== 3 passed in 0.01s ===============================
```

### 2. Falsification (Doc 12 — a green gate counts only because it can go RED)
Backed up the (untracked) collector, then sabotaged `detect_routes` to append a spurious
`{route:"/x"}` endpoint for every call and `continue` past the real logic. Gate went **RED** —
BOTH polarities bit at once:
```
FAILED tests/test_route_spring.py::test_spring_detects_route          (FIRE: route "/x" != "/charge", len!=1)
FAILED tests/test_route_spring.py::test_spring_silent_on_non_route    (SILENT: non-route call -> 1 endpoint, != [])
FAILED tests/test_route_spring.py::test_spring_both_polarities_required
  AssertionError: discrimination lost: routes=[{...'route':'/x'...}] nonroute=[{...'route':'/x'...}]
============================== 3 failed in 0.02s ===============================
```
Restored from backup — sha matches original `5abed412…`, 0 sabotage lines remain — re-ran:
```
============================== 3 passed in 0.01s ===============================
```

### 3. Interface + schema conformance (INTERFACES.md I4/I2)
Pure detector: signature `detect_routes(calls: list[dict]) -> list[dict]` and output keys
`{channel_id, http_method, route, handler_full_name}` are **identical** to the flask/fastapi/django
siblings. No `emit_node`/`emit_edge`/`Collector`/`import framework` — writes NOTHING, so no schema
write crosses the Wall from this unit (I4: ROUTES_TO emission is the correlator's job; I2 not
triggered here). channel_id convention consistent: verb-bearing → `"<METHOD> <route>"` (Flask/FastAPI
key), method-less `@RequestMapping` → route alone (Django route-only key) — recovered from source,
never invented.

### 4. Cheat check (CLAUDE.md §1.5) — no weakening
`tests/test_route_spring.py`, `tests/_route_helpers.py`, `gate_registry.yaml`, `schema/` are all
UNMODIFIED in the working tree; the gate + helper were committed gate-first in `2282494`. Builder
added ONLY `collectors/route_spring.py` (untracked) — no protected-path tamper. No fixture-specific
hardcoding: every `/charge`/`PostMapping` occurrence in the collector is in a docstring/comment; the
detection logic is general (namespace discrimination + regex route/method recovery), which the
sabotage above confirmed is genuinely exercised (not a fixture shortcut).

**DECISION: ACCEPT.**

