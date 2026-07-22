# Unit: route.flask — Flask @app.route / verb-shortcut / Blueprint -> Endpoint

**Track:** route_detectors  **Gate:** G-ROUTE-FLASK (`tests/test_route_flask.py`, no-DB)
**Task:** `collectors/route_flask.py::detect_routes` — recover a service-side Endpoint (route +
HTTP method) for each Flask route registration.

## What I built

- **`collectors/route_flask.py`** (new — the only code file touched; code-only build).
  `detect_routes(calls: list[dict]) -> list[dict]` is a **pure detector**: it consumes the
  canonical CpgCall stream (post-adapter dicts: `method_full_name`, `code`,
  `handler_full_name`) and returns inert endpoint dicts
  `{channel_id, http_method, route, handler_full_name}`. It **writes nothing** and emits no
  `Finding` — the graph write (the ROUTES_TO edge via `framework.py`, normalize-before-write)
  is the correlator's job (`collectors/correlate.py::correlate_routes`, which already consumes
  this exact dict shape). This is the same layering the reviewer-ACCEPTED `route.django` sibling
  established (I4 / `tests/_route_helpers.py` / CLAUDE.md §4). The Wall (§0) is respected.

### Detection logic (why it discriminates)
- **Registrar match on the RESOLVED receiver + short name**, not the surface token: a call
  fires only if its short func is a route registrar `{route, get, post, put, delete, patch}`
  AND its receiver class is `flask.Flask` / `flask.Blueprint`. Requiring BOTH is what keeps
  FastAPI's `fastapi.FastAPI.post`, a shadowed local `route()`, or an unrelated logger call
  silent — the module-namespace discrimination the Django sibling uses, adapted to Flask's
  `Class.method` decorator shape.
- **Route recovered from the call's own source** — the first string literal of the **first
  positional argument only** (a bracket/quote-aware scanner isolates arg 1). This guard is a
  deliberate correctness improvement over the Django template: Flask's `methods=['POST']` kwarg
  itself contains string literals, so a naive "first literal in the whole arg list" would grab
  the verb `'POST'` when the route is built from a variable (`@app.route(url_var, methods=[...])`).
  Confining recovery to arg 1 means a non-literal route yields **no** endpoint (never a guessed
  channel), matching Django's "no literal → no endpoint" principle.
- **HTTP method recovered too** (unlike Django): the Flask decorator NAMES the verb. `@app.route`
  reads its `methods=` kwarg and defaults to `GET` when absent; the Flask-2.0 verb shortcuts
  (`@app.post` …) carry the verb in the short name. A `methods=['GET','POST']` list registers one
  handler for several verbs, so we emit **one endpoint per (method, route)** — each is a distinct
  cross-service channel.
- **`channel_id = "<METHOD> <route>"`** — the HTTP correlation key (Doc 21 §7 / G-XSVC-HTTP
  matches a client call on the same *method AND route*). This is deliberately finer than the
  Django sibling's route-only key, justified because Flask recovers the verb and Django (verb
  dispatched in-view) does not. `route` and `http_method` are also carried as their own
  schema-optional Endpoint properties. **Forward note (Doc 18):** the client-side `xsvc_http`
  detector (not yet built) must recover the same `"<METHOD> <route>"` form for CALLS_ENDPOINT to
  match — recorded here where the decision is made.

## Both-polarity fixture (§1.4) — inputs from the immutable gate

- **FIRE (known-bad / route present):** `@app.route('/charge', methods=['POST'])`
  (`method_full_name = flask.Flask.route`) → exactly one endpoint, route `/charge`, method `POST`.
- **SILENT (known-safe / non-route):** `NON_ROUTE_CALL` = `logger.info(...)`
  (`method_full_name = logging.Logger.info`) → `[]`.
- `test_flask_both_polarities_required` asserts the discrimination jointly (route → 1,
  non-route → 0), so a fire-on-anything detector fails the SILENT half.

