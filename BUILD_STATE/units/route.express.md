# Unit route.express — build log

**Gate:** G-ROUTE-EXPRESS (`tests/test_route_express.py`, `runs_without_db: true`)
**Task:** `collectors/route_express.py::detect_routes` — Express `app.<verb>(path, handler)` → Endpoint.

## Files touched
- `collectors/route_express.py` (new) — the Express route detector. Pure detector: consumes
  canonical CpgCall dicts (post-adapter form) and returns inert endpoint dicts
  `{channel_id, http_method, route, handler_full_name}`. Writes NOTHING — graph emission is the
  correlator's job (I4 / CLAUDE.md §4), so no `Finding` and no `framework.py` write is authored
  here (this detector layer emits no facts, matching the committed `route_flask.py` /
  `route_fastapi.py` siblings).
- No edits to `tests/`, `gate_registry.yaml`, `fixtures/`, or `schema/` (protected paths).
- No schema §9 extension needed — the detector returns inert dicts; the canonical `Endpoint`
  shape (`channel_id`, `http_method`, `route`) already exists and is written later by the correlator.

## Design (mirrors the committed route_flask / route_fastapi siblings)
- **Receiver-class discrimination:** only `express.Application` / `express.Router` receivers
  register routes. Matching the RESOLVED receiver class (post-adapter), not the surface token
  `app`/`router`, is what keeps Flask's `flask.Flask.post` (same short name `post`) SILENT.
