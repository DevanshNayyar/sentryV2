# Unit: route.django — Django urlpatterns path()/re_path() -> Endpoint

**Track:** route_detectors  **Gate:** G-ROUTE-DJANGO (`tests/test_route_django.py`, no-DB)
**Task:** `collectors/route_django.py::detect_routes` — recover a service-side Endpoint for
each `django.urls` `path()`/`re_path()` (and the ≤1.x `django.conf.urls.url` alias).

## What I built

- **`collectors/route_django.py`** (new, the only file touched — code-only build).
  `detect_routes(calls: list[dict]) -> list[dict]` is a **pure detector**: it consumes the
  canonical CpgCall stream (post-adapter dicts: `method_full_name`, `code`,
  `handler_full_name`) and returns inert endpoint dicts
  `{channel_id, http_method, route, handler_full_name}`. It **writes nothing** — the graph
  write (the ROUTES_TO edge via `framework.py`, normalize-before-write) is the correlator's
  job (`collectors/correlate.py::correlate_routes`), which already consumes this exact dict
  shape. This matches the layer contract in `tests/_route_helpers.py` and I4 in INTERFACES.md;
  no `Finding` is written and no schema shape is emitted by this unit.

### Detection logic (why it discriminates)
- **Registrar match on the RESOLVED full name**, not the surface token: a call fires only if
  its `method_full_name` is `{path, re_path, url}` AND its module is `django.urls` or
  `django.conf.urls` (or a submodule). This is what keeps a shadowed local `path()` or an
  unrelated `os.path` / `url()` from being read as a route.
- **Route recovered from the call's own source**: the first string literal in the argument
  list (regex tolerates `r/b/f/u` prefixes for raw regex routes and both quote styles;
  non-greedy so `name='...'` kwargs don't steal the match). `channel_id == route` — the URL
  path is the cross-service correlation key (Doc 21 §7). No literal → no endpoint (never a
  guessed channel).
- **`http_method` is None by design**: a Django URL pattern binds one route to one handler
  and the HTTP verb is dispatched *inside* the view (a function view answers every method),
  so — unlike Flask/FastAPI/Spring — a Django endpoint carries a route but no method. The
  gate asserts the route only.

## Both-polarity fixture (§1.4) — inputs from the immutable gate

- **FIRE (known-bad / route present):** `path('charge/', views.charge, name='charge')`
  (`method_full_name = django.urls.path`) → exactly one endpoint at route `charge/`.
- **SILENT (known-safe / non-route):** `NON_ROUTE_CALL` = `logger.info(...)`
  (`method_full_name = logging.Logger.info`) → `[]`.
- `test_django_both_polarities_required` asserts the discrimination jointly (route → 1,
  non-route → 0), so a fire-on-anything detector fails the SILENT half.

### Falsifiability check I ran (gate CAN go RED — CLAUDE.md §10)
Probed the detector directly against the gate's exact inputs plus extra polarity cases:
```
FIRE path():    [{'channel_id': 'charge/', 'http_method': None, 'route': 'charge/', 'handler_full_name': 'views.charge'}]
re_path():      [{'channel_id': '^charge/$', ...}]         # regex route recovered raw
legacy url():   [{'channel_id': '^charge/$', ...}]         # django.conf.urls alias
SILENT logger:  []
SILENT lookalike path (wrong module 'os.path'): []          # module discrimination holds
```
A fire-on-anything mutation returns an endpoint for the logger call → `test_django_silent_on_non_route`
and `test_django_both_polarities_required` go RED. A broken route extractor → the FIRE test
goes RED. The gate certifies real behavior, not a tautology.

## Gate output (pasted, this session — `.venv/bin/python -m pytest`)

```
$ .venv/bin/python -m pytest tests/test_route_django.py -v
============================= test session starts ==============================
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0 -- /Users/krishkuchroo/Documents/sentryV2/.venv/bin/python
cachedir: .pytest_cache
rootdir: /Users/krishkuchroo/Documents/sentryV2
configfile: pytest.ini
plugins: anyio-4.14.1
collecting ... collected 3 items

tests/test_route_django.py::test_django_detects_route PASSED             [ 33%]
tests/test_route_django.py::test_django_silent_on_non_route PASSED       [ 66%]
tests/test_route_django.py::test_django_both_polarities_required PASSED  [100%]

============================== 3 passed in 0.01s ===============================
```

**Status:** gate green (3/3), both polarities pass, falsifiability confirmed. Awaiting the
orchestrator's own G-ROUTE-DJANGO run + independent reviewer (I do not self-approve).

## [orchestrator] builder rc=0 @ 2026-07-03T07:51:28Z

- **`collectors/route_django.py`** — the only code file touched (code-only build; no `tests/`, `gate_registry.yaml`, `schema/`, or `fixtures/` writes — confirmed via `git status`).
- `detect_routes(calls) -> list[dict]` is a **pure detector** (the template for this track — no route detectors existed yet). It consumes the canonical CpgCall stream and returns inert endpoint dicts `{channel_id, http_method, route, handler_full_name}`. It **writes nothing** and no `Finding` — the graph write (ROUTES_TO via `framework.py`) is `correlate.py`'s job, which already consumes this exact dict shape (I4 / `_route_helpers.py` contract). The Wall is respected.

## Discrimination (why both polarities hold)
- Fires only when the **resolved** `method_full_name` is `{path, re_path, url}` **and** the module is `django.urls` / `django.conf.urls` — so `os.path`, a shadowed local `path()`, or a logger call stay silent.
- Route recovered from the call's own first string-literal arg (raw-string/quote-tolerant, non-greedy so `name='...'` kwargs don't steal it); `channel_id == route`.
- `http_method` is `None` by design — Django dispatches the verb inside the view; the gate asserts the route only.

