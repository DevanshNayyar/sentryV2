# Plan #4 — Persistence: Findings as first-class nodes + live persist gate

_Created 2026-07-07. Execution: **fleet (Wall-side, needs Neo4j)**. Gate-first. Parallel with #3, #5._

## Final result (definition of done)
- After `SENTRY_PERSIST=1 sentry scan <repo>`, the `sentry-system` DB holds a **`Finding` node per
  verdict finding**, carrying its schema identity + provenance, tied to the evidence it was computed
  over (the sink `CpgCall` / method already in the persisted graph). Today only the *graph* persists;
  the verdict outputs do not.
- A Cypher query returns the persisted findings for a scan, joined to their taint path.
- New both-polarity round-trip gate GREEN + falsified + approved.
- The **existing** `G-PERSIST-ROUNDTRIP-E2E` (graph round-trip) is registered + approved (closes the
  scan-persistence PR), and a **live scan→persist E2E gate** certifies the full wiring.
- Additive + fail-silent: a scan still runs with zero infra (no-DB gates intact).

## The RED gate(s) I author (before any build)
1. **Register** the built `G-PERSIST-ROUNDTRIP-E2E` (green + falsified in the scan-persistence track).
2. **New:** `G-PERSIST-FINDING-ROUNDTRIP-E2E` (neo4j) — both-polarity:
   - a captured CPG whose verdict **FIRES** → persisting it writes exactly one `Finding` node with
     the correct NODE KEY / partition / provenance **and** an edge linking it to its evidence node;
     re-persist is idempotent (NODE KEY, no dup).
   - a **clean** captured CPG (verdict SILENT) → persists **zero** `Finding` nodes.
   - **Falsification:** drop the Finding-write step → the FIRE side goes RED (0 ≠ 1).
3. **New:** `G-PERSIST-SCAN-E2E` (neo4j, live) — a real `SENTRY_PERSIST=1 sentry scan` of the Java
   Tier-2 gold repo persists graph **and** at least one `Finding` node queryable by scan_id.

## Build steps (fleet, `--neo4j`)
1. **SPIKE (human, gate-authoring):** confirm the `Finding` node contract in `schema.json` — identity
   key, required props, partition (`scan_id`), provenance derivation — and **which edge** attaches a
   Finding to its evidence (schema `relationships`; if none is declared, that is a §2 schema-extension
   decision, flagged — do NOT widen silently). Author the gates + expected Finding shape.
2. **I author** the RED gates + fixtures; register them.
3. **Fleet unit** `persist.findings`: builder extends `collectors/graph_persist.py` — after
   `run_verdicts`, map each `Finding` (driver verdict output) → a `framework.Node` with the schema
   identity + the verdict's own provenance, plus the evidence edge; write via the **certified**
   `system_store.write_batch` (AS collector_user), additive + fail-silent, `SENTRY_PERSIST`-gated.
   No new write path — reuse the certified batch writer.
4. **Independent reviewer** falsifies (drop Finding write → RED).
5. **Live:** `SENTRY_PERSIST=1 sentry scan ./VulnerableApp-master`; run the queryable-Finding Cypher.
6. **Human:** approve all three gates; close scan-persistence.

## Guardrails
- Wall/§0: `graph_persist` writes **facts** the verdict already computed — it never re-decides.
  A persisted `Finding` is the immutable verdict crossing the Wall, written as `collector_user`.
- §3: every persisted node carries provenance + identity + `scan_id` partition. Finding provenance =
  the verdict output's provenance (already deterministic), never a fresh judgement.
- If the evidence edge (Finding→CpgCall/method) is not in `schema.json`, STOP — that is the §2
  extension procedure (human), not a silent widen inside the collector.
- Bring infra up with `./scripts/bootstrap.sh`; gates run `.venv/bin/python -m pytest`, paste output.

## Starter prompt (paste to launch this session)
> Read `docs/superpowers/plans/2026-07-07-gap4-persist-findings.md`, `BUILD_STATE/SCAN_PERSISTENCE_RESUME.md`,
> and `collectors/graph_persist.py`. Branch off `scan-persistence` as `gap4-persist-findings`. Goal:
> persist verdict Findings as first-class `Finding` nodes in `sentry-system`, tied to their evidence,
> additively + fail-silent. The RED gates (`G-PERSIST-FINDING-ROUNDTRIP-E2E`, `G-PERSIST-SCAN-E2E`) and
> fixtures are already authored + registered. Bring up infra (`./scripts/bootstrap.sh`), run the gates
> RED, then extend `graph_persist.py` to write Finding nodes via the certified `system_store.write_batch`
> until GREEN. Do NOT edit `tests/`, `gate_registry.yaml`, or `schema/` — if the Finding→evidence edge
> is missing from the schema, STOP and flag it as a §2 extension for the human. Run gates through
> `.venv/bin/python -m pytest`, paste output, confirm no-DB suite still green, then a live
> `SENTRY_PERSIST=1 sentry scan`. Stop for human approval — never approve or register yourself.
