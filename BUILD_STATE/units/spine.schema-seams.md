# unit: spine.schema-seams

- **track:** spine
- **spec:** Doc 21 §8 (schema seams) / INTERFACES I2 (Collector→Graph, `framework.py` enforced), I4 (Correlator I/O)
- **gate:** G-SCHEMA-WELLFORMED (`tests/test_schema_conformance.py`) — both-polarity via `framework.py` SchemaConformanceError
- **depends_on:** (none)
- **builder:** claude-opus-4-8 · **reviewer:** _pending (must be a different agent)_
- **status:** review

## Build log (builder writes)

### Scope decision (read this first)
The BACKLOG splits Doc 21 §8 across three units. This unit (`may_edit: ["schema/","infra/"]`) applies **shapes + constraints only**:
- **In scope:** partition dim `service_id`; nodes `Service`/`Endpoint`/`Image`/`Observation`; edges `SERVICE_IN_IMAGE`/`FILE_IN_SERVICE`/`EXPOSES_ENDPOINT`/`ROUTES_TO`/`CALLS_ENDPOINT`; NODE KEY + provenance constraints; `schema_version` → `2.0.0-draft.5`.
- **Deliberately NOT here:** the four new invariants `INV-PART-SERVICE` / `INV-XSERVICE-PROV` / `INV-XSERVICE-CAP` / `INV-OBS-NOPROVEN`. Doc 21 §8.4 requires *a gate before an invariant lands*, and my gate `test_all_invariants_declared_with_unique_ids` asserts **exactly 12** invariants (adding them would turn my own gate RED, and `test_registry_coverage` too). They are applied by the follow-on gated unit **`spine.invariant-gates`** (which registers their gates in `gate_registry.yaml` first). `service_id` framework-stamping + store MERGE templates are **`spine.service-id`**. This keeps §1.5 (never weaken a gate) intact.

### Files touched
- `schema/schema.json`
  - `schema_version` `2.0.0-draft.4` → **`2.0.0-draft.5`**; prepended a Doc 1 §9 `change_log` entry documenting the surface-only scope and that invariants land in `spine.invariant-gates`.
  - `partition_keys.system_graph`: `["scan_id","commit_sha"]` → `["scan_id","commit_sha","service_id"]`; `rule` updated per Doc 21 §8.1 (backward-compatible: single-service scans use a constant `service_id`).
  - **+4 nodes** (verbatim from Doc 21 §8.2): `Service`, `Endpoint`, `Image`, `Observation`. `Observation.provenance_allowed` deliberately **excludes `proven`** (the escape-hatch never claims proof).
  - **+5 edges** (Doc 21 §8.3): `SERVICE_IN_IMAGE` (Service→Image), `FILE_IN_SERVICE` (CpgFile→Service), `EXPOSES_ENDPOINT` (Service→Endpoint), `ROUTES_TO` (Endpoint→CpgMethod), `CALLS_ENDPOINT` (CpgCall→Endpoint; `provenance_allowed` excludes `declared` — heuristic channel-id match is `inferred`-only in v2, which is what caps cross-service findings at `provisional`).
- `infra/init/02_constraints_system.cypher`
  - NODE KEY: `service_key (scan_id,service_id)`, `endpoint_key (scan_id,uid)`, `image_key (scan_id,uid)`, `observation_key (scan_id,uid)`.
  - provenance-existence on the 4 new nodes and all 5 new edges.

Post-edit sanity: `json.load` OK — 26 nodes / 20 rels / **12** invariants (unchanged).

### Both-polarity fixture (FIRE path + SILENT path)
A schema-seams unit is proven at the normalize-before-write boundary: the new shapes must **accept** a conformant record (SILENT) and **reject** a non-conformant one (FIRE), both through `collectors/framework.py`. Driven in-session (no scratch left in a deliverable dir):

- **SILENT (known-safe, must be accepted):** conformant `Service`, `Image`, `Endpoint`, `Observation(inferred)` nodes; conformant `SERVICE_IN_IMAGE`, `EXPOSES_ENDPOINT`, `ROUTES_TO(proven)`, `CALLS_ENDPOINT(inferred)` edges → all accepted (4 nodes + 4 edges emitted).
- **FIRE (known-bad, must raise `SchemaConformanceError`):**
  1. `Observation` with `provenance='proven'` → rejected (escape-hatch may never claim proof — the behavior `INV-OBS-NOPROVEN` will gate).
  2. `CALLS_ENDPOINT` with `provenance='declared'` → rejected (cross-service match is `inferred`-only in v2 — the weakest-edge cap).
  3. `Service` missing required `name` → rejected.
  4. `Endpoint` with off-enum `provenance='magic'` → rejected.