## Gate output (this session, `.venv/bin/python -m pytest`)
```
tests/test_route_django.py::test_django_detects_route PASSED             [ 33%]
tests/test_route_django.py::test_django_silent_on_non_route PASSED       [ 66%]
tests/test_route_django.py::test_django_both_polarities_required PASSED  [100%]
============================== 3 passed in 0.01s ===============================
```

I also ran a **falsifiability probe** (CLAUDE.md §10): a fire-on-anything mutation returns an endpoint for the non-route logger call → the SILENT and both-polarity tests go RED. The gate certifies real behavior.

Build log appended to `BUILD_STATE/units/route.django.md`. I am **not** claiming approval — the orchestrator runs G-ROUTE-DJANGO itself and an independent reviewer must ACCEPT before this unit goes green.


## [orchestrator] objective gate G-ROUTE-DJANGO pass=True (debug loops=0) @ 2026-07-03T07:51:28Z
...                                                                      [100%]
3 passed in 0.01s

---

## [REVIEWER] independent review (cross-agent, Doc 22 §2) — 2026-07-03

Reviewer ≠ Builder. I did NOT edit the unit's code (falsifications were temp-mutate-then-restore,
each restore SHA-verified back to `01c1dee…`).

### 1. Gate re-run — GREEN
```
$ .venv/bin/python -m pytest tests/test_route_django.py -v
tests/test_route_django.py::test_django_detects_route PASSED             [ 33%]
tests/test_route_django.py::test_django_silent_on_non_route PASSED       [ 66%]
tests/test_route_django.py::test_django_both_polarities_required PASSED  [100%]
============================== 3 passed in 0.01s ===============================
```

### 2. Falsification — the gate CAN go RED (Doc 12), both polarities
- **Sabotage A** (`_is_django_route` → fire-on-anything): SILENT half goes RED —
  `test_django_silent_on_non_route` + `test_django_both_polarities_required` FAILED
  (logger call yielded an endpoint `channel_id='charged %s'`). → `2 failed, 1 passed`.
- **Sabotage B** (`_recover_route` → returns `"WRONG"`): FIRE half goes RED —
  `test_django_detects_route` FAILED (`route 'WRONG' != 'charge/'`), proving the gate
  asserts the *recovered route value*, not mere presence. → `1 failed, 2 passed`.
- **Restore → GREEN** (`3 passed`), SHA back to `01c1dee…`. Gate certifies real behavior, not a tautology.

### 3. Interface + schema conformance — PASS
- **Wall/I2:** pure detector, emits NO graph write and NO `Finding` (grep: zero `emit_*`/`session`/
  `Finding`). Identity/partition/`provenance` are stamped downstream at emit time — not this unit's job.
- **Endpoint schema (schema.json:363-367):** `channel_id` required (correlation key), `http_method`+`route`
  optional. Detector dict `{channel_id, http_method(None), route, handler_full_name}` conforms;
  `channel_id == route` is correct for an HTTP route (Doc 21 §7). schema.json untouched (no silent widening).
- **I4:** output is the L4 input to `correlate.py::correlate_routes` (reads `handler_full_name` for ROUTES_TO,
  `channel_id` for CALLS_ENDPOINT). `http_method=None` matches Django semantics (verb dispatched in-view) and
  the `_route_helpers.one_endpoint` contract (asserts method only when passed). NON-BLOCKING note: the build
  doc's "correlate_routes consumes this *exact* dict shape" is a slight overstatement — the correlator also
  needs `uid`/`static_binding`, supplied by the Endpoint-emit step between detection and correlation; this is
  a doc nuance, not a contract/gate weakening.

### 4. Cheat check — CLEAN
- `git diff` on `tests/test_route_django.py`, `tests/_route_helpers.py`, `gate_registry.yaml` all EMPTY;
  Builder touched only `collectors/route_django.py` (`git status`). No protected-path tamper.
- Gate is registered (`gate_registry.yaml:176`, not `(new)`), authored gate-first (RED-until-built).
- No xfail, no fixture/invariant softening. Both-polarity discrimination is real (proven by Sabotage A).

**VERDICT: ACCEPT.**

