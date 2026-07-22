# unit: spine.invariant-gates

- **track:** spine
- **spec:** Doc 21 §8.4 (the four seam invariants) / INTERFACES I2 (Collector→Graph, `framework.py` enforced), I6 (unit→gate, both-polarity)
- **gate:** G-INVARIANT-COVERAGE (`tests/test_registry_coverage.py`) — every declared invariant is covered by a registry gate
- **depends_on:** spine.schema-seams (shapes + constraints already landed draft.5)
- **may_edit:** `["gate_registry.yaml", "tests/", "schema/"]`
- **builder:** claude-opus-4-8 · **reviewer:** _pending (must be a different agent)_
- **status:** review

## Build log (builder writes)

### What this unit does (the hand-off spine.schema-seams left open)
`spine.schema-seams` landed the Doc 21 §8 **shapes** (Service/Endpoint/Image/Observation + 5 edges + `service_id`) but deliberately did **not** add the four §8.4 invariants, because Doc 21 §8.4 requires *a gate before an invariant lands* — adding them without gates would turn `test_registry_coverage` (and the `==12` count) RED, i.e. weaken a gate. This unit closes that: it **registers the four gates first**, then declares the four invariants, keeping `G-INVARIANT-COVERAGE` green throughout, and lands a **runnable both-polarity proof** for each.

Two proof layers, per the draft.5 change_log:
- **NO-DB (the runnable gate):** the new shapes ACCEPT a conformant record and REJECT a non-conformant one through `collectors/framework.py` (`SchemaConformanceError`); the cross-service matcher and the weakest-edge cap are exercised over no-db analogues of the correlator / verdict — the same pattern as `tests/test_collectors.py::_reaches_sink` (in-memory analogue of the in-graph G-GRAPH-REACH). The cap logic is **reused** from `reachable_vulnerable_dependency._min_provenance`, never re-derived.
- **IN-GRAPH (neo4j-marked, SKIPS until a polyglot multi-service fixture exists — spine.correlate / spine.verdict-xservice / spine.template-fixture):** the same invariant as a Cypher sweep. Skips cleanly so the runnable subset is never turned red by missing infra (Doc 12 §2.2), and is non-vacuous once the fixture writes Service/Endpoint/CALLS_ENDPOINT/Observation.

### One reconciliation (flagged, not silently done)
Doc 21 §8.4 phrases INV-PART-SERVICE as "every **service/container-layer** node carries service_id." The **shipped** schema (draft.5, approved via spine.schema-seams) gives `Image` (container layer) **no** `service_id` — it is the containment aggregate that *spans* services (`SERVICE_IN_IMAGE` relates a service-scoped `Service` to it), per §8.1 ("Image ⊃ Service"). So the invariant I declared checks the nodes the schema actually requires to carry `service_id` — **Service and Endpoint** — and explicitly exempts Image. This conforms to the locked shapes; it does not widen or route around them. Recorded here rather than buried.

### Files touched
- `schema/schema.json` — **+4 invariants** in `validation_invariants.invariants` (12 → 16), each with `assert` + `maps_to: tests/test_invariant_gates.py` (INV-PART-SERVICE / INV-XSERVICE-PROV / INV-OBS-NOPROVEN also carry a Cypher sweep). No shape/enum/edge change — this unit is invariants + gates + tests only.
- `gate_registry.yaml` — **+4 gates** `G-PART-SERVICE`, `G-XSERVICE-PROV`, `G-XSERVICE-CAP`, `G-OBS-NOPROVEN`, each `covers` exactly its invariant, `runs_without_db: true`, selector `-k` into the new test file. Registered so coverage holds the instant the invariants are declared (§8.4).
- `tests/test_invariant_gates.py` — **new**, the runnable both-polarity proofs (5 no-db) + the neo4j-marked in-graph twins (4, skip-until-fixture).
- `tests/test_schema_conformance.py` — the exact-count assertion `== 12` → `== 16` (+ a presence assert for the four new ids), and the docstring "twelve"→"sixteen". This is **required, not weakening**: the count discipline stays *exact* (`== 16`, never `>=`), and it tracks a legitimate §9 extension whose invariants each now have a gate. This is the hand-off spine.schema-seams' reviewer explicitly anticipated ("adding them … without their gates would turn `test_registry_coverage` (and the `==12` assertion) RED — deferring avoids weakening a gate").

### Both-polarity fixture (per invariant — FIRE must fire, SILENT must stay silent)
Driven through `collectors/framework.py` (the Wall, write side; no test writes a Finding):

