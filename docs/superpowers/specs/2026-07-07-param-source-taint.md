# Param-Source Taint — Spec (2026-07-07)

**One line:** Teach the taint engine that a web handler's **method parameter** is attacker-controlled input, so real framework endpoints (Spring `@RequestParam`/`@PathVariable`/`@RequestBody`, etc.) flow to sinks and FIRE — closing the single biggest coverage gap.

## 1. The gap (why VulnerableApp is mostly silent today)
A taint SOURCE today must be a **call** (`getParameter`, `request.get`, `Map.get`, `Console.ReadLine`). Modern frameworks deliver user input as a **method parameter**, not a call:
```java
@GetMapping("/vuln")
String vuln(@RequestParam String id) {        // <- input arrives HERE, as a parameter
    return jdbc.queryForObject("SELECT name FROM cars WHERE id='" + id + "'", String.class);  // sink
}
```
There is no source *call* to anchor on, so the whole flow stays SILENT. This is the param-source gap CLAUDE.md §10 flags as out-of-scope for catalog-data — it is a real **engine increment** (§9), not a data unit. This is how CodeQL, Semgrep Pro, and Joern itself model web sources (a handler parameter, annotation-gated).

## 2. Approach (annotation-driven parameter source)
Treat a `METHOD_PARAMETER_IN` node as a taint **source** when it carries a catalogued source annotation (`@RequestParam`, `@PathVariable`, `@RequestBody`, `@RequestHeader`, `@CookieValue`, JAX-RS `@QueryParam`/`@PathParam`, …). Then the **existing** `FLOWS_TO` machinery propagates from that parameter to the sink's dangerous argument — same REACHING_DEF collapse, just **seeded at the parameter instead of a source-call return**. No new verdict, no LLM judgment (annotation presence + REACHING_DEF are deterministic CPG facts → Wall-legal).

## 3. Spike findings — VERIFIED against a real javasrc2cpg capture (do NOT re-derive)
Tiny standalone `CarController.java` (vuln `@RequestParam id` → `queryForObject("..."+id)`; safe → constant query), `joern-parse --language javasrc` + `joern-export --repr=all`:

- **Annotation survives and attaches to the param via AST:**
  `METHOD_PARAMETER_IN(name="id", code="@RequestParam String id") --AST--> ANNOTATION(name="RequestParam", FULL_NAME="org.springframework.web.bind.annotation.RequestParam")`.
  So a param-source = a `METHOD_PARAMETER_IN` with an AST-child `ANNOTATION` whose `FULL_NAME`/`NAME` is in the source-annotation catalog.
- **The param reaches the sink via REACHING_DEF** (the taint path already exists):
  `METHOD_PARAMETER_IN('id') --REACHING_DEF--> IDENTIFIER('id') --REACHING_DEF--> CALL('"SELECT..." + id')` (the `<operator>.addition` concat, which is arg 1 of `queryForObject`). Operators are transparent in the collapse (existing behavior).
- **Sink fqn:** `org.springframework.jdbc.core.JdbcTemplate.queryForObject` (mfn head; javasrc resolves from imports alone). NOTE: taint catalog has `JdbcTemplate.query` but NOT `queryForObject` → builder adds it (data).
- **Both-polarity discriminates on FLOW:** vuln's `id` reaches the query-string arg; safe's `id` does NOT (constant `"...id=1"`), so no REACHING_DEF from `id` to the sink arg → SILENT. (Same shape as every taint gate: sink present in both, only the source→sink flow differs.)
- **RED baseline confirmed:** `driver.findings_for_captured_cpg` on this capture returns **NONE** today (param-source unsupported + queryForObject uncatalogued).
- **Prune caveat:** the default `fixtures/docling_cpg/prune_graphson.py` projects `ANNOTATION` away. The fixture capture MUST keep `ANNOTATION` (+ the param→annotation `AST` edge) — extend the prune's keep-set (a `_PARAMSRC_*` set) exactly as the taint capability added `_TAINT_*`.

## 4. The change (3 pieces, narrow-first Spring)
1. **Source-annotation catalog** (`dispatch/catalog_data/param_sources.py`, DATA): a frozenset of source-annotation FQNs/names — start with the Spring MVC set above. Aggregated like sinks/sources.
2. **`collectors/joern_adapter.collapse_flows` (ENGINE):** additionally seed a taint chain at every `METHOD_PARAMETER_IN` that has an AST-child `ANNOTATION` in the source catalog; follow the existing REACHING_DEF collapse to emit a `FLOWS_TO` into the reached sink's dangerous arg. Keep operators transparent (existing). Preserve `ANNOTATION` + the param→annotation AST edge through the adapter/prune (`_PARAMSRC_*`), and re-capture the fixture.
3. **Sink catalog top-up (DATA):** add `org.springframework.jdbc.core.JdbcTemplate.queryForObject` to the Java taint sinks (dangerous_arg=1) so the Spring gold fires end-to-end.

## 5. Schema
Reuses the existing `FLOWS_TO` edge (schema `2.0.0-draft.6`, INV-FLOWS-TO). If the source endpoint of a `FLOWS_TO` must be represented (param vs call), prefer synthesizing the flow onto the existing sink CALL and anchoring evidence on the param `uid` — **avoid a schema change if at all possible** (§2 is locked). If a new property is genuinely required, follow the Doc 1 §9 extension procedure (schema.json + identity + provenance + invariant + bump) — a human act, not the builder's.

## 6. Both-polarity gate (the deliverable)
`G-TAINT-PARAMSRC-SPRING-E2E` over `fixtures/spring_paramsource_gold/{sqli_vulnerable,sqli_safe}/` (the §3 controller split): VULN FIRES `reachable_tainted_sink` (param → queryForObject), SAFE stays SILENT. Falsify: drop `@RequestParam` from the source-annotation catalog → vuln goes SILENT (RED for the right reason — proves the FIRE is attributable to param-source support, not a pre-existing call-source).

## 7. Discipline
- Engine increment (§9) → **human-registered** gate (§2), narrow-first **Spring** (VulnerableApp is Spring) before breadth.
- Wall holds: annotation-presence + REACHING_DEF are deterministic; the source-annotation list is inert data. No verdict logic added.
- Reuses the approved route-detection thesis (a handler's params are attacker-facing) but does NOT depend on route-detection handoff — the annotation on the param is self-contained.
- **Live proof:** after green, `sentry scan ./VulnerableApp-master` should surface real SQLi/cmdi where a `@RequestParam`/`@PathVariable` reaches a catalogued sink — the payoff.

## 8. Forward compat (v3/v4)
A param-source is the natural seam for runtime (v3) request-taint and active-trace (v4): the same annotated parameter is where a live request enters. Note the `@annotation → source` mapping as the static/runtime join point (Doc 18).
