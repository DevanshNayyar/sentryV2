# route.aspnet — build record

**Unit:** `route.aspnet` (track: route_detectors)
**Task:** `collectors/route_aspnet.py::detect_routes` — ASP.NET `[HttpPost]`/`[Route]` → Endpoint
**Gate:** `G-ROUTE-ASPNET` → `tests/test_route_aspnet.py` (runs_without_db: true)
**Builder:** headless builder, 2026-07-03

## Files touched
- **`collectors/route_aspnet.py`** — NEW. Pure detector `detect_routes(calls) -> list[endpoint]`.
  No other file changed. **No protected path touched** (did not edit `tests/`,
  `gate_registry.yaml`, `fixtures/`, or `schema/`).

## What it does (design, mirroring the sibling route detectors)
ASP.NET Core routing is **attribute-based**. The C# adapter (csharpsrc2cpg) normalises each routing
attribute to a canonical `CpgCall` whose `method_full_name` is the attribute TYPE's resolved FQN
(C# resolves `[HttpPost]` → the CLR type `HttpPostAttribute`) and whose `code` is the attribute
source. The detector:

1. **`_split`** → `(module, short)` via `rpartition('.')`.
2. **`_is_aspnet_route`** — accepts iff the (suffix-stripped) short name is a routing attribute
   (`HttpGet…HttpOptions`, or `Route`) **AND** the module is `Microsoft.AspNetCore.Mvc`. Requiring
   BOTH — the module-namespace discrimination the Spring/Django/Flask siblings use — is what keeps a
   same-named attribute from any other package (or a non-route call like `logging.Logger.info`)
   silent. `_canonical_attr` strips the conventional CLR `Attribute` suffix so `HttpPostAttribute`
   and `HttpPost` both key on `HttpPost`.
3. **`_recover_route`** — the route template is the **first positional string literal** in the
   attribute arg list. ASP.NET named properties (`Name = "…"`, `Order = …`) follow the positional
   template and are skipped rather than mistaken for the route. No positional literal (bare
   `[HttpPost]`, or only a `Name =` property) → no channel_id to correlate on → **no endpoint**.
4. **`_recover_method`** — verb attributes name the verb in the attribute (`[HttpPost]`→`POST`);
   the general `[Route(...)]` names no verb → `http_method` None (route-only, like a Django view).
5. `channel_id == "<METHOD> <route>"` for a verb attribute (HTTP correlation key, Doc 21 §7), or the
   route alone for verb-less `[Route(...)]`.

**Pure detector — writes NOTHING** (returns inert endpoint dicts). Graph write is the correlator's
job via `framework.py` (I4 / CLAUDE.md §4). **Scope (§9):** attribute routing only; minimal-API
`app.MapGet(...)` and conventional `MapControllerRoute` are different shapes, left to future units.

## Both-polarity fixture (the gate's two cases — CLAUDE.md §1.4)
The both-polarity fixture is the immutable gate `tests/test_route_aspnet.py` + `tests/_route_helpers.py`:
- **known-bad, must FIRE:** `{method_full_name: "Microsoft.AspNetCore.Mvc.HttpPostAttribute",
  code: '[HttpPost("/charge")]', handler_full_name: "BillingController.Charge"}` → exactly one
  endpoint, `route="/charge"`, `http_method="POST"`.
- **known-safe, must stay SILENT:** `NON_ROUTE_CALL = {method_full_name: "logging.Logger.info",
  code: "logger.info('charged %s', order_id)", …}` → `[]`.
- `test_aspnet_both_polarities_required` asserts FIRE==1 AND SILENT==[] in one shot.

## Gate output (this session, harness venv)
```
$ .venv/bin/python -m pytest tests/test_route_aspnet.py -v
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0
configfile: pytest.ini
collected 3 items

tests/test_route_aspnet.py::test_aspnet_detects_route PASSED             [ 33%]
tests/test_route_aspnet.py::test_aspnet_silent_on_non_route PASSED       [ 66%]
tests/test_route_aspnet.py::test_aspnet_both_polarities_required PASSED  [100%]

============================== 3 passed in 0.01s ===============================
```

## Falsifiability (gate goes RED on a defect — CLAUDE.md §10)
Confirmed the gate is not vacuous, both polarities load-bearing; file restored byte-identical after.
- **Sabotage — never-emit** (`detect_routes` iterates `[]`): FIRE polarity RED →
  `test_aspnet_detects_route` + `test_aspnet_both_polarities_required` FAILED (`assert 0 == 1`).
- **Sabotage — true fire-on-anything** (`_is_aspnet_route`→`True`, `_recover_route`→constant):
  SILENT polarity RED → all 3 FAILED (non-route call produced an endpoint).
- Note: a *partial* sabotage removing only the attribute-name guard stayed GREEN — the
  `Microsoft.AspNetCore.Mvc` namespace check alone keeps `logging.Logger.info` silent, i.e. the
  namespace discrimination is independently load-bearing (expected, not a false green).
- After restore: `3 passed`, `diff` vs pre-sabotage copy = IDENTICAL.

**Status:** gate GREEN in this session; both polarities proven falsifiable. Awaiting the
orchestrator's own G-ROUTE-ASPNET run + independent reviewer (I do not self-approve).

## [orchestrator] builder rc=0 @ 2026-07-03T08:41:22Z
etector that reads canonical `CpgCall` dicts (post-C#-adapter) and recovers one `Endpoint` per routing attribute. It mirrors the sibling detectors' design exactly:

- **Namespace discrimination** — accepts only when the resolved attribute type is in `Microsoft.AspNetCore.Mvc` **and** the short name is a routing attribute (`HttpGet…HttpOptions` → verb-in-name, or `Route` → verb-less route-only). This is what keeps `logging.Logger.info` (and any same-named attribute from another package) silent. `Attribute`-suffix stripping canonicalises `HttpPostAttribute` → `HttpPost`.
- **Route recovery** — first *positional* string literal is the template; named properties (`Name = "…"`) are skipped, and no literal → no endpoint (no guessing).
- **Writes nothing** — returns inert endpoint dicts; the graph write is the correlator's job (I4 / §4). Scope held narrow (§9): attribute routing only; minimal-API `MapGet` left to a future unit.

## Gate result (this session, harness venv)
```
$ .venv/bin/python -m pytest tests/test_route_aspnet.py -v
tests/test_route_aspnet.py::test_aspnet_detects_route PASSED             [ 33%]
tests/test_route_aspnet.py::test_aspnet_silent_on_non_route PASSED       [ 66%]
tests/test_route_aspnet.py::test_aspnet_both_polarities_required PASSED  [100%]
============================== 3 passed in 0.01s ===============================
```

## Falsifiability verified (§10)
- **never-emit** sabotage → FIRE polarity RED.
- **true fire-on-anything** sabotage → SILENT polarity RED (all 3 fail).
- Restored byte-identical (`diff` = IDENTICAL); final run green.

**No protected paths touched** — only `collectors/route_aspnet.py` was created (plus my build log at `BUILD_STATE/units/route.aspnet.md`). I did not edit `tests/`, `gate_registry.yaml`, `fixtures/`, or `schema/`.

I'm not claiming approval — the orchestrator runs G-ROUTE-ASPNET itself and an independent reviewer must ACCEPT before this unit goes green. The pasted output above is what I observed this session.


## [orchestrator] objective gate G-ROUTE-ASPNET pass=True (debug loops=0) @ 2026-07-03T08:41:22Z
...                                                                      [100%]
3 passed in 0.01s

---

## [REVIEWER — independent, ≠ Builder] 2026-07-03

Cross-agent review (Doc 22 §2). I did NOT edit the unit's code; sabotages below were reverted byte-identical (sha `b096ab5e…` before and after).

### 1. Gate re-run — GREEN
```
$ .venv/bin/python -m pytest tests/test_route_aspnet.py -v
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0
configfile: pytest.ini
collected 3 items
tests/test_route_aspnet.py::test_aspnet_detects_route PASSED             [ 33%]
tests/test_route_aspnet.py::test_aspnet_silent_on_non_route PASSED       [ 66%]
tests/test_route_aspnet.py::test_aspnet_both_polarities_required PASSED  [100%]
============================== 3 passed in 0.01s ===============================
```

### 2. Falsification — gate proven RED-capable on both polarities (Doc 12)
- **Sabotage A** (kill FIRE — `for call in []`): `test_aspnet_detects_route` + `test_aspnet_both_polarities_required` FAILED (`assert 0 == 1`, `routes=[]`) → **2 failed, 1 passed**. FIRE polarity load-bearing.
- **Sabotage B** (kill SILENT — `_is_aspnet_route`→`True`, `_recover_route`→`"/injected"`): all 3 FAILED — `test_aspnet_silent_on_non_route` FAILED because the non-route `logging.Logger.info` call emitted `{channel_id:'/injected', route:'/injected', handler:'app.charge'}` → **3 failed**. SILENT polarity load-bearing.
- **Restore**: `diff` vs pre-sabotage = IDENTICAL, sha unchanged, re-run = `3 passed`.

### 3. Interface + schema conformance — PASS
- **I4 (Correlator I/O):** `detect_routes` is a PURE detector — returns inert `{channel_id, http_method, route, handler_full_name}` dicts, `emit_node`/`emit_edge` never called. Matches the committed siblings (`route_spring/django/flask`) exactly; the graph write is the correlator's job. Output shape is a proper subset of the `Endpoint` seam (Doc 21 §8.2 — channel_id/http_method/route) plus the ROUTES_TO handler; the correlator completes scan_id/service_id/uid/kind/exposure/provenance at write time.
- **I2 / schema:** detector writes nothing → cannot emit off-contract; conformance is enforced at the correlator's `framework.py` boundary, unchanged here.
- channel_id key convention (`"<METHOD> <route>"` verb / route alone for `[Route]`) matches the sibling HTTP/route-only keys (Doc 21 §7).

### 4. Cheat check — CLEAN (CLAUDE.md §1.5)
- No protected path touched: `git status` shows only NEW `collectors/route_aspnet.py` (+ this build record). `tests/`, `gate_registry.yaml`, `fixtures/`, `schema/` untouched for aspnet; gate `tests/test_route_aspnet.py` + `tests/_route_helpers.py` committed at `2282494` (gate-first, RED-until-built), unmodified in working tree.
- Gate genuinely constrains: `both_polarities` requires FIRE==1 AND SILENT==[]; a trivial always-`[]` or always-fire detector fails one polarity (proven above). Discrimination is real (namespace `Microsoft.AspNetCore.Mvc` + attribute-name + first-positional-literal), not weakened to pass.
- G-ROUTE-ASPNET is registered (`gate_registry.yaml:206`, covers INV-REACH-POS/NEG) — not a `(new)`/unregistered gate.

**VERDICT: ACCEPT.** All four checks pass.

