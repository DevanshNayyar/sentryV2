# Param-Source Taint Implementation Plan

> **For the executing session:** This is a gate-first build. Author the RED both-polarity gate FIRST, watch it fail, then make it pass with the engine change. Never weaken the gate to pass (CLAUDE.md §1). Spike is DONE — the exact CPG shapes are in the spec §3; do not re-derive blind.

**Goal:** Make a web handler's annotated method parameter a taint source, so `sentry scan` fires on real Spring endpoints (`@RequestParam` → SQL/cmd sink).

**Architecture:** Reuse the existing `FLOWS_TO` REACHING_DEF collapse (`collectors/joern_adapter.collapse_flows`) and the `reachable_tainted_sink` verdict UNCHANGED — only add a new *source seed*: a `METHOD_PARAMETER_IN` whose AST-child `ANNOTATION` is in a new source-annotation catalog. No new verdict; avoid any schema change.

**Tech stack:** Python 3.14, Joern (javasrc frontend), the no-DB `driver.findings_for_captured_cpg` pipeline.

## Global Constraints
- Read `docs/superpowers/specs/2026-07-07-param-source-taint.md` fully first — §3 has the SPIKE-VERIFIED node/edge shapes (annotation attaches via `METHOD_PARAMETER_IN --AST--> ANNOTATION(FULL_NAME=...RequestParam)`; param reaches sink via `METHOD_PARAMETER_IN --REACHING_DEF--> IDENTIFIER --REACHING_DEF--> concat CALL`).
- **The Wall (§0):** annotation-presence + REACHING_DEF are deterministic CPG facts; the annotation list is inert data. Add NO verdict logic.
- **Schema is locked (§2):** reuse `FLOWS_TO`. Do NOT add a schema label/edge/property. If you think you need one, STOP and raise it (human §9 act).
- **Immutable gate (§1/§10):** the gate + fixtures you author must be able to go RED on a defect. Registering the gate in `gate_registry.yaml` is a human §2 act — do it deliberately, and only after both-polarity + falsification pass.
- Gates run through the venv: `.venv/bin/python -m pytest …`. Clear `__pycache__` before trusting a RED/GREEN (`find . -name __pycache__ -type d -exec rm -rf {} +`) — Python 3.14 stale-pyc trap (§5a).
- PYTHONPATH for spikes: `.:collectors:oracle:verdict:dispatch` (pytest.ini already sets it for tests).
- Joern: `$HOME/joern/joern-cli/joern-parse` + `joern-export` (NOT on PATH).

---

### Task 0: Capture the both-polarity Spring fixture (annotation-preserving)

**Files:**
- Create: `fixtures/spring_paramsource_gold/sqli_vulnerable/CarController.java`
- Create: `fixtures/spring_paramsource_gold/sqli_safe/CarController.java`
- Create: `fixtures/spring_paramsource_gold/capture.sh`
- Modify: `fixtures/docling_cpg/prune_graphson.py` (add `ANNOTATION` + its AST edge to the keep-set)

- [ ] **Step 1: Write the two tiny controllers** (SPIKE-VERIFIED to resolve + reach). Vulnerable — param flows into the SQL string:
```java
// sqli_vulnerable/CarController.java
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.jdbc.core.JdbcTemplate;

@RestController
public class CarController {
    private JdbcTemplate jdbc;
    @GetMapping("/vuln")
    public String vuln(@RequestParam String id) {
        return jdbc.queryForObject("SELECT name FROM cars WHERE id='" + id + "'", String.class);
    }
}
```
Safe — same param + sink, but the param never reaches the query (constant SQL):
```java
// sqli_safe/CarController.java  (same imports + class header)
    @GetMapping("/safe")
    public String safe(@RequestParam String id) {
        return jdbc.queryForObject("SELECT name FROM cars WHERE id=1", String.class);
    }
```

- [ ] **Step 2: Extend the prune to keep annotations.** In `fixtures/docling_cpg/prune_graphson.py`, add `METHOD_PARAMETER_IN`, `ANNOTATION` (and `ANNOTATION_PARAMETER`, `ANNOTATION_LITERAL` if the adapter needs them) to the kept labels, and keep the `AST` edge between a `METHOD_PARAMETER_IN` and its child `ANNOTATION`, plus the `REACHING_DEF` edges (a `_PARAMSRC_*` keep-set, mirroring the existing `_TAINT_*`). Verify the pruned graphson still contains an `ANNOTATION` with `FULL_NAME` ending `RequestParam` and the `METHOD_PARAMETER_IN --AST--> ANNOTATION` edge.

