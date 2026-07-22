# unit: spine.service-id

- **track:** spine
- **spec:** Doc 21 §8.1 (partition dim `service_id`) / §8.2–8.3 (new nodes+edges) · INTERFACES I2 (Collector→Graph, `framework.py`-enforced), I4 (Correlator I/O)
- **gate:** G-GRAPH-PARTITION (`tests/test_graph_invariants.py -k partition`) — neo4j-marked; "every system node carries scan_id" over a populated graph, both-polarity
- **depends_on:** spine.schema-seams (green — schema draft.5 shapes + constraints)
- **builder:** claude-opus-4-8 · **reviewer:** _pending (must be a different agent)_
- **status:** review

## Build log (builder writes)

### Scope decision (read this first)
Task = **framework.py `service_id` stamping helper + store MERGE templates for the new nodes/edges**. My gate is the existing **G-GRAPH-PARTITION** (INV-PART-SYS/INV-PART-REF: every system node carries `scan_id`; every reference node carries `snapshot_id`). The unit is proven when the 4 new node labels (`Service`/`Endpoint`/`Image`/`Observation`) — written through my stamping helper + the store — land in `sentry-system` carrying the partition, so the partition sweep stays clean **and** the DB NODE KEY constraint rejects a partition-key-less write of each new label.

