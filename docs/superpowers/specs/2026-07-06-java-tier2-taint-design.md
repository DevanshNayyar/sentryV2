# Java Tier-2 Taint Detection — Design Spec

**Date:** 2026-07-06 · **Track:** Java detection (Tier 2) · **Branch:** `control-plane`
**Status:** APPROVED + BUILT + owner-APPROVED (design + §9 `FLOWS_TO` edge approved 2026-07-06; full Tier-2 build incl. §11 interproc stitch owner-approved 2026-07-06) · supersedes the "Tier 2 TBD" stub in `BUILD_STATE/JAVA_TRACK_RESUME.md`.
**Predecessor:** `docs/superpowers/specs/2026-07-05-java-tier1-detection-design.md` (Tier 1 BUILT + APPROVED).

---

## 1. Problem

`sentry scan ./VulnerableApp-master` now surfaces Tier-1 sinks (weak-crypto, XXE, insecure-deser) — all **arg/sibling-decidable** over today's engine. The remaining VulnerableApp classes are **taint-required**: SQLi, LDAP injection, path traversal, open redirect, command injection, XSS. Each is dangerous **only when attacker-controlled data reaches the sink**. The engine today does reachability + arg-safety, **not dataflow** — the captured CPG carries no source→sink flow, so these classes are invisible.

## 2. What is being added (one-line summary)

A **source→sink taint capability**: a new `FLOWS_TO` dataflow edge captured from Joern's data-dependence graph, a new `reachable_tainted_sink` verdict that conjoins a *flow path* with the existing *reachability* spine, and a taint catalog of six vuln-class signatures — proven narrow-first on **SQLi**, then extended to the other five as signature configs, each with its own both-polarity gate.

## 3. The Wall (CLAUDE.md §0) — how taint stays legal

- The **adapter records facts** below the Wall: a `FLOWS_TO` edge is a normalized restatement of Joern's `REACHING_DEF` (data-dependence) fact — deterministic relabel, never interpretation (Doc 1 L2).
- The **verdict reads the graph** above the Wall: FIRE/SILENT is the output of a deterministic graph read (`source -[:FLOWS_TO*]-> sink`, conjoined with exposed-entry reachability, minus any sanitizer on the path). No prose reasoning toward a verdict.
- The **danger discriminator is a graph fact** (arg-position / sanitizer presence), exactly as `yaml.load(Loader=...)` arg-sensitivity is — never a judgement call.
- `narrator_role` has zero write privilege on any verdict store; nothing here changes that.

## 4. §9 schema extension — `FLOWS_TO` (APPROVED)

Added to `schema/schema.json` `relationships`, `schema_version` bumped `2.0.0-draft.5` → `2.0.0-draft.6`, matching `validation_invariants` entry added, this design §4 cited as the authorizing section.

```
FLOWS_TO
  database: system
  from: CpgCall   to: CpgCall
  description: "Data-dependence flow — the value produced by the source call reaches
                argument `arg_index` of the target call. Backbone of taint; the v4
                traversal-condition seam (Doc 18). A CALL→CALL collapse of Joern's
                REACHING_DEF DDG (intermediate IDENTIFIER/LITERAL/assignment nodes bypassed)."
  required_properties: { scan_id: STRING, provenance: STRING }
  optional_properties: { arg_index: INTEGER }   # which argument of `to` the flow enters
  provenance_allowed: [ proven, inferred ]
     proven   — intraprocedural, projected directly from Joern DDG REACHING_DEF within one method.
     inferred — interprocedural stitch through RESOLVES_TO (argument→parameter / return→call-result).
  required_for_flagship: false
  crosses_wall: false
```