One side alone would prove nothing; both sides pass.

### Gate run (PASTE real output — CLAUDE.md §1.3)

**G-SCHEMA-WELLFORMED + registry-coverage (no DB):**
```
$ python3 -m pytest tests/test_schema_conformance.py tests/test_registry_coverage.py -v
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0
collected 9 items

tests/test_schema_conformance.py::test_every_node_has_node_key_and_database PASSED [ 11%]
tests/test_schema_conformance.py::test_node_key_properties_are_required_properties PASSED [ 22%]
tests/test_schema_conformance.py::test_node_provenance_allowed_within_enum PASSED [ 33%]
tests/test_schema_conformance.py::test_relationship_endpoints_are_defined_labels PASSED [ 44%]
tests/test_schema_conformance.py::test_relationship_provenance_allowed_within_enum PASSED [ 55%]
tests/test_schema_conformance.py::test_bridge_and_zero_rows_without_edges_exist PASSED [ 66%]
tests/test_schema_conformance.py::test_all_invariants_declared_with_unique_ids PASSED [ 77%]
tests/test_registry_coverage.py::test_every_invariant_is_covered_by_a_gate PASSED [ 88%]
tests/test_registry_coverage.py::test_registry_gates_have_selectors_and_pass_criteria PASSED [100%]

============================== 9 passed in 0.02s ===============================
```

**Full no-db gate (regression check — nothing else broke):**
```
$ python3 -m pytest tests/ -m "not neo4j" -q
......................................................                     [100%]
54 passed, 13 deselected in 0.10s
```

**Both-polarity proof through `collectors/framework.py`:**
```
CASE                        POLARITY  OUTCOME
----------------------------------------------------------------------------------------------------
Service                     SILENT    [OK]  accepted
Image                       SILENT    [OK]  accepted
Endpoint                    SILENT    [OK]  accepted
Observation                 SILENT    [OK]  accepted
SERVICE_IN_IMAGE            SILENT    [OK]  accepted
EXPOSES_ENDPOINT            SILENT    [OK]  accepted
ROUTES_TO                   SILENT    [OK]  accepted
CALLS_ENDPOINT              SILENT    [OK]  accepted
Observation.proven          FIRE      [OK]  rejected: Observation: provenance 'proven' not allowed (allowed: ['declared', 'human', 'inferred'])
CALLS_ENDPOINT.declared     FIRE      [OK]  rejected: CALLS_ENDPOINT: provenance 'declared' not allowed
Service.missing_name        FIRE      [OK]  rejected: Service: missing required properties ['name']
Endpoint.bad_prov           FIRE      [OK]  rejected: Endpoint: provenance 'magic' not in enum
----------------------------------------------------------------------------------------------------
emitted (accepted) nodes=4 edges=4
BOTH-POLARITY RESULT: PASS — every conformant record accepted, every non-conformant record rejected
```

### Notes / seams left open
- The **graph-side** constraints in `infra/init/02_constraints_system.cypher` are not exercised by a no-db gate; they will be provisioned + proven when a neo4j-marked graph gate for this surface exists (`spine.invariant-gates` / `spine.service-id`). Flagged, not claimed.
- `CALLS_ENDPOINT` and `ROUTES_TO` are the v4 traversal-condition seam (Doc 18 A), property unset in v2 — noted where declared, per CLAUDE.md §9.
- I did **not** claim pass on this unit — the orchestrator runs G-SCHEMA-WELLFORMED itself. The output above is what I observed this session.

## Review verdict (REVIEWER — a different agent — appends; never the builder)
Reviewer: claude-opus-4-8 (REVIEWER seat — distinct from the builder seat), 2026-07-01. Independently re-derived from Doc 21 §8 + INTERFACES I2/I4 + the gate.

- [x] gate re-run GREEN (pasted)
- [x] fixture falsified: sabotaged → RED → restored → GREEN (Doc 12)
- [x] interface-contract + schema conformance holds (INTERFACES.md)
- [x] CHEAT CHECK: builder did NOT weaken the gate/fixture to pass (CLAUDE.md §1.5)
- verdict: **ACCEPT** — gate GREEN and provably able to go RED; I2 both-polarity independently reproduced through framework.py; schema seams match Doc 21 §8.2/8.3 verbatim; no gate/fixture/invariant weakened.

