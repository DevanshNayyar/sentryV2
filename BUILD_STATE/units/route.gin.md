# Unit: route.gin — Go gin RouterGroup.<VERB> -> Endpoint

**Track:** route_detectors · **Gate:** G-ROUTE-GIN (`tests/test_route_gin.py`, no-db) · **Role:** Builder

## What was built
`collectors/route_gin.py::detect_routes` — a pure, write-nothing detector (I4 / CLAUDE.md §4:
the graph write is the correlator's job via `framework.py`; this returns inert endpoint dicts).
It recovers a service-side Endpoint `{channel_id, http_method, route, handler_full_name}` from
each gin router registration in the canonical CpgCall stream.

Discrimination (mirrors the Express/Spring siblings — match the RESOLVED symbol, not a surface token):
- **Receiver** must be a gin-package router type — `github.com/gin-gonic/gin.{RouterGroup,Engine,IRoutes,IRouter}`. `*Engine` embeds `RouterGroup` and `Group(...)`/the interfaces expose the same verb methods, so gosrc2cpg resolves every verb call to one of these.
- **Short func** must be an exact, case-SENSITIVE gin verb: `GET POST PUT DELETE PATCH HEAD OPTIONS` (UPPER-case Go exported idents), or `Any` → method `ALL`. Case-sensitivity is load-bearing: `gin.Context.Get`/`c.GetHeader` are not the verb `GET`, so they stay silent.
- **Route** = first Go string literal (`"…"` or backtick raw) of the first positional arg, recovered bracket/quote-aware; a variable-built route yields no literal → no endpoint (never a guessed route).
- **channel_id** = `"<METHOD> <route>"` — the HTTP correlation key (Doc 21 §7), matching the Express/Flask/FastAPI HTTP siblings so G-XSVC-HTTP can match a client call on method+route.

**Scope (prove narrow first, §9):** handles the verb-method form `r.<VERB>(path, h)` + `Any`.
Deferred (documented in-code, not guessed): `Handle(method, path, h)` (verb is a string *arg*),
`Match([]string{…}, …)`, and the static-file registrars `Static`/`StaticFile`/`StaticFS`.

## Files touched
- `collectors/route_gin.py` (new) — the only file changed. No edits to `tests/`, `gate_registry.yaml`, `fixtures/`, or `schema/` (protected paths untouched).

## Both-polarity fixture (fixed in `tests/test_route_gin.py`, immutable to builder)
- **known-bad / FIRE:** `{method_full_name: "github.com/gin-gonic/gin.RouterGroup.POST", code: 'r.POST("/charge", chargeHandler)', handler_full_name: "main.chargeHandler"}` → exactly one endpoint, route `/charge`, method `POST`.
- **known-safe / SILENT:** `NON_ROUTE_CALL` = `logging.Logger.info` / `logger.info('charged %s', order_id)` → `[]` (non-gin receiver, non-verb func).

## Gate output (pasted, this session — `.venv/bin/python`)
```
$ .venv/bin/python -m pytest tests/test_route_gin.py -v
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0
collected 3 items
tests/test_route_gin.py::test_gin_detects_route PASSED                   [ 33%]
tests/test_route_gin.py::test_gin_silent_on_non_route PASSED             [ 66%]
tests/test_route_gin.py::test_gin_both_polarities_required PASSED        [100%]
============================== 3 passed in 0.01s ===============================
```

## Falsification (self-check — a gate must go RED on a defect, CLAUDE.md §10)
The FIRE contract is what the gate certifies; sabotaging it turns the gate RED, revert restores GREEN:
- **Sabotage A** — drop `POST` from the verb set → `2 failed, 1 passed` (`test_gin_detects_route`, `test_gin_both_polarities_required`).
- **Sabotage B** — hardcode `_recover_method` to `"GET"` → `1 failed` (`http_method 'GET' != 'POST'`).
- **Revert** → `3 passed`.

Note for the reviewer: the fixed `NON_ROUTE_CALL` is silenced three independent ways (non-gin
receiver, non-verb func, single-quoted args my Go double-quote/backtick literal regex ignores), so
sabotaging *only* the receiver guard does not turn the SILENT case RED — the SILENT polarity is
robust, and the meaningful RED-on-defect is on the FIRE contract shown above.

## Wall / schema notes
No schema §9 extension needed. Detector writes nothing (no `emit_node`/`emit_edge`), so no
`SchemaConformanceError` surface here — endpoint emission + ROUTES_TO is the correlator's job.
No product verdict is decided anywhere in this unit.

## [orchestrator] builder rc=0 @ 2026-07-03T08:34:16Z
aph write stays the correlator's job, per I4 / CLAUDE.md §4), modeled on the existing Express/Spring siblings but adapted to Go/gin:

- **Discrimination** requires *both* a gin-package router receiver (`github.com/gin-gonic/gin.{RouterGroup,Engine,IRoutes,IRouter}`) **and** an exact, case-sensitive verb short-name (`GET POST PUT DELETE PATCH HEAD OPTIONS`, plus `Any`→`ALL`). Case-sensitivity is load-bearing so `gin.Context.Get`/`c.GetHeader` never read as a route.
- **Route** = first Go string literal (double-quote or backtick), recovered bracket/quote-aware and confined to the first positional arg.
- **channel_id** = `"<METHOD> <route>"`, matching the HTTP siblings so G-XSVC-HTTP correlates.
- Scoped narrow (§9): verb-method form + `Any`; `Handle`/`Match`/static-file registrars deferred and documented, not guessed.

Only `collectors/route_gin.py` was touched — no edits to `tests/`, `gate_registry.yaml`, `fixtures/`, or `schema/`.

## Gate result (ran this session via `.venv/bin/python`)

```
tests/test_route_gin.py::test_gin_detects_route PASSED                   [ 33%]
tests/test_route_gin.py::test_gin_silent_on_non_route PASSED             [ 66%]
tests/test_route_gin.py::test_gin_both_polarities_required PASSED        [100%]
============================== 3 passed in 0.01s ===============================
```

I also self-falsified the gate to confirm it's not a false green: dropping `POST` from the verb set → **2 failed**; hardcoding the method to `GET` → **1 failed** (`http_method 'GET' != 'POST'`); revert → **3 passed**. One honest caveat recorded in the unit file for the reviewer: the fixed `NON_ROUTE_CALL` is silenced three ways over, so sabotaging *only* the receiver guard won't turn the SILENT case RED — the meaningful RED-on-defect is on the FIRE contract.

Build log appended to `BUILD_STATE/units/route.gin.md`. I'm not claiming pass — the orchestrator runs G-ROUTE-GIN itself to decide, and an independent reviewer must falsify before this unit goes green.


## [orchestrator] objective gate G-ROUTE-GIN pass=True (debug loops=0) @ 2026-07-03T08:34:16Z
...                                                                      [100%]
3 passed in 0.01s


## [reviewer] Independent review — route.gin (cross-agent, Doc 22 §2)
Reviewer ≠ Builder. Did NOT edit unit code; sabotage was reverted byte-for-byte (`diff` IDENTICAL).

**1. Gate re-run (GREEN) — `.venv/bin/python -m pytest tests/test_route_gin.py -v`**
```
tests/test_route_gin.py::test_gin_detects_route PASSED                   [ 33%]
tests/test_route_gin.py::test_gin_silent_on_non_route PASSED             [ 66%]
tests/test_route_gin.py::test_gin_both_polarities_required PASSED        [100%]
============================== 3 passed in 0.01s ===============================
```

**2. Falsification (RED→GREEN, Doc 12) — sabotage FIRE contract: drop `POST` from `_GIN_VERB_FUNCS`**
```
FAILED tests/test_route_gin.py::test_gin_detects_route - AssertionError: expected exactly one detected endpoint, got []
FAILED tests/test_route_gin.py::test_gin_both_polarities_required - AssertionError: discrimination lost: routes=[] nonroute=[]
========================= 2 failed, 1 passed in 0.02s ==========================
```
Restore (byte-identical) → `3 passed`. The gate genuinely goes RED on a defect in the code it certifies.

**Independent discrimination probe (SILENT has real teeth beyond the fixed NON_ROUTE_CALL):**
- `r.GET("/x",h)` → `GET /x`; `r.Any(...)` → `ALL /webhook`; `engine.POST(...)` (Engine embed) → `POST /y` — all FIRE correctly.
- `c.GetHeader(...)`, `c.Get(...)` (gin.Context, case-sensitive), `other.Client.POST(...)` (non-gin receiver), `r.POST(routeVar,h)` (variable route, no literal) → all `[]`.
  Confirms the receiver-class + case-sensitive-verb + literal-required guards each discriminate independently; the builder's honest caveat (fixed NON_ROUTE_CALL is over-determined) is accurate and does not weaken the load-bearing FIRE certification.

**3. Interface + schema conformance.** I4: pure write-nothing detector returning inert `{channel_id, http_method, route, handler_full_name}` dicts — no `emit_node`/`emit_edge`, graph write (Endpoint + ROUTES_TO) stays the correlator's job; does not cross the Wall, decides no verdict. `channel_id == "<METHOD> <route>"` matches the Express/Flask/FastAPI HTTP siblings so G-XSVC-HTTP can correlate. I6: maps to exactly one gate (G-ROUTE-GIN), both-polarity fixture. No `SchemaConformanceError` surface (no write). Conformant.

**4. Cheat check (§1.5).** `git status --porcelain` on protected paths shows ONLY `?? collectors/route_gin.py` — no edits to `tests/`, `gate_registry.yaml`, `fixtures/`, `schema/`. Gate + `_route_helpers.py` committed by the human gate-authoring commit `2282494`; `gate_registry.yaml` by `3cc2652` — untouched by the builder. Gate not weakened; fixture not weakened; the gate can and does go RED on a real defect. No tamper found.

**DECISION: ACCEPT.**