- [ ] **Step 3: Write `capture.sh`** (mirror `fixtures/java_tier2_gold/capture.sh`): `joern-parse --language javasrc <dir>` + `joern-export --repr=all --format=graphson` + the extended prune → committed `*.graphson.json` per dir. Run it.

- [ ] **Step 4: Sanity-check the capture** (no gate yet):
```
find . -name __pycache__ -type d -exec rm -rf {} +
PYTHONPATH=".:collectors:oracle:verdict:dispatch" .venv/bin/python -c "from dispatch import driver; print(sorted({f.finding_type for f in driver.findings_for_captured_cpg('fixtures/spring_paramsource_gold/sqli_vulnerable.graphson.json', sbom=None)}))"
```
Expected NOW: `[]` (empty — RED baseline; param-source unsupported). If it errors on a missing label, the prune dropped something the adapter needs — fix the keep-set.

- [ ] **Step 5: Commit** `git add fixtures/spring_paramsource_gold fixtures/docling_cpg/prune_graphson.py && git commit -m "param-source: capture Spring @RequestParam both-polarity gold + annotation-preserving prune"`

---

### Task 1: RED both-polarity gate (author FIRST, watch it fail)

**Files:**
- Create: `tests/test_taint_paramsource_spring_e2e.py`

- [ ] **Step 1: Write the gate** (clone `tests/test_taint_breadth_e2e.py`): parametrized `("sqli", "sqli_vulnerable", "sqli_safe")`; `_fires(fx)` = `any(f.finding_type=="reachable_tainted_sink" for f in driver.findings_for_captured_cpg(fixtures/spring_paramsource_gold/<fx>.graphson.json))`; `test_vulnerable_fires` asserts True, `test_safe_silent` asserts False; `pytest.fail` if the graphson is missing.

- [ ] **Step 2: Run it — it MUST be RED on the vulnerable side:**
```
find . -name __pycache__ -type d -exec rm -rf {} +
.venv/bin/python -m pytest tests/test_taint_paramsource_spring_e2e.py -q
```
Expected: `test_vulnerable_fires` FAILS (vuln does not fire yet), `test_safe_silent` passes. This is the gate-first RED. Do NOT proceed until you see this.

- [ ] **Step 3: Commit the RED gate** `git add tests/test_taint_paramsource_spring_e2e.py && git commit -m "param-source: RED both-polarity gate G-TAINT-PARAMSRC-SPRING-E2E (fails until engine seeds param sources)"`

---

### Task 2: Source-annotation catalog + queryForObject sink (DATA)

**Files:**
- Create: `dispatch/catalog_data/param_sources.py`
- Modify: `dispatch/catalog_data/taint.py` (aggregate the annotation set), `dispatch/catalog_data/java_taint.py` (add queryForObject sink)

- [ ] **Step 1: Source-annotation catalog:**
```python
# dispatch/catalog_data/param_sources.py — DATA: annotation FQNs that mark a handler param attacker-controlled.
SOURCE_ANNOTATIONS = frozenset({
    "org.springframework.web.bind.annotation.RequestParam",
    "org.springframework.web.bind.annotation.PathVariable",
    "org.springframework.web.bind.annotation.RequestBody",
    "org.springframework.web.bind.annotation.RequestHeader",
    "org.springframework.web.bind.annotation.CookieValue",
})
```
Aggregate it where the taint engine can read it (e.g. add `SOURCE_ANNOTATIONS` to `dispatch/catalog_data/taint.py` and expose via `taint_catalog`), mirroring how `SOURCES`/`SINKS` are surfaced. Match on the annotation `FULL_NAME`, falling back to `NAME` (`RequestParam`) when the frontend leaves the FQN short.

- [ ] **Step 2: Add the Spring sink** to `dispatch/catalog_data/java_taint.py` SINKS: `"org.springframework.jdbc.core.JdbcTemplate.queryForObject": TaintSinkSpec(dangerous_arg=1)` (the SQL string is arg 1; SPIKE-VERIFIED mfn head). Keep the existing `JdbcTemplate.query` entry.

- [ ] **Step 3: Commit** `git add dispatch/catalog_data/ && git commit -m "param-source: source-annotation catalog (Spring MVC) + JdbcTemplate.queryForObject taint sink (data)"`

---

### Task 3: Seed taint at annotated params (ENGINE — `collapse_flows`)

**Files:**
- Modify: `collectors/joern_adapter.py` (`collapse_flows` + the label/edge preservation the adapter projects)

