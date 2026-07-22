# Unit: spine.verdict-xservice

**Track:** spine · **Gate:** `G-GRAPH-XSERVICE-REACH` (selector `tests/test_xservice_reach.py`, `runs_without_db: true`)
**Task:** cross-service reachability verdict query + weakest-edge cap across `CALLS_ENDPOINT` (INV-XSERVICE-CAP)
**Depends on:** spine.correlate (green) · **Role:** BUILDER

---

## Build log (2026-07-02)

### What I built
`verdict/xservice_reachable_vulnerable_dependency.py` — the cross-service twin of the
flagship `reachable_vulnerable_dependency`. It is the DECIDER above the Wall (CLAUDE.md
§0): FIRE/SILENT is the deterministic output of a reachability walk over EMITTED facts,
and confidence/provenance are fixed functions of edge provenance — no model judgement.

The immutable contract the gate pins (`tests/test_xservice_reach.py`, the
spine.verdict-xservice section):

```
decide(edges, sink_module, sink_function, vulnerable=True) -> XVerdictResult
  .fired (bool) · .confidence ('strict'|'provisional'|None) · .provenance · .sink_fqn
```

Behaviour, exactly as gated:
- **FIRE** — reachable ACROSS a service boundary ∧ vulnerable ⇒ `fired=True`, and
  `confidence` is capped to `provisional` (never `strict`).
- **SILENT** — channel mismatch (no `CALLS_ENDPOINT`, boundary uncrossable) ⇒ not fired.
- **SILENT** — reachable but NOT vulnerable ⇒ not fired (the REACHABLE ∧ VULNERABLE
  conjunction, mirroring `verdict/reachable_vulnerable_dependency.py`).

**Design decisions (defensible, senior):**
1. **A reaching path must actually CROSS the boundary** (`_cross_service_paths` records a
   path only when a `CpgCall -CALLS_ENDPOINT-> Endpoint -ROUTES_TO-> CpgMethod` hop is on
   it). This is what makes it the *cross-service* verdict — a purely same-service path is
   `reachable_vulnerable_dependency`'s job — and it makes INV-XSERVICE-CAP **structural,
   not coincidental**: because crossing requires the always-`inferred` `CALLS_ENDPOINT`
   (`collectors/correlate.CALLS_ENDPOINT_PROVENANCE`), the weakest edge on any recorded
   path is ≤ `inferred`, so `confidence` can never be `strict`.
2. **The cap is reused, never re-derived** (CLAUDE.md §6): `decide` calls
   `rvd._min_provenance` + `rvd._STRENGTH` and applies the identical
   `strict iff weakest == 'proven'` rule from the flagship. "best path = the one whose
   weakest edge is strongest" is copied from `reachable_vulnerable_dependency.decide`.
3. **Vulnerability enters as a computed boolean.** The reference-side CPE/purl join is the
   flagship's established, gated job (`purl_match` / `reachable_vulnerable_dependency` /
   `G-GRAPH-PURL-MATCH`); this unit does not re-derive a join it does not own.
4. **The Wall write-side** (`materialize`) writes the ONE `Finding` into `sentry-system`
   as `verdict_role` (INTERFACES I5), a near-verbatim mirror of
   `reachable_vulnerable_dependency.materialize` (which `G-GRAPH-REACH` certifies),
   differing only in `finding_type` / `verdict_query_version`. It reuses that module's
   `WRITE_FINDING` template and `framework.synthesize_uid` (Doc 2 §5.3, never random).