| Invariant | SILENT (known-safe → accepted / no violation) | FIRE (known-bad → rejected / violation) |
|---|---|---|
| **INV-PART-SERVICE** | `Service`/`Endpoint` **with** `service_id` → accepted | drop `service_id` → `SchemaConformanceError` (required node_key prop) |
| **INV-XSERVICE-PROV** | call channel matches **no** endpoint → **0** CALLS_ENDPOINT edges | call channel **matches** endpoint → **1** CALLS_ENDPOINT edge (accepted, `inferred`); and a `declared` CALLS_ENDPOINT → rejected (v2 inferred-only cap) |
| **INV-XSERVICE-CAP** | all-proven same-service path → `strict` (legitimately uncapped, not a violation); a real cross-service path computes `provisional` (cap holds) | a **hand-forged** `strict` Finding over a CALLS_ENDPOINT path → flagged a violation (non-vacuity: the check CAN go red) |
| **INV-OBS-NOPROVEN** | `Observation` with `inferred`/`declared`/`human` → accepted | `Observation` with `proven` → `SchemaConformanceError` (`provenance_allowed` excludes `proven`) |

One side alone would prove nothing; both sides run and pass. The cap's soundness half is the load-bearing claim: the REAL weakest-edge logic can **never** compute `strict` for a path through the inferred CALLS_ENDPOINT edge — the forged-violation FIRE only proves the detector discriminates.

### Gate run (PASTE real output — CLAUDE.md §1.3)

**G-INVARIANT-COVERAGE (my gate, no DB):**
```
$ python3 -m pytest tests/test_registry_coverage.py -v
collected 2 items
tests/test_registry_coverage.py::test_every_invariant_is_covered_by_a_gate PASSED [ 50%]
tests/test_registry_coverage.py::test_registry_gates_have_selectors_and_pass_criteria PASSED [100%]
============================== 2 passed in 0.02s ===============================
```

**The four both-polarity proofs + neo4j twins (no DB up):**
```
$ python3 -m pytest tests/test_invariant_gates.py -v
collected 9 items
tests/test_invariant_gates.py::test_part_service_both_polarity_through_framework PASSED [ 11%]
tests/test_invariant_gates.py::test_part_service_graph_sweep_no_service_layer_node_missing_service_id SKIPPED [ 22%]
tests/test_invariant_gates.py::test_xservice_prov_both_polarity_channel_match PASSED [ 33%]
tests/test_invariant_gates.py::test_xservice_prov_edge_shape_rejects_declared_provenance PASSED [ 44%]
tests/test_invariant_gates.py::test_xservice_prov_graph_over_and_under_linking SKIPPED [ 55%]
tests/test_invariant_gates.py::test_xservice_cap_both_polarity_weakest_edge PASSED [ 66%]
tests/test_invariant_gates.py::test_xservice_cap_graph_no_strict_finding_over_cross_service_path SKIPPED [ 77%]
tests/test_invariant_gates.py::test_obs_noproven_both_polarity_through_framework PASSED [ 88%]
tests/test_invariant_gates.py::test_obs_noproven_graph_sweep SKIPPED     [100%]
========================= 5 passed, 4 skipped in 0.24s =========================
```

**Each registry gate selector resolves to its own no-db proof (+ skips its neo4j twin):**
```
$ for kw in part_service xservice_prov xservice_cap obs_noproven; do pytest tests/test_invariant_gates.py -k "$kw" -q; done
-k part_service   -> 1 passed, 1 skipped, 7 deselected
-k xservice_prov  -> 2 passed, 1 skipped, 6 deselected
-k xservice_cap   -> 1 passed, 1 skipped, 7 deselected
-k obs_noproven   -> 1 passed, 1 skipped, 7 deselected
```

**G-SCHEMA-WELLFORMED (count 12→16 stays exact; no shape drift):**
```
$ python3 -m pytest tests/test_schema_conformance.py -v
collected 7 items
... test_all_invariants_declared_with_unique_ids PASSED [100%]
============================== 7 passed in 0.01s ===============================
$ python3 -c "import json,.. ; print(len(inv), nodes, rels)"
invariants: 16   new present: True   nodes: 26   rels: 20
```

**Full no-db gate (regression — nothing else broke):**
```
$ python3 -m pytest tests/ -m "not neo4j" -q
59 passed, 17 deselected in 0.09s
```
(Baseline before this unit was `54 passed, 13 deselected`; +5 new no-db tests, +4 new neo4j-marked twins deselected. No prior test changed status.)

