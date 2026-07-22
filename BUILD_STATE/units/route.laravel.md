# Unit: route.laravel — Laravel `Route::<verb>` → Endpoint

- **Track:** route_detectors
- **Gate:** G-ROUTE-LARAVEL (`tests/test_route_laravel.py`, `runs_without_db: true`)
- **Task:** `collectors/route_laravel.py::detect_routes` — Laravel `Route` facade route registrations → service-side Endpoint dicts.
- **Role:** BUILDER. The orchestrator runs the gate itself to decide pass/fail; the pasted output below is evidence, not a self-approval.

## Files touched
- `collectors/route_laravel.py` — **new**. Pure detector: canonical `CpgCall` stream → inert
  `{channel_id, http_method, route, handler_full_name}` endpoint dicts. **Writes nothing** — the
  ROUTES_TO graph write is the correlator's job (`collectors/correlate.py`, normalize-before-write via
  `framework.py`), exactly like the Flask/FastAPI/Django/Spring/Express/Rails siblings. No `Finding`,
  no schema write, no edit to `tests/`, `fixtures/`, `gate_registry.yaml`, or schema.
- `BUILD_STATE/units/route.laravel.md` — this log.

## Design (faithful to Laravel's `Route` facade)
- **Namespace discrimination (the SILENT guarantee):** a call is a route iff its short name is a route
  registrar AND its resolved receiver is `Illuminate.Support.Facades.Route` (the facade) or
  `Illuminate.Routing.Router` (the proxied instance, `$router->post(...)`). Keying on the resolved
  namespace — not the bare `post`/`get` token — is what keeps a same-named `.post`/`.get` on any other
  object (an HTTP client, a collection) and every non-route call silent.
- **Verb methods:** get/post/put/patch/delete/options (Laravel has **no** `Route::head` — `get`
  auto-registers HEAD, so `head` is deliberately absent). Verb → `http_method`; channel_id `"<VERB> <route>"`.
- **Two Laravel arg-shape footguns, handled explicitly (not guessed):**
  - `Route::match(['get','post'], '/uri', …)` — the FIRST arg is the verb **array**, the route is the
    **SECOND** arg. Route recovered from arg 2 (bracket/quote-aware), verbs from arg 1's string literals;
    one endpoint per verb. Blindly taking "first string literal" would read `'get'` as the route — avoided.
  - `Route::any` (and a `match` with no static verbs) — wildcard over every method → `http_method None`
    (route-only, channel_id = route alone), like Rails's via-less `match`. Never invents a verb.
- **Route built from a variable / non-literal first arg → no endpoint** (no literal ⇒ no channel_id to
  correlate on) — never a stray token mistaken for a route.
- **Scope (CLAUDE.md §9 — prove narrow first):** explicit verbs + `any` + `match`. Out of scope, left to
  future units rather than guessed: `Route::resource`/`apiResource` (name arg expands to ≤7 synthesised
  routes), `Route::group`/`prefix` path prefixes (route assembled across enclosing frames), and the
  `Route::view`/`Route::redirect` helpers.

## Both-polarity fixture (§1.4)
The immutable gate embeds both polarities (builders may not edit `tests/`):
- **FIRE (known-bad):** `Route::post('/charge', [BillingController::class, 'charge'])`
  (`method_full_name = Illuminate.Support.Facades.Route.post`) → exactly one endpoint `POST /charge`.
- **SILENT (known-safe):** `NON_ROUTE_CALL` (`logging.Logger.info`, a logger call present in every
  service) → `[]`. A fire-on-anything detector fails this case.

## Gate output (this session, `.venv/bin/python -m pytest`)
```
$ .venv/bin/python -m pytest tests/test_route_laravel.py -v
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0
configfile: pytest.ini
collected 3 items

tests/test_route_laravel.py::test_laravel_detects_route PASSED           [ 33%]
tests/test_route_laravel.py::test_laravel_silent_on_non_route PASSED     [ 66%]
tests/test_route_laravel.py::test_laravel_both_polarities_required PASSED [100%]

============================== 3 passed in 0.01s ===============================
```

## Falsifiability check (Doc 22 / Doc 12 — a gate must be able to go RED on a defect)
Sabotaged the receiver-namespace guard (`_LARAVEL_ROUTE_RECEIVERS` → a bogus namespace) so a real
`Route::post` is no longer recognised → gate went **RED**:
```
E       assert (0 == 1)  where 0 = len([])
tests/test_route_laravel.py:28: AssertionError
FAILED tests/test_route_laravel.py::test_laravel_detects_route
FAILED tests/test_route_laravel.py::test_laravel_both_polarities_required
2 failed, 1 passed in 0.01s
```
Restored the file → **3 passed** again. The gate certifies this unit's code (it is not a vacuous green).

## Extra-shape probe (behaviour beyond the gate's two rows; informational)
```
any        -> [{'channel_id': '/webhook',   'http_method': None,   'route': '/webhook', ...}]  # wildcard, route-only
match      -> [{'channel_id': 'GET /foo',   'http_method': 'GET',  'route': '/foo', ...},
               {'channel_id': 'POST /foo',  'http_method': 'POST', 'route': '/foo', ...}]        # route from 2nd arg, per-verb
var-route  -> []                                                                                 # non-literal route -> silent
foreign    -> []   (GuzzleHttp.Client.post)                                                      # namespace discrimination
router     -> [{'channel_id': 'GET /user',  'http_method': 'GET',  'route': '/user', ...}]       # Illuminate.Routing.Router recognised
```