The walk is a simple-path DFS (a method is not revisited within one path) so it
terminates on cyclic call graphs; it steps through the correlator's `CALLS_ENDPOINT ->
ROUTES_TO` with no new traversal logic (Doc 21 §7).

### Files touched
- **Added:** `verdict/xservice_reachable_vulnerable_dependency.py` (the only deliverable).
- **Not touched:** `tests/`, `gate_registry.yaml`, `fixtures/`, `schema/` — none needed a
  change; no schema §9 extension required (the module writes only the existing `Finding`
  shape via the existing `WRITE_FINDING`). Builder protected-path rules respected.

### Both-polarity fixture (CLAUDE.md §1.4)
The gate drives the REAL two-service fixture `collectors/correlate_fixture.build_correlated`
(web → billing), which varies exactly ONE input — the channel web's outbound call recovers:
- **FIRE (known-bad):** web recovers `POST /charge` == billing's endpoint channel ⇒ the
  correlator draws exactly one `inferred` `CALLS_ENDPOINT` ⇒ the walk crosses into
  `billing.app.charge` and reaches the `yaml.load` sink (`yaml.py:<module>.load`).
  `decide(..., vulnerable=True)` ⇒ `fired=True`, `confidence='provisional'` (weakest edge
  on the path is the `inferred` `CALLS_ENDPOINT`; path provenances are
  `[declared, proven, inferred, proven, proven, inferred]`).
- **SILENT (known-safe):** web recovers `POST /refund`, matches nothing ⇒ ZERO
  `CALLS_ENDPOINT` ⇒ the boundary can't be crossed ⇒ sink unreachable ⇒ not fired.
- **Third negative (conjunction):** FIRE edges but `vulnerable=False` ⇒ not fired.

A positive-only pass is impossible: a matcher that always links fails SILENT; one that
never links fails FIRE; a query that ignored the cap fails the provisional assertion; one
that ignored vulnerability fails the not-vulnerable case.

### Falsifiability check (CLAUDE.md §10 — the gate must go RED on a defect in the code it certifies)
I sabotaged my own module three ways and confirmed the gate turns RED each time (then
reverted):
1. force `confidence = 'strict'` (ignore the cap) → RED: `test_xverdict_fires_across_services_and_caps_provisional` (`- provisional / + strict`).
2. `fired = reachable` (ignore vulnerability) → RED: `test_xverdict_silent_when_not_vulnerable`.
3. force a reaching path when none exists (ignore reachability) → RED:
   `test_xverdict_silent_on_channel_mismatch` + `test_xverdict_both_polarities_required`.

So the gate is not a false green — it certifies this module's actual behaviour.

### Honesty note — what is NOT proven by this session's runnable gate
`decide` is the **in-memory shadow** of the deterministic verdict query (the same pattern
`collectors/correlate_fixture` uses) and is what the no-db `G-GRAPH-XSERVICE-REACH`
certifies both polarities of. The **in-graph** FIRE/SILENT proof over a POPULATED graph
(a Cypher walk of the same boundary crossing) is the `@pytest.mark.neo4j` twin
`test_xservice_reach_graph_walk_crosses_boundary`, which **SKIPS** until the polyglot
multi-service fixture writes `CALLS_ENDPOINT`+`ROUTES_TO` — deferred to
**spine.template-fixture** per `gate_registry.yaml` (G-GRAPH-XSERVICE-REACH) and the
test's own skip message. `materialize` (the Finding write) is likewise a mirror not
exercised by this no-db gate; its in-graph exercise lands with that fixture. I did not run
Neo4j this session, so I make no claim about the in-graph path beyond "it SKIPS cleanly."

---

## PASTED GATE OUTPUT — `G-GRAPH-XSERVICE-REACH` (this session, harness venv)

### Before build — RED (gate-first; module absent)
```
$ .venv/bin/python -m pytest tests/test_xservice_reach.py -m "not neo4j" -q
...
E   ModuleNotFoundError: No module named 'xservice_reachable_vulnerable_dependency'
=========================== short test summary info ============================
FAILED tests/test_xservice_reach.py::test_xverdict_fires_across_services_and_caps_provisional
FAILED tests/test_xservice_reach.py::test_xverdict_silent_on_channel_mismatch
FAILED tests/test_xservice_reach.py::test_xverdict_silent_when_not_vulnerable
FAILED tests/test_xservice_reach.py::test_xverdict_both_polarities_required
4 failed, 11 passed, 1 deselected in 0.03s
```

### After build — GREEN
```
$ .venv/bin/python -m pytest tests/test_xservice_reach.py -m "not neo4j" -v
============================= test session starts ==============================
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0
rootdir: /Users/krishkuchroo/Documents/sentryV2
configfile: pytest.ini
collected 16 items / 1 deselected / 15 selected

tests/test_xservice_reach.py::test_fire_reaches_sink_across_services PASSED [  6%]
tests/test_xservice_reach.py::test_silent_stays_silent_on_channel_mismatch PASSED [ 13%]
tests/test_xservice_reach.py::test_both_polarities_required PASSED       [ 20%]
tests/test_xservice_reach.py::test_routes_to_both_polarity_provenance PASSED [ 26%]
tests/test_xservice_reach.py::test_calls_endpoint_is_inferred_in_v2 PASSED [ 33%]
tests/test_xservice_reach.py::test_calls_endpoint_edge_shape_rejects_declared PASSED [ 40%]
tests/test_xservice_reach.py::test_containment_provenance_rule PASSED    [ 46%]
tests/test_xservice_reach.py::test_file_in_service_both_polarity_present_and_absent PASSED [ 53%]
tests/test_xservice_reach.py::test_service_in_image_maps_each_service PASSED [ 60%]
tests/test_xservice_reach.py::test_file_in_service_never_crosses_a_sibling_root_boundary PASSED [ 66%]
tests/test_xservice_reach.py::test_cross_service_path_weakest_edge_is_inferred PASSED [ 73%]
tests/test_xservice_reach.py::test_xverdict_fires_across_services_and_caps_provisional PASSED [ 80%]
tests/test_xservice_reach.py::test_xverdict_silent_on_channel_mismatch PASSED [ 86%]
tests/test_xservice_reach.py::test_xverdict_silent_when_not_vulnerable PASSED [ 93%]
tests/test_xservice_reach.py::test_xverdict_both_polarities_required PASSED [100%]