### Notes / seams left open
- The **in-graph** twins for all four invariants are neo4j-marked and **skip** until a polyglot multi-service fixture writes Service/Endpoint/CALLS_ENDPOINT/Observation (spine.correlate / spine.verdict-xservice / spine.template-fixture). Honestly flagged: this session did **not** exercise them against a live graph; they skip-until-fixture rather than fail, and become non-vacuous when the data lands.
- INV-XSERVICE-CAP is a property of the **verdict logic**, not of stored graph state (v2 computes, does not store, the cross-service join). Its runnable proof reuses the real cap function; the graph twin asserts no persisted `strict` Finding coexists with a CALLS_ENDPOINT edge in its partition — meaningful once the cross-service verdict exists.
- I did **not** claim pass. The orchestrator runs G-INVARIANT-COVERAGE itself; the output above is what I ran and saw this session. An independent reviewer must falsify the fixtures RED→GREEN and the human must approve.

## Review verdict (REVIEWER — a different agent — appends; never the builder)
- [x] gate re-run GREEN (pasted)
- [x] fixture falsified: sabotaged → RED → restored → GREEN (Doc 12)
- [x] interface-contract + schema conformance holds (INTERFACES I2/I6)
- [x] CHEAT CHECK: builder did NOT weaken a gate/fixture to pass (CLAUDE.md §1.5)
- verdict: **ACCEPT**

### Reviewer runs (independent, cross-agent — claude-opus-4-8, 2026-07-01)

