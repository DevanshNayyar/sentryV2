# JS request-source taint seeding — design (Spec #1)

- **Date:** 2026-07-10
- **Status:** DRAFT FOR REVIEW
- **Track:** detection recall / taint engine (behind the Wall, §0/§2 conformant)
- **Language proof:** JavaScript / Express first (§9 prove-narrow)
- **Depends on:** nothing new — reuses the `FLOWS_TO` edge, `collapse_flows`, and the wired
  `reachable_tainted_sink` verdict. No schema change.

## 1. Problem

The production pipeline returns **0 findings on OWASP/NodeGoat** despite ~15 real, documented
vulnerabilities. Verified root cause: `collectors/joern_adapter.collapse_flows` only seeds taint
from (a) single-flat-call sources (`req.get('x')`) and (b) annotated handler parameters
(`@RequestParam`). It never seeds **request-derived field-access chains** (`req.body.x`,
`req.query.y`, `req.params.z`, `req.headers.*`) — which is how Express/Flask apps actually receive
input. The gap is already documented in `dispatch/catalog_data/javascript_taint.py`, whose source
uses `req.get('cmd')` *"rather than the multi-level `req.query.cmd` chain, because jssrc does not
collapse multi-level chains into FLOWS_TO (a known collapse_flows engine gap tracked separately)."*
This spec closes that gap.

## 2. Goal & scope

Seed taint from request-derived fieldAccess expressions so the already-wired
`reachable_tainted_sink` verdict fires on real Express input. Behind the Wall: adapter-seed +
inert catalog data + fixtures + gate only. No verdict change, no schema change.

**Non-goals (this spec):**
- **Sanitizers / barriers** — that is Spec #2 (`#3` arg→return through-call propagation **+** `#1`
  the `sanitizer_fqns` barrier). The SPIKE proved a barrier is *vacuous/unfalsifiable* without
  through-call propagation, so it is deliberately deferred.
- **Flask / Java / Koa / Rails** request sources — each is its own SPIKE + catalog entry (see §9).
- **Positional handler detection** (a param passed to `app.get/post`) — v1 uses name-match only.
- Any multi-level source shape other than fieldAccess chains.

## 3. SPIKE evidence (verified against real `jssrc` output, not assumed)

Throwaway capture of `app.post('/run',(req,res)=>{ child_process.exec(req.body.cmd) })` and its
`sanitize()`-wrapped sibling (`--language jssrc`, `--repr=all --format=graphson`):

