# Doc 12 — Verification Harness & Gate Registry

| Field | Value |
|---|---|
| **Document** | 12 — Verification Harness & Gate Registry |
| **Tier** | 3 — Proving |
| **Status** | DRAFT FOR REVIEW |
| **Conforms upward to** | `SENTRY_V2_DESIGN.md` (§12.2 the gate), `CLAUDE.md` (Doc 16 §1, §5) |
| **Depends on** | Doc 11 (fixtures + oracle it asserts), Doc 1 (`schema.json` it validates), Doc 3 (constraints it complements) |
| **Companion files** | `gate_registry.yaml`, `tests/*.py`, `pytest.ini` |
| **Verified** | full gate run this session: **13 passed, 8 skipped** (no DB); falsification confirms it can go **red** (output in §5) |
| **Repo path** | `docs/process/12_VERIFICATION_HARNESS.md` |

> **How Claude Code must use this document.** This is the gate the loop (Doc 13) runs and CLAUDE.md mandates. It is fixed. Your code changes until it passes; the gate, the fixtures, and the invariants do not move to accommodate your code. A green gate is the only evidence of done that counts — and a green gate counts only because the gate can also go red (§5). Paste real gate output into every report.

---

## 1. What the gate is

The verification harness is a `pytest` suite that turns "expected vs actual" into a binary pass/fail the loop can branch on. It is the deterministic judge in the build-loop discipline: no phase is done until its gate runs green and a human approves (CLAUDE.md §1). The gate asserts two different kinds of thing, in two layers.

## 2. Two layers of gate

### 2.1 Structural / schema layer (runs with no database)

These always run — in CI, on a laptop, in a headless loop iteration — because they need nothing but the repo:

- **`G-SCHEMA-WELLFORMED`** (`test_schema_conformance.py`) — `schema.json` is internally consistent: every node has a `node_key` and a declared `database`; every node/edge provenance is within the enum; every relationship's `from`/`to` is a defined label; the bridge and the four zero-rows-without edges exist; all nine invariants are declared. This is the structural enforcement behind Doc 1.
- **`G-FIXTURE-POLARITY`** (`test_fixture_polarity.py`) — the AST reachability oracle (Doc 11) FIRES on the known-bad fixture and stays SILENT on the known-safe fixture. Both polarities required.
- **`G-INVARIANT-COVERAGE`** (`test_registry_coverage.py`) — every invariant declared in `schema.json` is covered by at least one gate in `gate_registry.yaml`. You cannot add an invariant without also adding a gate for it.

### 2.2 Graph / fact layer (requires the `infra/` stack)

These assert facts on a *populated* graph and need Neo4j up. They carry the `neo4j` marker and **skip cleanly when no bolt connection is present**, so their absence never turns the runnable subset red:

- **`G-GRAPH-PROVENANCE` / `G-GRAPH-PARTITION`** — provenance present-and-in-enum on every node/edge; partition keys present (`scan_id` on system, `snapshot_id` on reference).
- **`G-GRAPH-BRIDGE`** — the `EXPORTS_MODULE` bridge resolves `pyyaml@5.3.1 → yaml` on the gold graph (without it the join returns zero rows).
- **`G-GRAPH-REACH`** — the production verdict query FIRES on the vulnerable graph and stays SILENT on the patched graph — the in-graph counterpart of the AST oracle.
- **`G-GRAPH-PIN`** — every `Finding`'s `reference_snapshot_id` resolves to a `Snapshot`.
- **`G-RBAC-WALL`** — a connection as `narrator_role` (the LLM role) cannot write to `sentry-system`/`sentry-reference`; the write raises an authorization error. The Wall at the privilege layer, tested.

## 3. Why both layers exist (structural pass ≠ fact true)

A structural pass means the *shapes* are right; it does not mean the *facts* are true. A collector can write a schema-valid but false edge — a `RESOLVES_TO` to the wrong method, an `EXPORTS_MODULE` that connects the wrong module — and every structural check still passes. Only the graph/fact layer, asserting the both-polarity verdict on a populated graph, catches that. Conversely the graph layer assumes a valid shape. The two layers are complementary and **both are required** — the same conclusion Docs 1 and 2 reach from the schema and semantics side. This is not redundancy; it is the difference between "well-formed" and "correct."

## 4. The gate registry

`gate_registry.yaml` is the authoritative list of gates. Each entry records the test **selector** (what the loop targets), the schema **invariants** it covers, its **marker** (when it runs), and its **pass criterion**. The registry is what `G-INVARIANT-COVERAGE` checks against the schema, and what Doc 13's `loop.sh` is pointed at via a gate selector per phase. Adding a capability means adding its gate here and its fixture in Doc 11 — the registry and the corpus grow together.

## 5. Verified this session (and why a green gate counts)

The runnable subset was executed:

```
13 passed, 8 skipped in 1.05s
```

— the 13 structural/polarity/coverage tests green, the 8 graph tests skipped cleanly (no bolt connection), exactly as designed. But a gate that only ever passes proves nothing. The gate was **falsified** to confirm it discriminates: with the safe fixture sabotaged to call `yaml.load`, the polarity gate flips to red —

```
[PASS] vulnerable expected=FIRE    actual=FIRE    INV-REACH-POS
[FAIL] patched    expected=SILENT  actual=FIRE    INV-REACH-NEG
ORACLE RESULT: POLARITY MISMATCH        (exit 1)
```

— and returns to green when the fixture is restored. **This is what makes a passing gate meaningful:** it can fail, and it fails for the right reason. A gate that cannot go red is not a gate.

## 6. Defense-in-depth with the database constraints

The `NODE KEY` and existence constraints (Doc 3 §5) are the **first** line — they reject malformed writes at the engine layer before they land. The gate is the **second** line — it catches what constraints structurally cannot: an enum *value* drifting outside the allowed set, a valid-but-false fact, a missing both-polarity discrimination. A finding that passes the constraints can still fail the gate, and that is the point: the database guarantees shape, the gate guarantees truth.

## 7. Running it

```bash
pytest -m "not neo4j"      # structural subset — runs anywhere, no services
pytest                      # full gate — requires: docker compose -f infra/docker-compose.yml up -d
pytest tests/test_fixture_polarity.py -q    # a single gate by selector (what loop.sh targets)
```

The loop (Doc 13) invokes a gate by its registry selector each iteration and branches on the exit code. CLAUDE.md §1.3 requires the real output be pasted into the report — never a claim of "passing" without it.

## 8. Crosswalk

| This document | Design | Other docs |
|---|---|---|
| The deterministic gate | §12.2 | CLAUDE.md §1, Doc 13 (caller) |
| Both-polarity fact assertion | §12.3 | Doc 11 |
| Structural vs fact layers | §5.1, §8.6 | Doc 1, Doc 2 |
| Constraints as first line, gate as second | §12.1 | Doc 3 §5 |
| Invariant coverage enforced | §12.2 | Doc 1 §10 |

---

*End Doc 12. With 16/13/11/12 in place, the build has its operating contract, its bounded loop, its proving ground, and its gate — and the gate is demonstrated to pass when correct and fail when not. The next tier builds the stores (Docs 4–6) and collectors (Docs 7–10) against this gate, from their first line.*
