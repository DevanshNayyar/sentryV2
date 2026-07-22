# Scan Persistence — RESUME (built 2026-07-07)

**Status: BUILT + both-polarity GREEN + falsified + 342-no-db-regression-clean. Committed `6a8a39c` on branch `catalog-breadth-fleet`. AWAITING human §2 gate registration + approval.**

## What this is
Every `sentry scan` now ALSO lands its correlated graph in the `sentry-system` Neo4j DB, so the
repo + its vuln taint paths are durably **queryable** (not just an in-memory Finding). Persistence
is **additive**: the in-memory verdict path is unchanged (a scan still runs with zero infra — no-db
gates/CI intact); when Neo4j is up the graph is written too. Approach A (persist-when-reachable).

## The pieces (commit `6a8a39c`)
- `collectors/graph_persist.py` (NEW): `graph_to_batch` (GraphHandle view-dicts -> framework
  Node/Edge, deduped by NODE KEY == what MERGE does) + `persist_graph` (reuses the CERTIFIED
  `system_store.write_batch`, idempotent, AS collector_user) + `collector_driver_from_env`.
- `dispatch/driver.py`: extracted `graph_for_captured_cpg` (behavior-preserving); added
  `ScanResult.persisted`; added `_maybe_persist` (fail-silent, `SENTRY_PERSIST`-gated, best-effort —
  NEVER fails a scan) called from `scan()`.
- `dispatch/cli.py`: `"persisted"` in the JSON output.
- `tests/test_graph_persist_roundtrip_e2e.py` (NEW, neo4j): the gate `G-PERSIST-ROUNDTRIP-E2E`.
- `tests/test_scan_persist_wiring.py` (NEW, no-db): fail-silent + env-gate contract.

## Proven this session
- Round-trip gate GREEN as collector_user; **falsified** by dropping FLOWS_TO -> RED (18!=19).
  Closes the P4 open risk "edges not round-trip-verified".
- Full no-db suite **342 passed / 2 skipped** (was 339; +3 wiring tests, zero regressions).
- Live `sentry scan ./VulnerableApp-master` (58s): persisted **12213 nodes / 18874 edges** to
  sentry-system (14558/19188 view -> deduped by NODE KEY). SQLi taint into
  `org.springframework.jdbc.core.JdbcTemplate.query` is queryable.

## AWAITING YOU (human §2, not the agent)
1. **Register** `G-PERSIST-ROUNDTRIP-E2E` in `gate_registry.yaml` — snippet in scratchpad
   `persist_registry_snippet.yaml` (reproduced below). runs_without_db: false (needs the stack).
2. **Approve** the increment.

## Query the vuln (Neo4j Browser: http://localhost:7474, db `sentry-system`)
Login neo4j / sentry_admin_changeme (or collector_user / collector_pw_changeme, read-only).
```cypher
// SQLi: user-controlled data reaching a SQL sink, by vulnerable method
MATCH (src:CpgCall)-[:FLOWS_TO]->(sink:CpgCall)<-[:CONTAINS_CALL]-(m:CpgMethod)
WHERE sink.method_full_name STARTS WITH 'org.springframework.jdbc.core.JdbcTemplate.query'
RETURN DISTINCT split(m.full_name,':')[0] AS vulnerable_method, sink.code AS sink_call
ORDER BY vulnerable_method;
```

## Follow-ons (not built)
- A `sentry scan -> persists` live E2E gate (Joern+Neo4j) to certify the WIRING end-to-end (the
  round-trip gate certifies the WRITE core; `test_scan_persist_wiring` covers fail-silent).
- Persist Findings as first-class `Finding` nodes tied to the graph (currently findings are the
  in-memory verdict output; the GRAPH they were computed over is what persists). Related:
  [[param-source-taint-track]], [[java-tier2-taint-built]].