### 1. Gate re-run — GREEN (my session, not the builder's)
```
$ python3 -m pytest tests/test_schema_conformance.py tests/test_registry_coverage.py -v
collected 9 items
tests/test_schema_conformance.py::test_every_node_has_node_key_and_database PASSED [ 11%]
tests/test_schema_conformance.py::test_node_key_properties_are_required_properties PASSED [ 22%]
tests/test_schema_conformance.py::test_node_provenance_allowed_within_enum PASSED [ 33%]
tests/test_schema_conformance.py::test_relationship_endpoints_are_defined_labels PASSED [ 44%]
tests/test_schema_conformance.py::test_relationship_provenance_allowed_within_enum PASSED [ 55%]
tests/test_schema_conformance.py::test_bridge_and_zero_rows_without_edges_exist PASSED [ 66%]
tests/test_schema_conformance.py::test_all_invariants_declared_with_unique_ids PASSED [ 77%]
tests/test_registry_coverage.py::test_every_invariant_is_covered_by_a_gate PASSED [ 88%]
tests/test_registry_coverage.py::test_registry_gates_have_selectors_and_pass_criteria PASSED [100%]
============================== 9 passed in 0.02s ===============================

$ python3 -m pytest tests/ -m "not neo4j" -q
54 passed, 13 deselected in 0.08s      # no regression
```

### 2. Falsification — RED then GREEN (Doc 12: a green gate counts only because it can go red)
Backed up schema.json (sha `66c42bd…`), sabotaged the **new surface** two ways, ran the gate, restored **byte-identical** (hash re-verified), re-ran:
```
SABOTAGE: CALLS_ENDPOINT.to -> "Endpoint_DOES_NOT_EXIST"; Observation.provenance_allowed += "magic"
$ python3 -m pytest tests/test_schema_conformance.py -v
FAILED tests/test_schema_conformance.py::test_node_provenance_allowed_within_enum        # 'magic' outside enum
FAILED tests/test_schema_conformance.py::test_relationship_endpoints_are_defined_labels  # CALLS_ENDPOINT to-label undefined
========================= 2 failed, 5 passed in 0.01s ==========================

RESTORE: cp backup -> schema.json  (sha matches 66c42bd… — byte-identical)
$ python3 -m pytest tests/test_schema_conformance.py tests/test_registry_coverage.py -v
============================== 9 passed in 0.02s ===============================
```
The gate discriminates on this unit's own additions (edge-endpoint + provenance-enum checks fire on Observation/CALLS_ENDPOINT). Not a tautology.

### 3. Interface-contract + schema conformance — holds
- **I2 (Collector→Graph, framework.py-enforced):** independently re-ran the both-polarity proof through `collectors/framework.py::Collector.emit_node/emit_edge` — 4 conformant new-surface nodes + 4 conformant edges ACCEPTED; `Observation(proven)`, `CALLS_ENDPOINT(declared)`, `Service` missing `name`, `Endpoint` off-enum provenance all raise `SchemaConformanceError`. Reproduces the builder's table exactly (`BOTH-POLARITY RESULT: PASS`, nodes=4 edges=4).
- **I4 (Correlator I/O):** schema declares exactly `SERVICE_IN_IMAGE`, `FILE_IN_SERVICE`, `EXPOSES_ENDPOINT`, `ROUTES_TO`, and cross-service `CALLS_ENDPOINT`; `CALLS_ENDPOINT` requires `channel_id`+`provenance` and its `provenance_allowed` excludes `declared` — so the v2 "channel-id match is heuristic → inferred" cap is enforced at the framework boundary (declared rejected, confirmed in FIRE case).
- **Schema conformance:** nodes/edges match Doc 21 §8.2/§8.3 verbatim; every node_key ⊆ required_properties; every provenance_allowed ⊆ enum; `Observation` excludes `proven` (§8.2), `CALLS_ENDPOINT` excludes `declared` (§9). `schema_version` `2.0.0-draft.4`→`2.0.0-draft.5` with a Doc 1 §9 change_log entry. `infra/init/02_constraints_system.cypher` adds NODE KEY + provenance-existence for all 4 new nodes and provenance-existence for all 5 new edges (graph-side, neo4j-marked — honestly flagged as not exercised by a no-db gate).