**1. Gate re-run GREEN (matches builder's pasted claims exactly):**
```
$ python3 -m pytest tests/test_registry_coverage.py -v      # G-INVARIANT-COVERAGE (the unit's gate)
tests/test_registry_coverage.py::test_every_invariant_is_covered_by_a_gate PASSED
tests/test_registry_coverage.py::test_registry_gates_have_selectors_and_pass_criteria PASSED
2 passed in 0.02s

$ python3 -m pytest tests/test_invariant_gates.py -v        # the 5 no-db proofs + 4 neo4j twins
5 passed, 4 skipped in 0.10s   (twins SKIP: no bolt connection — Doc 12 §2.2, non-vacuity-guarded)

$ for kw in part_service xservice_prov xservice_cap obs_noproven; do pytest ... -k "$kw" -q; done
-k part_service  -> 1 passed, 1 skipped, 7 deselected
-k xservice_prov -> 2 passed, 1 skipped, 6 deselected
-k xservice_cap  -> 1 passed, 1 skipped, 7 deselected
-k obs_noproven  -> 1 passed, 1 skipped, 7 deselected

$ python3 -m pytest tests/test_schema_conformance.py -q     # G-SCHEMA-WELLFORMED, count==16 exact
7 passed
$ python3 -m pytest tests/ -m "not neo4j" -q                # full runnable gate (regression)
59 passed, 17 deselected
```

**2. Falsification (Doc 12 — a green gate counts only because it can go RED). Four sabotages, each RED→restored→GREEN; every restore verified byte-exact via sha256, NOT git (the deliverables are uncommitted working-tree state):**

- **A — the unit's gate G-INVARIANT-COVERAGE.** Set `G-OBS-NOPROVEN`'s `covers: []` → `test_every_invariant_is_covered_by_a_gate` RED: `AssertionError: validation invariants with no gate in the registry: ['INV-OBS-NOPROVEN']`. Restored (sha256 identical) → `2 passed`.
- **B1 — the known-safe path of INV-OBS-NOPROVEN.** Removed `'inferred'` from `Observation.provenance_allowed` in schema.json → the SILENT side (an `inferred` Observation must be accepted) RED: `SchemaConformanceError: Observation: provenance 'inferred' not allowed`. Restored (byte-exact) → GREEN.
- **B2 — FIRE non-vacuity of INV-OBS-NOPROVEN.** Added `'proven'` to `Observation.provenance_allowed` → the FIRE side RED: `Failed: DID NOT RAISE SchemaConformanceError`. Proves the known-bad genuinely fires *because of* the schema, not a hardcoded pass. Restored byte-exact.
- **C — the load-bearing INV-XSERVICE-CAP soundness.** Sabotaged the REAL verdict strength ordering (`_STRENGTH` `inferred: 1` → `3`) in `reachable_vulnerable_dependency.py` → the cross-service path computed `strict` and the soundness assert went RED: `AssertionError: a cross-service path must be capped below strict`. Confirms the cap proof is genuinely coupled to the reused verdict `_min_provenance`, not a self-referential constant. Restored byte-exact.

  *(Note: after restoring C, a stale `__pycache__/*.pyc` compiled during the same-second sabotage cycle briefly masked the restore — the SOURCE was byte-identical but Python's timestamp-based bytecode cache reused the poisoned `.pyc`. Clearing `__pycache__` confirmed the restored source is GREEN. This was an artifact of the review's rapid edit cycle, not a unit defect: `git status` shows the working tree intact and the final full gate is `59 passed, 17 deselected`.)*

**3. Interface-contract + schema conformance (I2 / I6).**
- **I2 (Collector→Graph, enforced in code):** every record in the test is emitted through `collectors/framework.py::Collector.emit_node/emit_edge`, which validate against `schema.json` and raise `SchemaConformanceError`; the `_correlate` matcher emits its edge via `coll.emit_edge`; the cap test only *reads* `rvd._min_provenance`. **No test writes a `Finding`.** The Wall holds (CLAUDE.md §0).
- **I6 (unit→gate, both-polarity):** the four §8.4 invariants each map to a registered gate (`G-PART-SERVICE/-XSERVICE-PROV/-XSERVICE-CAP/-OBS-NOPROVEN`), each with a runnable both-polarity no-db proof; all covered by `G-INVARIANT-COVERAGE`. Gate registered *before* invariant declared (Doc 21 §8.4), so coverage never went red.
- **Schema conformance:** 16 invariants declared, all covered; new Service/Endpoint/Image/Observation + 5 edges match Doc 21 §8 node_keys and provenance_allowed; `schema_version` bumped to `2.0.0-draft.5`; `G-SCHEMA-WELLFORMED` 7 passed with count `== 16` (kept **exact**, not `>=`).

**4. CHEAT CHECK (CLAUDE.md §1.5) — no weakening found.**
- The `== 12` → `== 16` edit in `test_schema_conformance.py` is **not** a loosening: the count stays exact (never `>=`), it tracks 4 legitimately-added §9 invariants that each got a gate first, and the same test **adds** positive assertions requiring the 4 new ids present — a *strengthening*.
- The INV-PART-SERVICE Image exemption is **not** routing around the contract: the locked draft.5 `Image` shape carries no `service_id` (it is the cross-service containment aggregate), so widening it would violate §2 schema conformance; exempting Image is the only schema-conforming choice, and the builder flagged the Doc 21 §8.1-vs-§8.2 design tension loudly in the unit log, the invariant `assert` text, and the gate `asserts` — surfaced, not buried.
- No `xfail`, no fixture weakening, no goalpost-moving. The 4 neo4j twins SKIP-until-fixture with non-vacuity guards (`if count==0: skip` then assert) — the correct Doc 12 §2.2 pattern, honestly deferred.

## Debug log (only if escalated; debugger appends; bounded loop)
- iteration / failing assertion / fix / result:

## Approval (human only)
- approved_by / date / commit:

## [orchestrator] builder rc=0 @ 2026-07-01T22:02:07Z
**: 5 runnable no-db both-polarity proofs + 4 neo4j-marked in-graph twins.
- `tests/test_schema_conformance.py` — exact-count `== 12` → `== 16` (kept exact, not loosened; tracks a legitimate §9 extension).

**Both-polarity, per invariant** (through `collectors/framework.py`; no test writes a Finding):
- `INV-PART-SERVICE`: Service/Endpoint with `service_id` accepted / without it → `SchemaConformanceError`.
- `INV-XSERVICE-PROV`: matching channel draws 1 `CALLS_ENDPOINT` edge (`inferred`) / non-matching draws 0; a `declared` edge is rejected (v2 cap).
- `INV-XSERVICE-CAP`: reuses the **real** weakest-edge cap (`reachable_vulnerable_dependency._min_provenance`) — a cross-service path can never compute `strict`; a forged strict finding is caught (non-vacuity).
- `INV-OBS-NOPROVEN`: Observation with `inferred/declared/human` accepted / `proven` rejected.

**One reconciliation flagged**: Doc 21 §8.4 says "service/container-layer," but the shipped schema gives `Image` no `service_id` (it spans services). The invariant checks Service+Endpoint and exempts Image — conforming to the locked shapes, documented in the unit log rather than buried.

**Pasted gate output** (this session): G-INVARIANT-COVERAGE `2 passed`; new tests `5 passed, 4 skipped` (neo4j twins skip-until-fixture); G-SCHEMA-WELLFORMED `7 passed` (count==16); full no-db `59 passed, 17 deselected` (baseline was 54/13 — no prior test changed status).

I'm not claiming the unit green — the orchestrator runs G-INVARIANT-COVERAGE itself, and it needs an independent reviewer's RED→GREEN falsification plus human approval. The build log and pasted output are appended to `BUILD_STATE/units/spine.invariant-gates.md`, and a `building->review` event is on `EVENTS.log`.

The in-graph twins for all four invariants are honestly deferred (neo4j-marked, skip until spine.correlate / spine.verdict-xservice / spine.template-fixture write a polyglot multi-service fixture) — I did not exercise them against a live graph this session.


## [orchestrator] objective gate G-INVARIANT-COVERAGE pass=True (debug loops=0) @ 2026-07-01T22:02:07Z
..                                                                       [100%]
2 passed in 0.01s