**Deliberately NOT here** (kept out to avoid touching another unit's gate): the `INV-PART-SERVICE` no-db both-polarity through `framework.py` is `spine.invariant-gates`' gate (already green); the channel-id *matcher* that DECIDES which `CALLS_ENDPOINT` edges to draw is `spine.correlate`. I only stamp the partition and prove the write/read templates. Gate files, `tests/`, `fixtures/`, and schema invariants were **not** edited (immutable-gate boundary, Doc 22 §5).

### Files touched (CODE only)
- **`collectors/framework.py`** — the `service_id` stamping helper (I2 partition contract):
  - `Collector` gains `service_id: str | None = None` (3rd field, defaulted → every pre-draft.5 collector is byte-for-byte unchanged; all construction sites use ≤2 positional/kwargs).
  - new module fn `service_id_applies(label)` → True iff the schema DECLARES `service_id` on the label (required or optional). True for `Service`/`Endpoint`/`Observation`; **False for `Image`** (container aggregate, exempt) and every code node (attributed to a service by the `FILE_IN_SERVICE` edge, not a property).
  - `emit_node` stamps `service_id` via `setdefault` **only when** the collector is service-bound (`service_id is not None`) **and** `service_id_applies(label)`. An **unbound** collector never stamps it, so a service-layer node that omits `service_id` still fails validation — the helper is a convenience, not a way to paper over a missing partition (this is exactly what keeps `spine.invariant-gates`' `INV-PART-SERVICE` FIRE case still firing → no gate weakened).
- **`stores/system/write_upserts.cypher`** — the Doc 4 companion WRITE surface: added parameterized MERGE templates for the 4 new nodes + 5 new edges (`SERVICE_IN_IMAGE`/`FILE_IN_SERVICE`/`EXPOSES_ENDPOINT`/`ROUTES_TO`/`CALLS_ENDPOINT`), each MERGE-on-NODE-KEY, `service_id` persisted where declared, `CALLS_ENDPOINT` carrying `channel_id`+`inferred`. (The live write path in `system_store.py` is already schema-native/generic and drove all writes below; these templates keep the human-readable companion in sync — `test_store_queries_conformance` stays green, 2/2.)
- **`collectors/service_roundtrip_fixture.py`** (new) — the canonical service-partition batch: ONE `scan_id` holding TWO services (`svc-web` + `svc-billing`), exercising all 4 new nodes + all 5 new edges through `framework.py`. `service_id` is **stamped, not repeated** on `Service`/`Endpoint`/`Observation`, so reading it back is the proof the helper works. (Analogue of `p2_roundtrip_fixture.py`; the single `CALLS_ENDPOINT` edge is hand-drawn to exercise the template — the matcher is `spine.correlate`.)
- **`scripts/populate_service_partition.sh`** (new) — writes that batch into `sentry-system` AS `collector_user` (the Wall, write side) + round-trips it. Analogue of `populate_system_roundtrip.sh`.

Provisioning (not a code edit): re-applied the **already-committed** `infra/init/02_constraints_system.cypher` to the running `sentry-system` (idempotent `IF NOT EXISTS`) so the draft.5 NODE KEY + provenance constraints `spine.schema-seams` authored (`service_key`/`endpoint_key`/`image_key`/`observation_key` + the edge-prov ones) are live — the DB half of the FIRE polarity depends on them.

### Both-polarity fixture (CLAUDE.md §1.4)
- **SILENT (known-safe, must land + sweep clean):** the conformant `svc-partition` batch (9 nodes / 5 edges, 2 services). Every service-layer node lands carrying `scan_id`; `Service`/`Endpoint`/`Observation` carry the **stamped** `service_id`; `Image`/code nodes correctly carry none. Two `Service` nodes share one `scan_id` but differ by `service_id` → the NODE KEY `(scan_id, service_id)` disambiguates them. G-GRAPH-PARTITION's sweep finds **0** system nodes missing `scan_id`.
- **FIRE (known-bad, must be rejected):**
  - *framework emit-time* — an **unbound** collector emitting `Service`/`Endpoint` with no `service_id` → `SchemaConformanceError` (proves the stamping helper does not mask a missing partition).
  - *DB NODE KEY* — raw `collector_role` writes (validator bypassed) of `Service`(no `scan_id`), `Service`(no `service_id`), `Endpoint`(no `scan_id`), `Image`(no `scan_id`), `Observation`(no `scan_id`) → **all** `ConstraintValidationFailed`; **0 leaked**. This is the new-surface analogue of the existing `test_malformed_write_…` Dependency case that `-k partition` already covers.

One side alone proves nothing; both sides pass.

### Gate run (PASTE real output — CLAUDE.md §1.3)

**G-GRAPH-PARTITION (my gate) — GREEN with the new service-layer nodes present in the graph:**
```
$ python -m pytest tests/test_graph_invariants.py -k partition -v
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0
configfile: pytest.ini
collecting ... collected 11 items / 8 deselected / 3 selected

tests/test_graph_invariants.py::test_partition_keys_present PASSED       [ 33%]
tests/test_graph_invariants.py::test_framework_roundtrip_provenance_and_partition PASSED [ 66%]
tests/test_graph_invariants.py::test_malformed_write_missing_provenance_or_partition_rejected_by_constraint PASSED [100%]

======================= 3 passed, 8 deselected in 0.13s ========================
```

**Populate (collector_role write + round-trip of the 2-service partition):**
```
$ ./scripts/populate_service_partition.sh
>> populating sentry-system partition scan_id=svc-partition (2 services) via collector_role
  Image       key={'scan_id': 'svc-partition', 'uid': '23fbdf29…'}  service_id='-'          provenance='declared'
  Service     key={'scan_id': 'svc-partition', 'service_id': 'svc-web'}     service_id='svc-web'      provenance='declared'
  CpgFile     key={'scan_id': 'svc-partition', 'uid': '49b1b8a5…'}  service_id='-'          provenance='proven'
  CpgMethod   key={'scan_id': 'svc-partition', 'full_name': 'web.app.handle_checkout'}  service_id='-'  provenance='proven'
  CpgCall     key={'scan_id': 'svc-partition', 'uid': 'b656f39f…'}  service_id='-'          provenance='inferred'
  Observation key={'scan_id': 'svc-partition', 'uid': 'svc-partition|svc-web|obs|outbound_http'}  service_id='svc-web'  provenance='inferred'
  Service     key={'scan_id': 'svc-partition', 'service_id': 'svc-billing'} service_id='svc-billing'  provenance='declared'
  CpgMethod   key={'scan_id': 'svc-partition', 'full_name': 'billing.app.charge'}  service_id='-'  provenance='proven'
  Endpoint    key={'scan_id': 'svc-partition', 'uid': 'svc-partition|svc-billing|endpoint|POST /charge'}  service_id='svc-billing'  provenance='declared'
  edges written: 5 (SERVICE_IN_IMAGE, FILE_IN_SERVICE, EXPOSES_ENDPOINT, ROUTES_TO, CALLS_ENDPOINT)
done: scan_id='svc-partition' (2 services) written + round-tripped as collector_user
```

**Both-polarity proof (SILENT sweep clean + FIRE every partition-key-less new-surface write rejected):**
```
[SILENT] conformant multi-service partition 'svc-partition':
  service-layer nodes missing scan_id ..... 0   (must be 0)
  Service/Endpoint missing service_id ...... 0   (must be 0)
  distinct services in ONE scan_id ......... ['svc-billing', 'svc-web']   (service_id disambiguates)

[FIRE-A] framework.py emit-time (unbound collector; stamping deliberately does NOT paper over it):
  Service   [OK] SchemaConformanceError: Service: missing required properties ['service_id']
  Endpoint  [OK] SchemaConformanceError: Endpoint: missing required properties ['service_id']

[FIRE-B] DB NODE KEY constraint (raw collector_role write, validator bypassed):
  Service   (no scan_id)     [OK] ConstraintValidationFailed
  Service   (no service_id)  [OK] ConstraintValidationFailed
  Endpoint  (no scan_id)     [OK] ConstraintValidationFailed
  Image     (no scan_id)     [OK] ConstraintValidationFailed
  Observation (no scan_id)   [OK] ConstraintValidationFailed

  leaked malformed nodes: 0  (must be 0)
```

**Regression — no gate broken by the framework.py change or the store additions:**
```
$ python -m pytest tests/ -m "not neo4j" -q
59 passed, 17 deselected in 0.10s

$ python -m pytest tests/ -m neo4j -q
17 passed, 59 deselected in 1.68s
```

### Notes / seams left open
- The store's live write path (`system_store.py`) is already schema-native (`node_merge_cypher`/`edge_merge_cypher` built FROM `schema.json` node_key), so it supported the new labels with no change — my `write_upserts.cypher` templates are the human-readable Doc 4 companion kept in sync. No hand-written per-label write path was introduced (identity used to write = the NODE KEY the constraint enforces; they cannot drift).
- `service_id` is **not** forced onto `Dependency`/`Secret`/`ConfigItem` (Doc 21 §8.1 says those carry it "when service-scoped" — a future, separately-gated optional-property extension I am **not** authorized to make). `service_id_applies` returns False for them today, so nothing is silently widened.
- `CALLS_ENDPOINT` and `ROUTES_TO` carry the v4 traversal-condition seam (Doc 18 A), property unset in v2 — noted where written.
- The one `CALLS_ENDPOINT` edge is hand-drawn to exercise the store template; the deterministic channel-id **matcher** is `spine.correlate`, and the in-graph over/under-linking sweep for it is `spine.invariant-gates`' neo4j twin (skips until the correlator writes edges — now non-vacuous in `svc-partition` for that downstream unit).
- I did **not** claim pass — the orchestrator runs G-GRAPH-PARTITION itself. The output above is what I observed this session.

## Review verdict (REVIEWER — a different agent — appends; never the builder)
- [x] gate re-run GREEN (pasted)
- [x] fixture falsified: sabotaged → RED → restored → GREEN (Doc 12)
- [x] interface-contract + schema conformance holds (INTERFACES.md)
- [x] CHEAT CHECK: builder did NOT weaken the gate/fixture to pass (CLAUDE.md §1.5)
- verdict: **ACCEPT** (reason): G-GRAPH-PARTITION GREEN over a graph that genuinely holds the 4 new service-layer labels (svc-partition, 9 nodes); the gate goes RED then GREEN under falsification; framework.py stamping does not weaken enforcement; sibling INV-PART-SERVICE FIRE polarity still fires.

### Reviewer independent verification (claude-opus-4-8, a DIFFERENT agent than the builder) — 2026-07-01

Infra already up (`sentry-neo4j` healthy); graph populated: `svc-partition` present with all 9 nodes (2 Service, 1 Endpoint, 1 Image, 1 Observation, 1 CpgFile, 2 CpgMethod, 1 CpgCall) — so the gate's global scan_id sweep genuinely exercises the new service-layer surface, not an empty partition.

**1. Gate re-run — GREEN:**
```
$ ./.venv/bin/python -m pytest tests/test_graph_invariants.py -k partition -v
tests/test_graph_invariants.py::test_partition_keys_present PASSED       [ 33%]
tests/test_graph_invariants.py::test_framework_roundtrip_provenance_and_partition PASSED [ 66%]
tests/test_graph_invariants.py::test_malformed_write_missing_provenance_or_partition_rejected_by_constraint PASSED [100%]
======================= 3 passed, 8 deselected in 0.15s ========================
```

**2. Falsification (Doc 12 — a green gate counts only because it can go red).**
Corroborated first that a REAL `Service` write missing `scan_id` is rejected by the DB NODE KEY constraint (`Neo.ClientError.Schema.ConstraintValidationFailed`) — which is why the sweep must be probed with an unconstrained label. Injected one partition-less service-layer probe node into `sentry-system` (`CREATE (:ServiceFalsifyProbe {service_id:'svc-web', provenance:'declared'})`), sabotaging the INV-PART-SYS asserted fact:
```
$ ./.venv/bin/python -m pytest tests/test_graph_invariants.py -k partition -v   # SABOTAGED
>       assert sys_violations == 0, f"{SYSTEM_DB}: system node(s) missing scan_id"
E       AssertionError: sentry-system: system node(s) missing scan_id
E       assert 1 == 0
================== 1 failed, 2 passed, 8 deselected in 0.15s ===================
```
Restored (`MATCH (n:ServiceFalsifyProbe) DETACH DELETE n`; nodes-missing-scan_id back to 0, svc-partition intact at 9) → GREEN again:
```
$ ./.venv/bin/python -m pytest tests/test_graph_invariants.py -k partition -v   # RESTORED
======================= 3 passed, 8 deselected in 0.12s ========================
```
RED keyed off exactly the INV-PART-SYS assertion this unit's surface must satisfy; the sabotage was surgical (only the probe changed; the graph is byte-identical afterward: partitions `{cpg-patched:12, cpg-vuln:13, gold:2, p2-roundtrip:3, svc-partition:9}`, 0 leftover probes, 0 missing scan_id).

**3. Interface-contract + schema conformance (INTERFACES.md I2/I4, schema.json).**
Landed data is conformant: Service/Endpoint/Observation carry the **stamped** `service_id` (svc-web/svc-billing) — not a repeated literal (the fixture omits it in props); Image + all code nodes carry **none** (matches `service_id_applies`, which reads the label's declared props from schema.json, not a hardcoded list). All 5 new edges present with Doc 21 §9 provenance: `CALLS_ENDPOINT` inferred+`channel_id='POST /charge'`, `ROUTES_TO` proven, `SERVICE_IN_IMAGE`/`FILE_IN_SERVICE`/`EXPOSES_ENDPOINT` declared (I4). Full suites green:
```
$ ./.venv/bin/python -m pytest tests/ -m "not neo4j" -q   → 59 passed, 17 deselected
$ ./.venv/bin/python -m pytest tests/ -m neo4j -q          → 17 passed, 59 deselected
```

**4. CHEAT CHECK — no gate/fixture/invariant weakened (CLAUDE.md §1.5).**
- The gate file `tests/test_graph_invariants.py` has **zero** uncommitted changes and was last touched at P5 (`c689a7d`) — the builder did not edit its own immutable gate.
- `framework.py` diff (vs main) is additive only: `validate_node` is **unchanged** (required-props / node_key / provenance enforcement intact); the new stamp is `setdefault`-only and gated on `service_id is not None`, so an unbound collector's Service still fails validation (FIRE-A). Verified the sibling FIRE polarity still fires: `test_part_service_both_polarity_through_framework` PASSED — the stamping helper does not paper over a missing partition.
- `stores/system/write_upserts.cypher` is +66/-0 (companion templates only; the live write path is the schema-native `system_store.py`).
- No `service_id` was forced onto Dependency/Secret/ConfigItem (no silent schema widening).

## Debug log (only if escalated; debugger appends; bounded loop)
- iteration / failing assertion / fix / result:

## Approval (human only)
- approved_by / date / commit:

## [orchestrator] builder rc=1 @ 2026-07-01T22:21:51Z
Error: Reached max turns (40)

## [orchestrator] objective gate G-GRAPH-PARTITION pass=True (debug loops=0) @ 2026-07-01T22:21:51Z
...                                                                      [100%]
3 passed, 8 deselected in 0.15s