- [ ] **Step 1: Preserve annotations through the adapter.** Ensure `collapse_flows` (and whatever `project_graphson` collapses) keeps `METHOD_PARAMETER_IN`, its AST-child `ANNOTATION`, and `REACHING_DEF` — the `_PARAMSRC_*` sets mirroring `_TAINT_*`. Unwrap nested `g:Int32`/`ARGUMENT_INDEX` with the existing `_deepint` helper.

- [ ] **Step 2: Add the param-source seed.** Where `collapse_flows` currently seeds a taint chain at a source CALL's return, ALSO seed at each `METHOD_PARAMETER_IN p` such that `p --AST--> ANNOTATION a` and `a.FULL_NAME (or a.NAME) ∈ SOURCE_ANNOTATIONS`. From `p`, follow the SAME REACHING_DEF collapse forward (operators transparent) to the reached sink CALL, and emit a `FLOWS_TO` into that sink's dangerous arg — identical to the call-source path, only the seed node differs. Provenance `inferred` (same as the existing cross-method stitch). Anchor evidence on `p.uid`; do NOT add a schema field for the source endpoint — reuse the existing FLOWS_TO shape (synthesize onto the sink CALL).

- [ ] **Step 3: Re-run the sanity probe** from Task 0 Step 4 — the vulnerable graphson should now yield `['reachable_tainted_sink']` and the safe one `[]`. If the safe fires, the collapse is following a path that doesn't exist for the constant query — check operator transparency / that you require an actual REACHING_DEF path from `p` to the sink arg.

- [ ] **Step 4: Commit** `git add collectors/joern_adapter.py && git commit -m "param-source: collapse_flows seeds taint at annotated handler parameters (engine; FLOWS_TO reused)"`

---

### Task 4: Prove GREEN + falsify (both polarities, RED-capable)

- [ ] **Step 1: Gate GREEN:**
```
find . -name __pycache__ -type d -exec rm -rf {} +
.venv/bin/python -m pytest tests/test_taint_paramsource_spring_e2e.py -q
```
Expected: `2 passed` (vuln FIRES, safe SILENT). Paste the output.

- [ ] **Step 2: Falsify (the gate must go RED on a defect).** Temporarily remove `"org.springframework.web.bind.annotation.RequestParam"` from `SOURCE_ANNOTATIONS` (via Edit — not git checkout; clear `__pycache__`), re-run: `test_vulnerable_fires` must FAIL (vuln goes SILENT — proves the FIRE is attributable to param-source support). Restore via Edit, re-run → `2 passed`. Paste both.

- [ ] **Step 3: Full no-DB regression** — `.venv/bin/python -m pytest tests/ -m "not neo4j" -q` — must stay green (no existing taint/catalog gate regressed by the collapse change). Paste the tail.

- [ ] **Step 4: Commit** the (restored) state if anything moved: `git commit -am "param-source: gate GREEN both-polarity + falsified; no-DB regression clean"`

---

### Task 5: Register the gate (HUMAN §2) + live VulnerableApp proof

- [ ] **Step 1: Register** `G-TAINT-PARAMSRC-SPRING-E2E` in `gate_registry.yaml` (selector `tests/test_taint_paramsource_spring_e2e.py`, `runs_without_db: true`, an `asserts:` paragraph, `pass_when:`). This is the deliberate human act — do it only now that both-polarity + falsification pass.

- [ ] **Step 2: Live proof** — `export JOERN_HOME=~/joern; .venv/bin/python -m dispatch.driver scan ./VulnerableApp-master` (or `./sentry scan ./VulnerableApp-master`). Confirm it now surfaces real `reachable_tainted_sink` findings where a `@RequestParam`/`@PathVariable` reaches a catalogued sink — the payoff. Record which endpoints fired (and note any still-silent ones = sink FQNs not yet catalogued, a follow-on data task).

- [ ] **Step 3: Commit + record** `git add gate_registry.yaml && git commit -m "param-source: register G-TAINT-PARAMSRC-SPRING-E2E (human §2); live VulnerableApp Spring endpoints now FIRE"`. Update `BUILD_STATE/PARAMSRC_RESUME.md` + memory with results.

---

## Breadth (after Spring is green + approved — narrow-first §9)
Reuse the SAME engine seed; add per-framework source annotations as DATA (no engine change): JAX-RS `@QueryParam`/`@PathParam`/`@FormParam`; ASP.NET `[FromQuery]`/`[FromRoute]`/`[FromBody]`; and the non-annotation frameworks (Flask/Express/Django/Rails) where the handler's first positional param or a request object is the source — each its own both-polarity gate. Do NOT batch; one framework, both polarities, human-registered gate, then the next.
