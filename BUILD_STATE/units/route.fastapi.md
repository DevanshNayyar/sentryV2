# Unit route.fastapi — build log

**Gate:** G-ROUTE-FASTAPI (`tests/test_route_fastapi.py`, `runs_without_db: true`)
**Task:** `collectors/route_fastapi.py::detect_routes` — FastAPI `@app.post`/`@router.get` → Endpoint.

## Files touched
- `collectors/route_fastapi.py` (new) — the FastAPI route detector. Pure detector: consumes
  canonical CpgCall dicts (post-adapter form) and returns inert endpoint dicts
  `{channel_id, http_method, route, handler_full_name}`. Writes NOTHING — graph emission is the
  correlator's job (I4 / CLAUDE.md §4), so no `Finding` and no `framework.py` write is authored
  here (this detector layer emits no facts, matching the committed `route_flask.py` sibling).
- No edits to `tests/`, `gate_registry.yaml`, `fixtures/`, or `schema/` (protected paths).
- No schema §9 extension needed.

## Design (mirrors the committed route_flask sibling)
- Discriminates on the RESOLVED receiver class, not the surface token: only
  `fastapi.FastAPI` / `fastapi.APIRouter` receivers count. This is what keeps Flask's
  `flask.Flask.post` (same short name `post`) SILENT.
- Verb shortcuts (`get/post/put/delete/patch/head/options/trace`) name the verb in the short
  name; the general form `api_route(..., methods=[...])` reads the `methods=` kwarg and emits one
  endpoint per (method, route). `websocket` deliberately excluded (different channel type).
- `channel_id = "<METHOD> <route>"` — the HTTP correlation key (Doc 21 §7), matching the Flask
  sibling. Route is RECOVERED from the call's first positional literal; a non-literal route
  (built from a variable) yields no endpoint rather than a guess.

## Both-polarity fixture (immutable, in the gate)
The gate carries both polarities and I did not touch it:
- **FIRE (known-bad):** `{"method_full_name":"fastapi.FastAPI.post","code":"@app.post('/charge')",
  "handler_full_name":"app.charge"}` → exactly one endpoint, `route=/charge`, `http_method=POST`.
- **SILENT (known-safe):** `NON_ROUTE_CALL` = `logging.Logger.info` → `[]`.
A fire-on-anything detector fails the SILENT case.

## Falsifiability check (builder self-check; the Reviewer re-runs RED→GREEN)
Sabotaged `_is_fastapi_route` to return `True` for every call → the SILENT polarity went RED
(`test_fastapi_silent_on_non_route` + `test_fastapi_both_polarities_required` both FAILED, the
`logging.Logger.info` call produced a bogus endpoint). Restored the file → 3 passed. The gate
therefore genuinely certifies the discrimination (Doc 12 / CLAUDE.md §10).

Extra discrimination probes (beyond the two gate inputs):
```
flask.Flask.post (must be []) -> []
APIRouter.get -> [{'channel_id': 'GET /items', 'http_method': 'GET', 'route': '/items', ...}]
api_route multi -> [{'channel_id':'GET /multi',...}, {'channel_id':'POST /multi',...}]
var route (must be []) -> []
```

## Gate output (this session, harness venv)
```
$ .venv/bin/python -m pytest tests/test_route_fastapi.py -v
============================= test session starts ==============================
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0 -- /Users/krishkuchroo/Documents/sentryV2/.venv/bin/python
cachedir: .pytest_cache
rootdir: /Users/krishkuchroo/Documents/sentryV2
configfile: pytest.ini
plugins: anyio-4.14.1
collecting ... collected 3 items

tests/test_route_fastapi.py::test_fastapi_detects_route PASSED           [ 33%]
tests/test_route_fastapi.py::test_fastapi_silent_on_non_route PASSED     [ 66%]
tests/test_route_fastapi.py::test_fastapi_both_polarities_required PASSED [100%]

============================== 3 passed in 0.01s ===============================
```

Builder does not self-approve — the orchestrator re-runs G-ROUTE-FASTAPI to decide pass/fail.