**Spike finding (2026-07-06, `capture` on tiny SQLi vuln+safe — recorded for honesty §8):** taint
reaches the `JdbcTemplate.query` call in BOTH the vulnerable (string-concat) and the safe
(parameterized) fixture — in the safe case the tainted value flows into the bound-params array
(arg index 2), not the SQL string (arg index 1). A source-reaches-sink verdict therefore fires on
both → useless. The discriminator is **arg-position sensitivity** (parallel to `yaml.load`): the
sink is dangerous iff taint reaches its *injection* argument index (query string = **arg 1** for
`JdbcTemplate.query`; arg 0 is the instance receiver). Hence `FLOWS_TO.arg_index` and the taint
catalog's per-sink `dangerous_arg`. This refines — does not change — the approved edge; it was the
qualitative "query-STRING arg vs bound-param slot" discriminator in §6 made concrete.

**Provenance derivation rule (Doc 2 §2.5 analogue, fixed — not a judgement):** a `FLOWS_TO` edge is `proven` iff both endpoints lie in the same enclosing method and the edge is a direct projection of a Joern `REACHING_DEF` path; it is `inferred` iff the flow was stitched across a method boundary via `RESOLVES_TO` (argument-to-parameter or return-to-result mapping). This mirrors the STRICT/PROVISIONAL provenance floor the reachability engine already enforces.

**Invariant (INV-FLOWS-TO):** every `FLOWS_TO` edge carries `scan_id` == the scan and `provenance` ∈ {proven, inferred}; its endpoints are both `CpgCall` nodes in the same `scan_id`. `check_invariants` must be able to go RED if a `FLOWS_TO` violates this.

## 5. Architecture & data flow

```
joern --repr=all  (already emits AST+CFG+PDG; PDG ⊇ DDG/REACHING_DEF)
        │
        ▼
JoernCpgAdapter.normalize   ── keeps REACHING_DEF, projects onto CpgCall→CpgCall as FLOWS_TO
        │                       (proven intraproc) + interproc stitch via RESOLVES_TO (inferred)
        ▼
correlate → GraphHandle      ── FLOWS_TO edges now in the scan graph alongside CONTAINS_CALL/RESOLVES_TO
        │
        ▼
driver graph-extractors      ── _flow_records / _source_records / _taint_sink_records / _sanitizer_records
        │                       + existing _reachable_methods
        ▼
reachable_tainted_sink.decide(flows, sources, sinks, reachable_methods, sanitizers)
        │                       FIRES iff  source -FLOWS_TO*-> sink  AND  sink's method reachable
        ▼                       AND no sanitizer on the flow path
      Finding (finding_type="reachable_tainted_sink", provenance capped by weakest flow edge)
```

**Two required axes (both-polarity, §1.4):**
1. **flow-exists** — a tainted source reaches the dangerous arg of the sink. Break the flow (parameterized query / sanitizer / no source) → SILENT even if reachable.
2. **reachability** — the sink's enclosing method is reachable from an exposed entry. Same flow in an unreachable method → SILENT.

Either axis alone must not fire — each is falsified in the gate.

## 6. Components / units (build order)