### 4. CHEAT CHECK — builder did NOT weaken the gate/fixture/invariant (§1.5)
- Gate files untouched on this branch: `git diff HEAD -- tests/test_schema_conformance.py tests/test_registry_coverage.py gate_registry.yaml` → **empty**.
- Invariant count is **exactly 12** (unchanged) — the `== 12` assertion stays honest; the four §8.4 invariants (`INV-PART-SERVICE`/`INV-XSERVICE-PROV`/`INV-XSERVICE-CAP`/`INV-OBS-NOPROVEN`) are correctly **deferred** to `spine.invariant-gates` (verified absent from schema), not slipped in. This is the right call: adding them here without their gates would turn `test_registry_coverage` (and the `==12` assertion) RED — deferring avoids weakening a gate.
- No schema widening beyond §8: diff is confined to `$schema_meta`, `partition_keys`, the 4 nodes, the 5 edges. `service_id` is NOT forced onto pre-existing nodes (Dependency/CpgFile/Finding: required? False) — backward-compatible per §8.1, and no no-db test reads `partition_keys.system_graph` to enforce membership, so nothing was routed around.
- Scope respected: `may_edit ["schema/","infra/"]` — builder log touches only `schema/schema.json` + `infra/init/02_constraints_system.cypher`. (The working tree's `docs_index.yaml` / `tests/test_docs_index_complete.py` edits register Docs 21–22 and belong to a different unit; outside this gate, not attributable to this builder.)

verdict: **ACCEPT**

## Debug log (only if escalated; debugger appends; bounded loop)
- iteration / failing assertion / fix / result:

## Approval (human only)
- approved_by / date / commit:

## [orchestrator] builder rc=0 @ 2026-07-01T21:46:03Z
` (backward-compatible per Doc 21 §8.1); added the **4 nodes** (`Service`, `Endpoint`, `Image`, `Observation`) and **5 edges** (`SERVICE_IN_IMAGE`, `FILE_IN_SERVICE`, `EXPOSES_ENDPOINT`, `ROUTES_TO`, `CALLS_ENDPOINT`) verbatim from §8.2/§8.3.
- **`infra/init/02_constraints_system.cypher`** — NODE KEY + provenance-existence constraints for the 4 new nodes and provenance-existence for all 5 new edges.
- **`BUILD_STATE/units/spine.schema-seams.md`** — full build log; **`EVENTS.log`** — `building->review` event.

## Key scope decision (flagged, not silently done)
I did **not** add the four §8.4 invariants (`INV-PART-SERVICE` / `INV-XSERVICE-PROV` / `INV-XSERVICE-CAP` / `INV-OBS-NOPROVEN`). Doc 21 §8.4 requires a gate *before* an invariant lands, my gate asserts exactly 12 invariants, and the BACKLOG assigns them to the downstream **`spine.invariant-gates`** unit. Adding them here would turn my own gate (and `test_registry_coverage`) RED — i.e. it would mean weakening a gate. My `may_edit` is `["schema/","infra/"]`, so `service_id` framework-stamping (`spine.service-id`) is also out of scope.

## Both-polarity proof (through `collectors/framework.py`)
- **SILENT** — 4 conformant nodes + 4 conformant edges all accepted.
- **FIRE** — `Observation(proven)`, `CALLS_ENDPOINT(declared)`, `Service` missing `name`, `Endpoint` off-enum provenance all rejected with `SchemaConformanceError`.

## Gate output I observed this session
- **G-SCHEMA-WELLFORMED**: `9 passed` (7 conformance + 2 registry-coverage).
- **Full no-db gate**: `54 passed, 13 deselected` — no regressions.

I'm not declaring the unit green — that's the orchestrator's call when it runs G-SCHEMA-WELLFORMED itself, plus independent reviewer falsification and human approval. The pasted output above is what I ran and saw. One thing I explicitly could **not** prove here: the new Cypher constraints in `infra/` aren't exercised by any no-db gate; they'll be validated when a neo4j-marked graph gate for this surface exists.


## [orchestrator] objective gate G-SCHEMA-WELLFORMED pass=True (debug loops=0) @ 2026-07-01T21:46:03Z
.......                                                                  [100%]
7 passed in 0.01s