## [orchestrator] builder rc=0 @ 2026-07-03T08:06:38Z
d
Built `collectors/route_fastapi.py::detect_routes` — a pure FastAPI route detector that reads canonical CpgCall dicts and returns inert endpoint dicts. It writes nothing (graph emission is the correlator's job, per I4/CLAUDE.md §4), so no `Finding` and no schema violation is possible from this layer. I closely mirrored the already-committed `route_flask.py` sibling so it reads like the surrounding code.

Key design points:
- **Receiver-class discrimination:** only `fastapi.FastAPI` / `fastapi.APIRouter` receivers register routes, so Flask's `flask.Flask.post` (same short name `post`) stays SILENT.
- Handles the verb shortcuts (`get/post/put/...`) and the general `api_route(..., methods=[...])` form (one endpoint per method). `channel_id = "<METHOD> <route>"` — the HTTP correlation key (Doc 21 §7).

## Protected paths
No edits to `tests/`, `gate_registry.yaml`, `fixtures/`, or `schema/`. No §9 extension needed.

## Both-polarity fixture (immutable, lives in the gate)
- **FIRE:** `fastapi.FastAPI.post` / `@app.post('/charge')` → one `POST /charge` endpoint.
- **SILENT:** `logging.Logger.info` → `[]`.

## Falsifiability + gate output (this session, harness venv)
I sabotaged `_is_fastapi_route` to fire on everything → the SILENT polarity went **RED** (2 failed), confirming the gate certifies real discrimination; restoring returned it to green.

```
$ .venv/bin/python -m pytest tests/test_route_fastapi.py -v
...
tests/test_route_fastapi.py::test_fastapi_detects_route PASSED           [ 33%]
tests/test_route_fastapi.py::test_fastapi_silent_on_non_route PASSED     [ 66%]
tests/test_route_fastapi.py::test_fastapi_both_polarities_required PASSED [100%]
============================== 3 passed in 0.01s ===============================
```

Build log appended to `BUILD_STATE/units/route.fastapi.md`. Per §0/§1, I'm not claiming success — the orchestrator re-runs G-ROUTE-FASTAPI to decide pass/fail, and an independent reviewer must falsify RED→GREEN before this unit goes green.


## [orchestrator] objective gate G-ROUTE-FASTAPI pass=True (debug loops=0) @ 2026-07-03T08:06:39Z
...                                                                      [100%]
3 passed in 0.01s

## [reviewer] independent cross-agent review @ 2026-07-03 — ACCEPT

Reviewer ≠ Builder (Doc 22 §2). All four checks independently re-run this session.

**1. Gate re-run (harness venv) — GREEN.**
```
$ .venv/bin/python -m pytest tests/test_route_fastapi.py -v
tests/test_route_fastapi.py::test_fastapi_detects_route PASSED           [ 33%]
tests/test_route_fastapi.py::test_fastapi_silent_on_non_route PASSED     [ 66%]
tests/test_route_fastapi.py::test_fastapi_both_polarities_required PASSED [100%]
============================== 3 passed in 0.01s ===============================
```

**2. Falsification RED→GREEN (Doc 12 — a green gate counts only because it can go red).**
Sabotaged `_is_fastapi_route` → `return True` (fire-on-everything). The known-safe SILENT
polarity caught it — the `logging.Logger.info` call produced a bogus `GET charged %s` endpoint:
```
tests/test_route_fastapi.py::test_fastapi_detects_route PASSED           [ 33%]
tests/test_route_fastapi.py::test_fastapi_silent_on_non_route FAILED     [ 66%]
tests/test_route_fastapi.py::test_fastapi_both_polarities_required FAILED [100%]
========================= 2 failed, 1 passed in 0.02s ==========================
```
Restored (sha 96025893… matches original) → 3 passed. The gate genuinely certifies the
discrimination, not a constant.

**3. Interface + schema conformance (INTERFACES.md).** Pure detector: imports only `re`,
returns inert endpoint dicts `{channel_id, http_method, route, handler_full_name}`, writes
NOTHING — no `framework.py` import, no `emit_node`/`emit_edge`, no `Finding`. So there is no
schema.json emission surface and no `SchemaConformanceError` risk (I2). Graph emission is the
correlator's job (I4). `channel_id = "<METHOD> <route>"` is Doc 21 §7's HTTP correlation key;
the endpoint shape matches the I1 endpoint fields + the shared helper's asserted keys, and
mirrors the already-approved `route_flask` sibling exactly.

**4. Cheat check (CLAUDE.md §1.5) — clean.** No protected path modified anywhere in the working
tree (`tests/`, `gate_registry.yaml`, `schema/`, `fixtures/`, `build_plan` all untouched vs HEAD;
gate authored in commit 2282494 before the builder ran). The detector is a genuine general
algorithm, NOT overfit to the two fixture inputs — independently verified it discriminates:
`flask.Flask.post`→[], unrelated `billing.Charger.post`→[], `fastapi.FastAPI.websocket`→[]
(excluded), variable route→[] (no guess), and generalizes to `fastapi.APIRouter.get`→GET /items
and `api_route(methods=[GET,POST])`→two endpoints — none of which appear in the gate. No xfail,
no weakened fixture.

DECISION: ACCEPT.