| # | Unit | Deliverable | Gate (both-polarity, human-registered) |
|---|------|-------------|------|
| 0 | `taint.schema-edge` | `FLOWS_TO` in schema.json + `schema_version` bump + INV-FLOWS-TO invariant | schema-conformance suite green; `G-TAINT-SCHEMA` invariant RED on a malformed FLOWS_TO |
| 1 | `taint.adapter-flows` | `collectors/joern_adapter.py`: keep `REACHING_DEF`, project→`FLOWS_TO` (proven intraproc) + interproc stitch via RESOLVES_TO (inferred). Update `prune_graphson.py` keep-list so DDG survives pruning. | `G-TAINT-ADAPTER`: captured CPG of a known flow yields the expected FLOWS_TO edges (proven where intraproc); a no-flow capture yields none |
| 2 | `taint.verdict` | `verdict/reachable_tainted_sink.py`: pure `decide(flows, sources, sinks, reachable_methods, sanitizers)` + `COMPOSITE_READ_STRICT`/`_PROVISIONAL` Cypher walking `source -[:FLOWS_TO*]-> sink` ∧ reachability. Register in `verdict/registry.py`. | `G-TAINT-VERDICT`: synthetic-graph both-polarity — flow+reachable FIRES; broken-flow SILENT; unreachable SILENT. §1.4: dropping either conjunct flips a polarity RED |
| 3 | `taint.catalog-sqli` | **reference class.** `dispatch/taint_catalog.py`: source `java.util.Map.get`, sink `org.springframework.jdbc.core.JdbcTemplate.query`, dangerous-arg = the query-STRING position; safe = value reaches a bound-param slot or a sanitizer breaks the flow. Reuses Unit-0 fqn-candidate matching from Tier 1. Driver binding `_run_reachable_tainted_sink` + `_VERDICT_BINDINGS` entry. | `G-TAINT-SQLI-E2E`: committed captured CPG — vuln (string-concat query) FIRES / safe (parameterized) SILENT |
| 4 | `taint.breadth` | Five more `taint_catalog` entries, no engine change: **LDAP** (`DirContext.search`), **path-traversal** (`Paths.get`/`Path.resolve`), **open-redirect** (redirect/`sendRedirect`), **cmd-injection** (`Runtime.exec`/`ProcessBuilder`), **XSS** (response-write / `getWriter().print`). Source is the HTTP-param family (`Map.get`, `request.getParameter`). | one captured-CPG both-polarity gate **each**: `G-TAINT-LDAP-E2E`, `G-TAINT-PATH-E2E`, `G-TAINT-REDIRECT-E2E`, `G-TAINT-CMDI-E2E`, `G-TAINT-XSS-E2E` |
| 5 | `taint.wire` | Bind the verdict into the `driver` front door so every `sentry scan` runs it; live VulnerableApp scan proof; `check_invariants` clean incl. INV-FLOWS-TO. | live scan surfaces the taint findings; full no-DB suite green; `G-TAINT-INTEGRATION` (front-door drives the taint verdict) |

**Integration is a first-class requirement (owner: "make sure all units are able to integrate"):** units 0–4 are inert until unit 5 wires the verdict into `run_verdicts`. Unit 5's gate proves the whole chain end-to-end through the *same* production path (`project_graphson → normalize → correlate → run_verdicts`) the live scan uses, mirroring `tests/test_java_tier1_e2e.py`. No unit is "done" in isolation; the integration gate is the acceptance for the track.

## 7. Fixtures

Mirror `fixtures/java_tier1_gold/`: tiny standalone Java sources (vuln + safe per class) → `capture.sh` (`joern-parse --language javasrc` + `joern-export --repr=all --format=graphson`) → a **taint-aware** prune (extends `fixtures/docling_cpg/prune_graphson.py` keep-list to retain `REACHING_DEF` + the identifier/param nodes the stitch needs) → committed `*.graphson.json`. Under `fixtures/java_tier2_gold/`. Each class: `<class>_vulnerable` FIRES, `<class>_safe` SILENT.

`javasrc2cpg` resolves `method_full_name` from imports alone, so standalone files suffice (proven in Tier 1). Sanitizer/parameterization for the safe fixtures uses real API shapes (e.g. `NamedParameterJdbcTemplate` bound params for SQLi-safe).

## 8. Discipline (non-negotiable)

- Every unit both-polarity green + §1.4 falsified (each discriminator proven load-bearing) before it counts.
- Gates **human-registered** (§2); `tests/`, `fixtures/`, `gate_registry.yaml`, `schema/` are protected paths — a builder agent that touches them escalates.
- A gate must go RED when the unit's own code is sabotaged (Doc 12) — verified per unit.
- On RED: fix code, re-run the *identical* gate, repeat. Never weaken a fixture or move the goalpost.
- Fixture captures never read VulnerableApp's `ExpectedIssue`/benchmark answer key — that comparison is owner-side, after the fact.