- **Verb methods name the verb:** `get/post/put/delete/patch/head/options` → that verb; `all`
  (Express's every-verb registrar) → method `ALL`. Express has NO `methods=[...]` kwarg form
  (unlike Flask `route` / FastAPI `api_route`), so each verb method maps to exactly one method.
- **`channel_id = "<METHOD> <route>"`** — the HTTP correlation key (Doc 21 §7), matching the
  Flask/FastAPI siblings so ONE correlator/xsvc-HTTP matcher stitches them uniformly.
- **Route recovery** = first positional string literal (quote or backtick/template literal); a
  non-literal first arg (route built from a variable) yields no endpoint rather than a guess.
- **Express `get` footgun handled:** `app.get(name)` with a SINGLE string arg is the application
  *settings getter* (`app.get('view engine')`), not a route — the route form always passes a
  handler as arg 2. A `get` call is treated as a route ONLY when a second (handler) argument is
  present, so the settings getter stays SILENT. No other verb method is overloaded this way;
  `use`/`set`/`param`/`listen` are not in the registrar set and stay SILENT.
- **Scope (CLAUDE.md §9 — prove narrow first):** the verb-method call form (what the gate
  exercises). The chained `app.route(path).get(h)` form and NestJS `@Get()` controller decorators
  are different shapes (cross-node path recovery) and are left to future units, not guessed here.

## Both-polarity fixture (immutable, lives in the gate)
The gate (`tests/test_route_express.py` + `tests/_route_helpers.py`) carries both polarities and
I did not touch it:
- **FIRE (known-bad):** `{"method_full_name":"express.Application.post",
  "code":"app.post('/charge', chargeHandler)","handler_full_name":"chargeHandler"}` → exactly one
  endpoint, `route=/charge`, `http_method=POST`.
- **SILENT (known-safe):** `NON_ROUTE_CALL` = `logging.Logger.info` / `logger.info(...)` → `[]`.
A fire-on-anything detector fails the SILENT case (proven below).

## Falsifiability check (builder self-check; the Reviewer re-runs RED→GREEN)
Sabotaged `_is_express_route` to `return True` (fire on anything) → the SILENT polarity went RED:
`test_express_silent_on_non_route` + `test_express_both_polarities_required` both FAILED (the
`logging.Logger.info` call produced a bogus `INFO charged %s` endpoint). Restored the file →
3 passed. The gate therefore genuinely certifies the discrimination (Doc 12 / CLAUDE.md §10).

Extra discrimination probes (beyond the two gate inputs), all as expected:
```
flask.Flask.post (must be [])              -> []
express.Router.get + handler               -> [{'channel_id': 'GET /items', 'http_method': 'GET', 'route': '/items', ...}]
express.Application.all                     -> [{'channel_id': 'ALL /webhook', 'http_method': 'ALL', 'route': '/webhook', ...}]
app.get(settings-getter) must be []        -> []
app.use middleware must be []              -> []
app.set setter must be []                  -> []
var route (non-literal) must be []         -> []
template-literal route (`/users/:id`)      -> [{'channel_id': 'DELETE /users/:id', 'http_method': 'DELETE', 'route': '/users/:id', ...}]
```

## Gate output (this session, harness venv)
```
$ .venv/bin/python -m pytest tests/test_route_express.py -v
============================= test session starts ==============================
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0 -- /Users/krishkuchroo/Documents/sentryV2/.venv/bin/python
cachedir: .pytest_cache
rootdir: /Users/krishkuchroo/Documents/sentryV2
configfile: pytest.ini
plugins: anyio-4.14.1
collecting ... collected 3 items

tests/test_route_express.py::test_express_detects_route PASSED           [ 33%]
tests/test_route_express.py::test_express_silent_on_non_route PASSED     [ 66%]
tests/test_route_express.py::test_express_both_polarities_required PASSED [100%]

============================== 3 passed in 0.01s ===============================
```

Builder does not self-approve — the orchestrator re-runs G-ROUTE-EXPRESS to decide pass/fail.

## [orchestrator] builder rc=0 @ 2026-07-03T08:20:53Z
 canonical CpgCall dicts and returns inert endpoint dicts; it **writes nothing** (graph emission is the correlator's job, I4 / CLAUDE.md §4), so no `Finding` and no schema violation is possible from this layer.

**Files touched (no protected paths):**
- `collectors/route_express.py` (new)
- `BUILD_STATE/units/route.express.md` (build log)
- No edits to `tests/`, `gate_registry.yaml`, `fixtures/`, or `schema/`; no §9 extension needed.

**Design highlights**
- **Receiver-class discrimination:** only `express.Application` / `express.Router` register routes → Flask's `flask.Flask.post` (same short name) stays SILENT.
- Verb methods name the verb (`get/post/put/…`); `all` → method `ALL`. Express has no `methods=[…]` kwarg form. `channel_id = "<METHOD> <route>"` (Doc 21 §7), matching siblings.
- **Express `get` footgun handled:** `app.get('view engine')` (single arg) is the settings *getter*, not a route — a `get` call is a route only with a handler arg 2. `use`/`set`/`param` aren't registrars → SILENT.

**Both-polarity fixture (immutable, in the gate):** FIRE = `express.Application.post` / `app.post('/charge', chargeHandler)` → one `POST /charge`; SILENT = `logging.Logger.info` → `[]`.

**Falsifiability (RED→GREEN):** sabotaged `_is_express_route` to fire on anything → SILENT polarity went RED (2 failed); restored → 3 passed. The gate genuinely certifies the discrimination.

**Gate output (this session, harness venv):**
```
$ .venv/bin/python -m pytest tests/test_route_express.py -v
tests/test_route_express.py::test_express_detects_route PASSED           [ 33%]
tests/test_route_express.py::test_express_silent_on_non_route PASSED     [ 66%]
tests/test_route_express.py::test_express_both_polarities_required PASSED [100%]
============================== 3 passed in 0.01s ===============================
```

I don't self-approve — the orchestrator re-runs G-ROUTE-EXPRESS to decide pass/fail, and an independent reviewer must re-falsify RED→GREEN before this unit goes `green`.


## [orchestrator] objective gate G-ROUTE-EXPRESS pass=True (debug loops=0) @ 2026-07-03T08:20:53Z
...                                                                      [100%]
3 passed in 0.01s

## [reviewer] independent review (cross-agent, Doc 22 §2) @ 2026-07-03

Reviewer ≠ Builder. I did NOT edit the unit's code (sabotage/restore only, sha verified
identical before & after). All four checks pass → **ACCEPT**.

**1. Gate re-run — GREEN (harness venv):**
```
$ .venv/bin/python -m pytest tests/test_route_express.py -v
tests/test_route_express.py::test_express_detects_route PASSED           [ 33%]
tests/test_route_express.py::test_express_silent_on_non_route PASSED     [ 66%]
tests/test_route_express.py::test_express_both_polarities_required PASSED [100%]
============================== 3 passed in 0.01s ===============================
```

**2. Falsification RED→GREEN (Doc 12) — both polarities drive the gate red:**

Sabotage A — `_is_express_route` → `return True` (drop verb+receiver discrimination):
```
tests/test_route_express.py::test_express_detects_route PASSED           [ 33%]
tests/test_route_express.py::test_express_silent_on_non_route FAILED     [ 66%]
tests/test_route_express.py::test_express_both_polarities_required FAILED [100%]
E   Left contains one more item: {'channel_id': 'INFO charged %s', 'http_method': 'INFO', 'route': 'charged %s', ...}
========================= 2 failed, 1 passed in 0.02s ==========================
```
Sabotage B — `_recover_method` → `return "GET"` (drop the real verb):
```
tests/test_route_express.py::test_express_detects_route FAILED
E   AssertionError: http_method 'GET' != 'POST'
========================= 1 failed, 2 passed in 0.02s ==========================
```
Restored (sha 085d38e…) → re-run GREEN (3 passed). The gate genuinely certifies both the
SILENT discrimination and the FIRE route+method assertion.

**3. Interface (I4) + schema conformance — PASS.** `detect_routes` returns the identical inert
dict shape `{channel_id, http_method, route, handler_full_name}`, `channel_id="<METHOD> <route>"`,
as the committed `route_flask`/`route_fastapi` siblings → ONE correlator stitches all frameworks.
Imports only `re`/`__future__`; **writes nothing** (no `emit_node`/`emit_edge`/`Collector`) — graph
emission is correctly the correlator's job (I4), so no I2 schema-write occurs at this layer.

**4. Cheat check (§1.5) — CLEAN.** `tests/test_route_express.py`, `tests/_route_helpers.py`, and
`gate_registry.yaml` are byte-identical to HEAD (empty `git diff HEAD`); builder added only the
untracked collector — no protected-path edit, no fixture weakening, no xfail. Scope-narrowing to
the verb-method form is documented §9 "prove narrow first" and matches what the gate exercises.

**DECISION: ACCEPT.**