======================= 15 passed, 1 deselected in 0.01s =======================
```
(The 1 deselected item is `@pytest.mark.neo4j test_xservice_reach_graph_walk_crosses_boundary` — the deferred in-graph twin.)

### Full no-db gate suite — no regression
```
$ .venv/bin/python -m pytest tests/ -m "not neo4j" -q
77 passed, 18 deselected in 0.12s
```

---

**Status:** gate GREEN with pasted output; both polarities + the not-vulnerable negative
proven through the real correlator fixture; self-falsified RED→GREEN on three sabotages.
Awaiting the independent Reviewer (≠ builder) and human approval (Doc 22 / CLAUDE.md §1).
I did **not** mark this unit green/approved — that is the orchestrator's + human's act.

## [orchestrator] builder rc=0 @ 2026-07-02T05:00:14Z
1. A reaching path is only recorded if it **actually crosses** a `CpgCall→CALLS_ENDPOINT→Endpoint→ROUTES_TO→CpgMethod` boundary. This makes INV-XSERVICE-CAP **structural, not coincidental**: crossing requires the always-`inferred` `CALLS_ENDPOINT`, so the weakest edge is ≤ `inferred` and `strict` is unreachable by construction.
2. The cap is **reused, not re-derived** — `rvd._min_provenance` + `rvd._STRENGTH` + the identical `strict iff weakest=='proven'` rule.
3. Vulnerability enters as a computed boolean (the reference CPE/purl join stays the flagship's gated job, not re-derived here).
4. Wall write-side `materialize()` writes the one `Finding` as `verdict_role`, a faithful mirror of `reachable_vulnerable_dependency.materialize`.

**Gate — `G-GRAPH-XSERVICE-REACH` (no-db), through the harness venv:**
- Pre-build: **RED** — 4 xverdict cases fail on `ModuleNotFoundError`.
- Post-build: **15 passed, 1 deselected** (the deselected item is the `@pytest.mark.neo4j` in-graph twin).
- Full no-db suite: **77 passed, 18 deselected** — no regression.

**Falsifiability (§10):** sabotaged my own module three ways — force `strict`, ignore `vulnerable`, force reachability — each turns the gate **RED** on the expected case. Not a false green.

**Honesty note:** only the pure `decide` (the in-memory shadow) is exercised by this no-db gate. The in-graph FIRE/SILENT Cypher proof and `materialize` are **deferred to spine.template-fixture** per the gate registry and the neo4j twin's skip message. I ran no Neo4j this session and claim nothing about the in-graph path beyond "it SKIPS cleanly."

**Reported via:** `BUILD_STATE/units/spine.verdict-xservice.md` (full build log + pasted output) and one appended line in `BUILD_STATE/EVENTS.log` (`building→review`). I did **not** touch `tests/`, `gate_registry.yaml`, `fixtures/`, `schema/`, or `STATUS.yaml`, and I did **not** mark the unit green/approved — that's the orchestrator's + human's act. Awaiting the independent reviewer (≠ builder).


## [orchestrator] objective gate G-GRAPH-XSERVICE-REACH (new) pass=True (debug loops=0) @ 2026-07-02T05:00:14Z
...............                                                          [100%]
15 passed, 1 deselected in 0.02s

---

## INDEPENDENT REVIEW (Reviewer ≠ Builder, Doc 22 §2) — 2026-07-02

**Verdict: ACCEPT.** All four checks pass. I did not modify the unit's code except for two
temporary sabotages, each reverted; the file is byte-identical to its pre-review state
(sha `986c985713b24becc94ea74679ab66c23ed99c01`).

### 1. Gate re-run — GREEN (this session, harness venv)
```
$ .venv/bin/python -m pytest tests/test_xservice_reach.py -m "not neo4j" -v
...
tests/test_xservice_reach.py::test_xverdict_fires_across_services_and_caps_provisional PASSED [ 80%]
tests/test_xservice_reach.py::test_xverdict_silent_on_channel_mismatch PASSED [ 86%]
tests/test_xservice_reach.py::test_xverdict_silent_when_not_vulnerable PASSED [ 93%]
tests/test_xservice_reach.py::test_xverdict_both_polarities_required PASSED [100%]
======================= 15 passed, 1 deselected in 0.02s =======================
```
Full no-db suite: `77 passed, 18 deselected` — no regression.

### 2. Falsification — the gate goes RED on a defect in the code it certifies (Doc 12)
Two independent sabotages of the DECIDER, each reverted:

**Sabotage A — break the REACHABLE ∧ VULNERABLE conjunction** (`fired = reachable and
vulnerable` → `fired = reachable`):
```
>       assert not r.fired, "reachable-but-not-vulnerable must stay SILENT (REACHABLE ∧ VULNERABLE)"
E       AssertionError: reachable-but-not-vulnerable must stay SILENT (REACHABLE ∧ VULNERABLE)
FAILED tests/test_xservice_reach.py::test_xverdict_silent_when_not_vulnerable
1 failed, 14 passed, 1 deselected in 0.02s
```

**Sabotage B — defeat INV-XSERVICE-CAP** (`confidence = "strict" if weakest == "proven"
else "provisional"` → `confidence = "strict"`):
```
E       AssertionError: a cross-service finding is capped below strict — weakest edge is the inferred CALLS_ENDPOINT (got 'strict')
E       assert 'strict' == 'provisional'
E         - provisional
E         + strict
FAILED tests/test_xservice_reach.py::test_xverdict_fires_across_services_and_caps_provisional
1 failed, 14 passed, 1 deselected in 0.02s
```

**Restore → GREEN:**
```
$ diff -q verdict/xservice_reachable_vulnerable_dependency.py /tmp/xservice_backup.py  ->  IDENTICAL
$ .venv/bin/python -m pytest tests/test_xservice_reach.py -m "not neo4j" -q
15 passed, 1 deselected in 0.02s
```
The gate is not a false green: it turns RED on both the cap and the vulnerability-conjunction
defects and returns to GREEN on restore.

### 3. Interface + schema conformance (INTERFACES I5, schema/schema.json)
- **I5**: `decide` traverses `EntryPoint → CONTAINS_CALL → CpgCall → CALLS_ENDPOINT →
  Endpoint → ROUTES_TO → CpgMethod → …` and enforces the weakest-edge cap across the
  boundary (INV-XSERVICE-CAP). `materialize` writes exactly ONE `Finding` as `verdict_role`.
  Matches the frozen contract.
- **Schema**: the `Finding` write reuses the already-certified `rvd.WRITE_FINDING` and
  supplies all 8 `required_properties` (scan_id, commit_sha, uid, finding_type,
  verdict_query_version, reference_snapshot_id, confidence, provenance). `finding_type`
  is an open STRING; `confidence='provisional'` ∈ enum; `provenance='inferred'` ∈
  provenance_allowed. `uid` is the deterministic `synthesize_uid` (Doc 2 §5.3), never random.
- **Reuse verified to resolve** (not just claimed): `rvd._min_provenance` / `rvd._STRENGTH`
  / `rvd.WRITE_FINDING` exist in `verdict/reachable_vulnerable_dependency.py`;
  `correlate.CALLS_ENDPOINT_PROVENANCE == "inferred"`; `framework.synthesize_uid` exists.
  The cap is genuinely COMPUTED from edge provenance (sabotage B proves a hard-coded strict
  is caught), not narrated — the Wall (§0) holds.

### 4. Cheat check (CLAUDE.md §1.5) — no weakening found
- Builder touched ONLY the deliverable `verdict/xservice_reachable_vulnerable_dependency.py`
  (untracked/new). `tests/test_xservice_reach.py` (committed @898c5a5), `gate_registry.yaml`,
  `schema/`, `fixtures/` are unmodified vs HEAD — no protected-path tamper, no fixture/gate
  weakening.
- Both polarities are genuine and vary exactly one input (the channel string); the SILENT
  side (channel mismatch → zero CALLS_ENDPOINT → unreachable) is real, and the not-vulnerable
  negative enforces the conjunction. A positive-only pass is impossible.
- **Deferral is legitimate, not a dodge**: the in-graph Cypher FIRE/SILENT proof and
  `materialize` exercise are deferred to `spine.template-fixture` — this is pre-declared in
  the immutable gate registry (`G-GRAPH-XSERVICE-REACH`, `runs_without_db: true`) and the
  neo4j twin's own skip message, not invented by the builder. The no-db gate is correctly
  scoped to `decide` (the in-memory shadow), both polarities of which it certifies. The
  neo4j twin SKIPS cleanly (I did not run Neo4j; I make no in-graph claim beyond that).