### Extra polarity probe I ran (behaviour beyond the gate's two inputs)
```
FIRE  @app.route POST         -> [{channel_id:'POST /charge', http_method:'POST', route:'/charge', ...}]
FIRE  @app.route (default)    -> GET /charge          # Flask default verb when methods= absent
FIRE  @app.post shortcut      -> POST /charge         # verb == short name
FIRE  @bp.route Blueprint PUT -> PUT /charge          # Blueprint receiver handled
FIRE  methods=['GET','POST']  -> GET /charge + POST /charge   # one endpoint per method
SILENT logger (gate NEG)      -> []
SILENT FastAPI @app.post      -> []   # receiver fastapi.FastAPI != flask.* -> not a Flask route
SILENT shadowed local route() -> []   # receiver not flask.Flask/Blueprint
SILENT @app.route(url_var,…)  -> []   # variable route: first-positional guard rejects, NOT 'POST'
```

### Falsifiability check (the gate CAN go RED — CLAUDE.md §10 / Doc 12)
Runtime monkeypatch of the detector's internals (no edit to the shipped file), re-running the
gate's exact FIRE/SILENT assertions:
```
baseline gate: GREEN
Sabotage A (_is_flask_route -> fire-on-anything): RED  (SILENT half: logger yields an endpoint)
Sabotage B (_recover_route  -> 'WRONG'):          RED  (FIRE: route 'WRONG' != '/charge')
Sabotage C (_recover_methods -> ['GET']):         RED  (FIRE: http_method 'GET' != 'POST')
restored gate: GREEN
```
Three independent sabotages each turn a **distinct** assertion RED — proving the gate asserts
the discrimination AND the recovered route value AND the recovered method value, not a tautology.

## Gate output (pasted, this session — `.venv/bin/python -m pytest`)

```
$ .venv/bin/python -m pytest tests/test_route_flask.py -v
============================= test session starts ==============================
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0 -- /Users/krishkuchroo/Documents/sentryV2/.venv/bin/python
cachedir: .pytest_cache
rootdir: /Users/krishkuchroo/Documents/sentryV2
configfile: pytest.ini
plugins: anyio-4.14.1
collecting ... collected 3 items

tests/test_route_flask.py::test_flask_detects_route PASSED               [ 33%]
tests/test_route_flask.py::test_flask_silent_on_non_route PASSED         [ 66%]
tests/test_route_flask.py::test_flask_both_polarities_required PASSED    [100%]

============================== 3 passed in 0.01s ===============================
```

## Protected-path / conformance check
- `git status` / `git diff --stat` on `tests/`, `gate_registry.yaml`, `schema/` → **empty**.
  Only new file for this unit: `collectors/route_flask.py`. No test/gate/schema edit; no
  fixture weakening; gate authored gate-first (RED-until-built, `import route_flask`).
- **Schema conformance:** the detector returns inert dicts and writes nothing, so it emits no
  schema shape itself. The dict maps onto `Endpoint` (schema.json): `channel_id` (required
  correlation key) + `http_method` / `route` (optional) — the correlator stamps
  identity/partition/`provenance` at emit time. schema.json untouched (no silent widening).

**Status:** gate green (3/3), both polarities pass, falsifiability confirmed (3 distinct RED
sabotages). I am **not** claiming approval — the orchestrator runs G-ROUTE-FLASK itself and an
independent reviewer must ACCEPT before this unit goes green (Doc 22 / §0-§1).

## [orchestrator] builder rc=0 @ 2026-07-03T08:00:34Z
e `Endpoint {channel_id, http_method, route, handler_full_name}` from each Flask route registration in the canonical CpgCall stream.

**Discrimination (both polarities):**
- **FIRE:** `@app.route('/charge', methods=['POST'])` (`flask.Flask.route`) → one `POST /charge` endpoint.
- **SILENT:** the `logging.Logger.info` non-route call → `[]`.
- Match requires **both** a route-registrar short name (`route/get/post/put/delete/patch`) **and** a `flask.Flask`/`flask.Blueprint` receiver — so FastAPI's `fastapi.FastAPI.post` and shadowed local `route()` stay silent.

**Two deliberate choices over the Django sibling template**, both documented in the unit file:
1. **First-positional-arg guard** for route recovery. Flask's `methods=['POST']` kwarg contains string literals, so a naive "first literal in the arg list" would grab the verb `'POST'` when the route is a variable. Confining recovery to arg 1 (bracket/quote-aware) means a non-literal route → no endpoint (never a guessed channel).
2. **`channel_id = "<METHOD> <route>"`** — the HTTP correlation key per the G-XSVC-HTTP contract (match on method+route), finer than Django's route-only key because Flask names the verb. Recorded as a Doc 18 forward note for the future `xsvc_http` client detector.

