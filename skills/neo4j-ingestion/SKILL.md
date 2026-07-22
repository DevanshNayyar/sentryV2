# SKILL: neo4j-ingestion

**When to use:** writing collector facts into `sentry-system` (the per-scan live graph) idempotently and conformantly. Every collector (P2–P6) ends here: it produces a validated batch, the store layer MERGEs it.

**Gate it must pass:** G-GRAPH-PROVENANCE + G-GRAPH-PARTITION — `pytest tests/test_graph_invariants.py -k "provenance or partition"`. A conformant write round-trips; a malformed write is rejected by a constraint; a re-write does not duplicate (NODE KEY idempotency).

**References:** `collectors/framework.py` (`emit_node`/`emit_edge`/`validate_node`/`validate_edge`/`batch`), `stores/system/write_upserts.cypher` (the parameterized MERGE templates, run as `collector_role`), `collectors/system_store.py`, `scripts/populate_system_roundtrip.sh`. See also [[provenance-enforcement]], [[cpg-adapter-normalization]].

## Procedure
1. Build records in a `Collector` subclass via `emit_node(label, props)` / `emit_edge(...)`. The framework validates against the frozen `schema.json` FIRST — a non-conformant record (unknown label, missing required prop, bad provenance, absent node-key) never enters the batch.
2. Let the framework stamp the partition: `scan_id` is set automatically (and `commit_sha` where the label requires it). A collector for scan S writes only `scan_id = S`.
3. Map each validated payload 1:1 onto the parameterized MERGE template in `write_upserts.cypher`. Writes are MERGE-on-NODE-KEY (e.g. `MERGE (d:Dependency {scan_id, purl})`), so re-running is idempotent — never `CREATE`, never a random id.
4. Set every property the template `SET`s, including `provenance` at write time ([[provenance-enforcement]]). Run as `collector_role` (it owns the system write surface; it cannot write reference/version).
5. Round-trip verify: re-read by key and confirm node AND edge landed with the expected provenance/partition; a second run must not change counts.

## Pitfalls
- `CREATE` instead of `MERGE`, or a random id instead of the natural key / `uid` — re-scans duplicate.
- Writing a label/edge/property not in `schema.json` — schema-conformance defect; the validator (or the DB constraint) must reject it, not silently widen the schema.
- Setting `provenance` after the fact or omitting it — the existence constraint rejects it; provenance is load-bearing in the verdict.
- Crossing the partition (writing another scan's `scan_id`, or a cross-scan edge) — breaks isolation.