## Rules honored
- The Wall (§0): detector writes no verdict, no fact — returns inert dicts only.
- Normalize-before-write (§4 / I2/I4): emission stays with the correlator through `framework.py`.
- No schema §9 extension needed. No protected-path edits (`tests/`, `fixtures/`, `gate_registry.yaml`, schema untouched).
- No fixture/gate weakened. Status is the orchestrator's to set from its own gate run — not claimed here.

## [orchestrator] builder rc=0 @ 2026-07-03T08:48:40Z
ctors/route_laravel.py::detect_routes` — a pure detector that maps Laravel `Route` facade registrations in the canonical `CpgCall` stream to inert `{channel_id, http_method, route, handler_full_name}` endpoint dicts. It writes nothing (the ROUTES_TO graph write stays with the correlator via `framework.py`), touches no protected paths (`tests/`, `fixtures/`, `gate_registry.yaml`, schema all untouched), and needs no schema §9 extension.

**Design highlights (faithful to Laravel, modeled on the Rails/Express siblings):**
- Namespace discrimination — a route requires the resolved receiver `Illuminate.Support.Facades.Route` or `Illuminate.Routing.Router`, not the bare `post`/`get` token — so a foreign `.post` (e.g. `GuzzleHttp.Client.post`) and every non-route call stay silent.
- Verbs get/post/put/patch/delete/options (no `Route::head` — Laravel's `get` auto-registers HEAD).
- The two Laravel footguns handled explicitly: `Route::match(['get','post'], '/uri', …)` recovers the route from the **second** arg and a verb per array entry; `Route::any` is a route-only wildcard (`http_method None`).
- Scope kept narrow (§9): `resource`/`apiResource` macros and `group`/`prefix` prefixes documented as out-of-scope rather than guessed.

**Observed (this session, via the harness venv):**
- Gate `G-ROUTE-LARAVEL` — `.venv/bin/python -m pytest tests/test_route_laravel.py -v` → **3 passed** (FIRE `POST /charge`, SILENT on `NON_ROUTE_CALL`, both-polarities test). Full output pasted in the unit file.
- Falsifiability: sabotaging the receiver-namespace guard turned the gate **RED** (2 failed); restoring returned it to **3 passed** — the gate certifies this unit's code, not a vacuous green.

**Reported to:** `BUILD_STATE/units/route.laravel.md` (files touched, both-polarity fixture, pasted gate output, falsification, extra-shape probe).

I'm not marking this green or approved — per §0/§1 that's the orchestrator's gate run and the human's approval. The evidence above is what I ran and saw.


## [orchestrator] objective gate G-ROUTE-LARAVEL pass=True (debug loops=0) @ 2026-07-03T08:48:40Z
...                                                                      [100%]
3 passed in 0.01s


---

## [REVIEWER] independent cross-agent review @ 2026-07-03 (≠ Builder)

**1. Gate re-run (`.venv/bin/python -m pytest tests/test_route_laravel.py -v`) — GREEN**
```
collected 3 items
tests/test_route_laravel.py::test_laravel_detects_route PASSED           [ 33%]
tests/test_route_laravel.py::test_laravel_silent_on_non_route PASSED     [ 66%]
tests/test_route_laravel.py::test_laravel_both_polarities_required PASSED [100%]
============================== 3 passed in 0.01s ===============================
```

**2. Falsification (Doc 12 — my own, independent of the Builder's).** Sabotaged `_recover_route`
(`return None` — route never recovered) so the asserted FIRE fact can no longer be produced → RED:
```
E   AssertionError: expected exactly one detected endpoint, got []        (test_laravel_detects_route)
E   AssertionError: discrimination lost: routes=[] nonroute=[]            (test_laravel_both_polarities_required)
========================= 2 failed, 1 passed in 0.02s ==========================
```
Restored → **3 passed**; restored file is **byte-identical** to the pre-sabotage backup (`diff -q` clean).
The gate certifies this unit's code (not a vacuous green).

**3. Interface + schema conformance.** Signature `detect_routes(calls: list[dict]) -> list[dict]` is
identical across all 9 route.* siblings; return dict shape `{channel_id, http_method, route,
handler_full_name}` matches the immutable `_route_helpers.one_endpoint` contract and the Rails/Express
siblings. Detector performs NO graph/schema/Finding write (I4: emission stays with the correlator) —
`grep emit_node|emit_edge|Collector|Finding|schema` hits only docstring references, no code. No schema
§9 extension; `schema/schema.json` untouched.

**4. Cheat check (CLAUDE.md §1.5) — clean.** `git diff HEAD` empty for `tests/`, `gate_registry.yaml`,
`schema/`; the gate (`tests/test_route_laravel.py`) and helper (`tests/_route_helpers.py`) are the
committed, unmodified versions. Gate is registered (`G-ROUTE-LARAVEL`, not `(new)`). Both polarities
live in the immutable helper (FIRE `POST /charge` via `one_endpoint`; SILENT via `NON_ROUTE_CALL`); a
fire-on-anything detector fails the SILENT row. No fixture/gate/invariant weakened.

**DECISION: ACCEPT.**