## 9. Forward compatibility (Doc 18)

`FLOWS_TO` is the v4 traversal-condition seam: v4 attaches per-edge conditions to it (when does the flow actually carry attacker data at runtime). The `proven`/`inferred` split already models static confidence; v3 `runtime` provenance slots in additively (the schema enum and the STRICT/PROVISIONAL forms grow without breaking).

## 10. Out of scope (YAGNI)

- Full context/field-sensitive taint (v3+). Intraproc-proven + interproc-inferred stitch is the v2 precision floor; higher precision is a later track.
- Sanitizer *correctness* proofs — we detect a sanitizer's *presence on the path* as a safety fact (like the XXE sibling predicate), not that it is cryptographically sufficient.
- New languages — Java only, narrow-first (§9).

---

## 11. Interprocedural stitch (increment, 2026-07-06)

The v2 taint capability shipped **intraprocedural-proven only**: on the live VulnerableApp scan only SQLi fired; the other five classes flow controller→service (source and sink in different methods). This increment adds the **cross-method `inferred` stitch** the approved `FLOWS_TO` edge already declares (`provenance: inferred`, spec §4) — **no schema change**.

**Spike (2026-07-06, real 2-method javasrc captures — recorded for §8):** for a caller `handle` that computes a tainted value and passes it to a callee `run` whose body reaches the sink, Joern's `REACHING_DEF` stops at the call boundary (the caller's DDG ends at the call's arguments; the callee has its own DDG rooted at its `METHOD_PARAMETER_IN`). The boundary is bridged deterministically: the resolved callee is the `CALL`→`METHOD` edge (the same edge the adapter maps to `RESOLVES_TO`), and the callee's parameters are its `METHOD -[:AST]-> METHOD_PARAMETER_IN` children indexed by `INDEX`. Verified: with the stitch, `Map.get → JdbcTemplate.query` is recovered across the boundary and correctly marked `inferred` (vuln → arg 1 FIRE; safe/parameterized → arg 2 SILENT — the same arg-position discriminator holds across the boundary).

**Stitch rule (fixed, no judgement):** in `collapse_flows`, when a flow reaches argument index `i` of a real call `C` that resolves to a first-party callee `M` (present in the CPG with parameters), continue the walk from `M`'s `METHOD_PARAMETER_IN` at index `i`. Any flow whose path used ≥1 such boundary crossing is emitted `inferred`; a wholly intraprocedural flow stays `proven` (Doc 2 §2.5 analogue, matching the STRICT/PROVISIONAL floor). The return direction (`METHOD_RETURN` → call result) is a later increment (YAGNI: the live sinks take the tainted value as an argument, not a return).

**Build deltas:**
- `collectors/joern_adapter.collapse_flows` — add the stitch (caller arg `i` → callee param `i`, keyed by `(call, index)`) and return per-flow provenance; `normalize` stamps `FLOWS_TO.provenance` from it (was hard-coded `proven`).
- `fixtures/docling_cpg/prune_graphson.py` — keep the `AST` edges whose endpoints are `(METHOD, METHOD_PARAMETER_IN)` (the callee param linkage) in addition to the existing DDG keep-set. Re-capture all `java_tier2_gold` fixtures.
- New both-polarity fixture `interproc_*` (caller→callee SQLi: vuln concatenates, safe parameterizes) + gate `G-TAINT-INTERPROC-E2E`.
- Verdict unchanged — it fires on flow existence; `inferred` cross-method flows fire the provisional form (confidence already capped `provisional`).

**Acceptance:** the interproc gate is both-polarity green; the live VulnerableApp scan surfaces additional `reachable_tainted_sink` classes beyond SQLi (controller→service flows now connect). `check_invariants` clean (a cross-method `FLOWS_TO` is `inferred`, which `INV-FLOWS-TO` permits).