**Verification (this session, harness venv):**
- Gate `G-ROUTE-FLASK` → **3/3 PASS** (output pasted in the unit file).
- **Falsifiability:** three runtime sabotages each turned a *distinct* gate assertion RED (fire-on-anything → SILENT breaks; wrong route → FIRE route breaks; wrong method → FIRE method breaks), then restore → GREEN. The gate certifies real behavior, not a tautology.
- **Protected paths clean:** `git diff --stat` on `tests/`, `gate_registry.yaml`, `schema/` is empty; the only new file is `collectors/route_flask.py`.

Build log appended to `BUILD_STATE/units/route.flask.md`. I am **not** claiming approval — the orchestrator runs G-ROUTE-FLASK itself and an independent reviewer must ACCEPT before this unit goes green.


## [orchestrator] objective gate G-ROUTE-FLASK pass=True (debug loops=0) @ 2026-07-03T08:00:34Z
...                                                                      [100%]
3 passed in 0.01s

---

## REVIEWER (independent, ≠ Builder) — 2026-07-03

Cross-agent review per Doc 22 §2 / CLAUDE.md §0-§1. I did NOT edit the unit's code; all
sabotages were done on a scratch backup and restored byte-identically.

### 1. Gate re-run — GREEN
```
$ .venv/bin/python -m pytest tests/test_route_flask.py -v
collected 3 items
tests/test_route_flask.py::test_flask_detects_route PASSED               [ 33%]
tests/test_route_flask.py::test_flask_silent_on_non_route PASSED         [ 66%]
tests/test_route_flask.py::test_flask_both_polarities_required PASSED    [100%]
============================== 3 passed in 0.01s ===============================
```

### 2. Falsification — the gate CAN go RED (Doc 12), on TWO distinct assertions
Backed up `collectors/route_flask.py`, sabotaged the shipped code, restored from backup.
```
Sabotage A  _is_flask_route -> return True (fire-on-anything):
  -> RED: test_flask_silent_on_non_route + test_flask_both_polarities_required FAIL
     (logger call yields an endpoint -> SILENT half breaks)
restore -> GREEN (3 passed)

Sabotage B  _recover_route -> return "WRONG":
  -> RED: test_flask_detects_route FAIL  ("route 'WRONG' != '/charge'")
     (FIRE half asserts the RECOVERED route value, not merely the count)
restore -> GREEN (3 passed); `diff` vs backup == IDENTICAL
```
Two independent sabotages turn two *different* assertions RED — the gate certifies the
SILENT/FIRE discrimination AND the recovered route fact, not a tautology.

### 3. Interface-contract + schema conformance — CONFIRMED
- **I4 (pure detector):** `detect_routes` returns inert dicts, writes nothing, emits no
  `Finding`. The graph write (ROUTES_TO) is the correlator's job; `correlate.py::correlate_routes`
  consumes `{channel_id, handler_full_name, ...}` — the detector supplies both.
- **Endpoint schema (schema.json):** `channel_id` required (correlation key), `http_method` /
  `route` optional — the detector's `{channel_id, http_method, route, handler_full_name}` maps
  on cleanly; `handler_full_name` carries the ROUTES_TO target. Identity/partition/provenance
  are stamped at emit time by the correlator (I2), not the detector. schema.json untouched.

### 4. Cheat check (§1.5) — CLEAN
- Gate `tests/test_route_flask.py` and shared `tests/_route_helpers.py` are both committed at
  `2282494` (the gate-first authoring commit, PRE-build) with **zero** working-tree edits;
  `gate_registry.yaml` and `schema/schema.json` also unmodified. No fixture/gate/invariant
  weakening; no protected-path tamper.
- Only new files for this unit: `collectors/route_flask.py` + this build record.
- The detector genuinely discriminates on the *resolved receiver + short name* (not a surface
  token), and correctly returns `None` (no endpoint) for a variable route — it exceeds, never
  undercuts, the gate's contract.

**VERDICT: ACCEPT** — all four checks pass; gate green and demonstrably red-capable on defects
in the code it certifies.