1. **Shape.** `req.body.cmd` is a nested `<operator>.fieldAccess`: outer `req.body.cmd` → base
   `req.body` → base `IDENTIFIER req`. The sink `child_process.exec(cmd)` takes the tainted arg at
   `ARGUMENT_INDEX 1` (matches the catalog's existing `dangerous_arg=1`).
2. **Reachability (decides the seed target).** Seeding the **outer fieldAccess node** reaches the
   sink via the existing walk: `fieldAccess(req.body.cmd) →REACHING_DEF→ cmd → cmd → exec (arg 1)`.
   Seeding the **`req` parameter** reaches **nothing** (the rd chain dead-ends at `req.body`; there
   is no rd hop into the outer fieldAccess). ⇒ **seed the expression, not the param.**
3. **Prune retention.** `fixtures/docling_cpg/prune_graphson.py` already keeps `CALL` (fieldAccess)
   + `IDENTIFIER` + `REACHING_DEF` + `ARGUMENT`, and `collapse_flows` runs at **gate time** inside
   `project_graphson` (via `findings_for_captured_cpg`). ⇒ **no prune change; existing fixtures need
   no re-capture.** Only the new JS fixtures are captured once.
4. **Barrier coupling (why sanitizers are out of scope here).** In the sanitized case `sanitize()`
   is a real first-party call on the path; the current engine stops at the first enclosing real call
   and has **no arg→return propagation**, so a sanitized flow is already silent — but for the *wrong
   reason* (any interposed call breaks it). A barrier built now could not be falsified. Deferred to
   Spec #2.

## 4. Design

### 4.1 Source identification (hybrid: name + expression-anchor)

A **request-source** is an `<operator>.fieldAccess` CALL whose **base-chain root `IDENTIFIER`** has
`NAME ∈ REQUEST_PARAM_NAMES = {"req", "request"}`. Walk the fieldAccess base operand (`ARGUMENT`
index 1) recursively down to the root identifier and match its name. Seeding *every* request-rooted
fieldAccess node is safe: inner nodes that reach no sink emit nothing; only the outermost expression
that actually reaches a sink emits a flow — so no "outermost" bookkeeping is needed.

> Stricter anchor (deferred, not v1): additionally require the root identifier to resolve to a
> `METHOD_PARAMETER_IN` (rejects a local named `req`). Name-match suffices for the narrow proof; the
> rename/non-handler limitation is stated in §6.

### 4.2 Seeding mechanism (reuse the param-source self-flow)

For each request-source fieldAccess node, run the **same** `REACHING_DEF` walk + self-flow anchor
the param-source seed already uses (`collapse_flows:242-273`): walk `rd` forward; when the flow
reaches a real call `rc` at entered arg index `idx`, emit a self-flow
`FLOWS_TO {out=rc, in=rc, arg_index=idx, provenance="inferred"}`. This is byte-for-byte the shape
the param-source track emits, so it plugs into the already-green `reachable_tainted_sink` path with
no verdict change. Interprocedural stitch (`stitch_target`, §11) applies unchanged.

### 4.3 Catalog data

Extend `dispatch/catalog_data/param_sources.py` with `REQUEST_PARAM_NAMES = frozenset({"req",
"request"})` — pure inert data, late-imported by `collapse_flows` (the Wall holds). Same cohesion
as the existing `SOURCE_ANNOTATIONS` there (all are parameter/request taint-source catalogs).

### 4.4 Provenance / confidence

Self-flow provenance = `inferred` (a name-convention source, not a proven DDG endpoint). The
resulting `reachable_tainted_sink` Finding confidence = `provisional` (to be confirmed against the
verdict's stamping during the build).

## 5. Both-polarity gate — `G-TAINT-JS-REQSRC-E2E`

Fixtures `fixtures/javascript_request_source_gold/` (mirrors `javascript_taint_gold/`: tiny
`app.js` + `capture.sh` + committed pruned `*.graphson.json`). Gate runs via
`driver.findings_for_captured_cpg` — **no DB, no JVM at gate-time**.

- **FIRES (`vulnerable/app.js`):** an `app.post` handler with `child_process.exec(req.body.cmd)`
  **and** a second sink fed from `req.query.foo` (proves non-`body` coverage) →
  `reachable_tainted_sink`.
- **SILENT (`safe/app.js`):** `req.body.cmd` is read into a local but `child_process.exec` is
  called with a constant → no flow into the dangerous arg (the **no-reach** negative; fully
  falsifiable, no sanitizer subtlety).

**Falsification (proves the gate is non-vacuous, §1.4):**
1. drop `"req"` from `REQUEST_PARAM_NAMES` → the vulnerable fixture goes **SILENT** (the seed is
   load-bearing).
2. edit the safe fixture to pass `req.body.cmd` into `exec` → it **FIRES** (the negative is a real
   no-reach, not a vacuous pass).

Registration of `G-TAINT-JS-REQSRC-E2E` into `gate_registry.yaml` is the **owner's §2 act**; the
gate is authored RED-until-built (§10). The builder does not register or touch `gate_registry.yaml`.

## 6. Regression guard

The name catalog `{req, request}` could newly seed on **existing** fixtures (e.g. a Java param or
local named `request`), flipping a SILENT case to FIRE. The full **no-DB suite must stay green**:
`.venv/bin/python -m pytest tests/ -m "not neo4j"` (currently ~342 passed). Any newly-firing prior
fixture is a regression to resolve (likely by the stricter param-anchor of §4.1), not to accept.

Stated v1 limitation (honest): name-match misses a renamed handler param (`httpReq`) and
over-matches a non-handler local named `req`. Positional handler detection is the follow-on tightening.

## 7. Live validation (value proof — not a gate)

Re-scan `OWASP/NodeGoat` with the built engine and confirm **net-new** `reachable_tainted_sink`
findings on `req.body`/`req.query` patterns (was 0). Report the count. This is a value check, not a
gate assertion — there is no ground-truth oracle for an arbitrary repo (Doc 23 §2), so it never
gates; it demonstrates the recall the fixture gate cannot.

## 8. Files touched

| File | Change |
|---|---|
| `collectors/joern_adapter.py` | `collapse_flows`: add the request-rooted fieldAccess source seed (§4.1/4.2) |
| `dispatch/catalog_data/param_sources.py` | add `REQUEST_PARAM_NAMES` (§4.3) |
| `fixtures/javascript_request_source_gold/{vulnerable,safe}/app.js` + `capture.sh` + `*.graphson.json` | new both-polarity fixtures (§5) |
| `tests/test_js_request_source_e2e.py` | the both-polarity gate (§5) |

No change to `schema/`, verdict modules, or `prune_graphson.py`.

## 9. Forward compatibility

The request-param catalog is per-framework. Flask's `request` is a module-global (a different node
shape — needs its own SPIKE), Koa uses `ctx`, Rails `params`. Each is a v-next SPIKE + a
`REQUEST_PARAM_NAMES`-style catalog entry, **not** an engine change — the fieldAccess-seed mechanism
generalizes. Spec #2 (arg→return propagation + `sanitizer_fqns` barrier) builds directly on the
self-flows this spec produces.
