# Param-Source Taint — RESUME (start here)

**Status: BUILT + both-polarity GREEN + falsified + regression-clean (2026-07-07). AWAITING HUMAN
GATE REGISTRATION + APPROVAL (§2).** The engine increment is done and committed on branch
`catalog-breadth-fleet`; the gate is NOT yet registered in `gate_registry.yaml` (deliberate human
act, per §2/§10). Nothing else to build for Spring — approve, register, then move to breadth.

## What shipped (commits on catalog-breadth-fleet, atop 5260b06)
1. `c2ec5c8` — fixtures/spring_paramsource_gold/{sqli_vulnerable,sqli_safe} + capture.sh +
   `_PARAMSRC_NODE_LABELS` keep-set so the prune retains ANNOTATION + the METHOD_PARAMETER_IN
   --AST--> ANNOTATION edge. RED baseline: both captures returned [].
2. `6be7682` — RED both-polarity gate `tests/test_taint_paramsource_spring_e2e.py`
   (G-TAINT-PARAMSRC-SPRING-E2E): vuln FAILS, safe passes — gate-first RED captured.
3. `22c89bc` — DATA: `dispatch/catalog_data/param_sources.py` (SOURCE_ANNOTATIONS Spring MVC family
   + derived short-NAME fallback), `JdbcTemplate.queryForObject` taint sink (dangerous_arg=1),
   re-export via taint_catalog.
4. `199d7b5` — ENGINE: `collapse_flows` seeds taint at each METHOD_PARAMETER_IN whose AST-child
   ANNOTATION is catalogued; runs the SAME REACHING_DEF collapse + interproc stitch from the param
   and marks each reached sink with a **self-flow** (FLOWS_TO src==dst at the entered arg) — the
   source is anchored on the sink CALL (spec §5), no schema change (FLOWS_TO stays CpgCall->CpgCall,
   locked). `driver._taint_source_records` reads a self-flow's node as a taint source, so the
   EXISTING `reachable_tainted_sink` verdict fires UNCHANGED.

## Gate results (all pasted in the build session; re-runnable no-DB)
- **Both-polarity GREEN:** `.venv/bin/python -m pytest tests/test_taint_paramsource_spring_e2e.py -q`
  → `2 passed` (vuln @RequestParam→queryForObject FIRES reachable_tainted_sink; safe constant-query
  SILENT).
- **Falsified (RED-capable):** drop `RequestParam` from `SOURCE_ANNOTATIONS` (Edit) → vuln goes
  SILENT (`1 failed`); restore → `2 passed`. The annotation gate is load-bearing.
- **Full no-DB regression:** `pytest tests/ -m "not neo4j" -q` → **339 passed, 2 skipped** (no
  existing taint/catalog gate regressed by the collapse/driver change).

## Live proof — VulnerableApp-master (honest A/B; the payoff is PARTIAL)
`JOERN_HOME=~/joern/joern-cli ./sentry scan ./VulnerableApp-master` (16s, nodes=14558):
- **param-source is LIVE and broad: 241 param-source self-flows** (FLOWS_TO src==dst) across the
  app's Spring handlers (LDAP/cmdi/redirect/IDOR/XSS/path/SQLi/fileupload/…) — the annotated params
  ARE now recognized taint sources (edges 19188 with param-source ON vs 18947 OFF = exactly +241).
- **But ZERO net-new `reachable_tainted_sink` findings.** A/B (SOURCE_ANNOTATIONS full vs emptied):
  the reachable_tainted_sink evidence is BYTE-IDENTICAL (8 tuples, the Blind/Error/Union SQLi
  `applicationJdbcTemplate.query` in getCarInformation/doesCarInformationExists) both ways — those
  fire via the pre-existing `Map.get` (`queryParams.get`) CALL-source, not the param-source.
- **Why:** the 241 param-tainted calls are wrapper/helper calls (`searchEntries`, `getUrl`,
  `this.searchUsers`, `getURLRedirectionResponseEntity`, …) whose FQNs are NOT in the taint SINK
  catalog, OR reach a catalogued sink only at a SAFE arg (e.g. `jdbcTemplate.query(SQL, new
  Object[]{id})` — the tainted flow lands on arg 2, the parameterized bound-params slot, not the
  arg-1 SQL string). This is exactly the **follow-on flagged in CLAUDE.md §10**: the app's real
  injection sinks need catalog FQNs + deeper interproc stitch through the wrapper layers.

## NEXT (after human registers G-TAINT-PARAMSRC-SPRING-E2E + approves)
1. **Sink-FQN coverage for VulnerableApp's real patterns** (the other half of the payoff): catalog
   the app's actual injection-sink FQNs (LdapTemplate/DirContext wrappers, its redirect/XSS/path
   sinks) so the 241 live param-sources reach a catalogued sink → net-new findings. Data + possibly
   interproc-depth work; its own both-polarity gate.
2. **Breadth (narrow-first §9):** per-framework source annotations as DATA, one at a time, each its
   own both-polarity human-registered gate — JAX-RS (@QueryParam/@PathParam/@FormParam), ASP.NET
   ([FromQuery]/[FromRoute]/[FromBody]); then non-annotation frameworks (Flask/Express/Django/Rails
   first-positional-param / request object). No engine change — reuse the param-source seed.

## Registration snippet (HUMAN applies — do NOT auto-register)
Prepared verbatim in the build session; append to `gate_registry.yaml` under the G-TAINT block:
```yaml
  - id: G-TAINT-PARAMSRC-SPRING-E2E
    selector: 'tests/test_taint_paramsource_spring_e2e.py'
    runs_without_db: true
    covers: []
    asserts: >
      Param-source taint captured-CPG both-polarity (spec/plan 2026-07-07) — closes the #1 coverage
      gap: a taint SOURCE was previously required to be a *call*, so a framework endpoint delivering
      user input as an annotated METHOD PARAMETER (Spring @RequestParam) stayed SILENT. Over
      committed javasrc2cpg exports (fixtures/spring_paramsource_gold/, capture.sh prerequisite)
      driven through the production project_graphson -> JoernCpgAdapter.normalize -> correlate ->
      run_verdicts path: the VULNERABLE export (vuln(@RequestParam String id) ->
      jdbc.queryForObject("... '" + id + "'")) FIRES reachable_tainted_sink; the SAFE export (same
      annotated param + sink, constant query the param never reaches) stays SILENT. The engine seeds
      the SAME FLOWS_TO REACHING_DEF collapse at the annotated parameter and anchors the source on
      the sink CALL as a self-flow (no new verdict, no schema change; FLOWS_TO stays
      CpgCall->CpgCall). Falsify: drop @RequestParam from
      dispatch/catalog_data/param_sources.SOURCE_ANNOTATIONS -> vulnerable goes SILENT. Fail-closed
      (pytest.fail) until capture.sh has produced the fixtures.
    pass_when: "pytest exit 0 (vulnerable @RequestParam FIRES, safe SILENT; fail-closed without captures)"
```

## Discipline reminders (unchanged)
Schema locked — FLOWS_TO reused (CpgCall->CpgCall; a param can't be an endpoint → self-flow anchor).
Verdict UNCHANGED. Registering the gate is a human §2 act (NOT the builder's). Clear `__pycache__`
before trusting RED/GREEN. Related memory: [[param-source-taint-track]], [[java-tier2-taint-built]],
[[catalog-breadth-fleet-build]].
