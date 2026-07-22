# SKILL: dataplane-collector-verification

**When to use:** proving ANY new data-plane capability (a collector, a verdict, a finding type) is real — the BOTH-POLARITY discipline (CLAUDE.md §1.4). Every P6 capability arrives this way: a known-bad fixture that must FIRE and a known-safe fixture that must stay SILENT, plus the gate run with pasted output.

**Gate it must pass:** the capability's own gate — e.g. G-FIXTURE-POLARITY (`pytest tests/test_fixture_polarity.py`), and the in-graph invariant for that capability (G-GRAPH-PROVENANCE / G-GRAPH-REACH / etc.). One side alone proves nothing — a positive-only test passes a query that always fires.

**References:** Doc 11 (fixtures + oracle), Doc 12 (verification harness), `tests/test_fixture_polarity.py`, `fixtures/<case>/expected.json`, `oracle/reachability_oracle.py`. See also [[loop-harness]], [[neo4j-ingestion]], [[sentry-v2-architecture]].

## Procedure
1. Author the fixture pair: a `FIRE` case (the vulnerability present and triggerable) and a `SILENT` case (the true negative), each with an `expected.json` declaring the expected verdict and the invariant it maps to (INV-…-POS / INV-…-NEG).
2. Ensure the SILENT case is silent for the RIGHT reason (e.g. the dependency/CVE are present, only the sink is unreachable) — a silence from missing data is a false negative, not a true negative. Assert that explicitly.
3. Run the gate and PASTE the real output this session. If a check cannot run (no Neo4j), say so and run what you can — never claim a pass you did not observe (§1.3).
4. Falsify: confirm the gate goes RED when the asserted fact is removed (delete the Finding / break the fixture), then GREEN when restored. A gate that cannot fail proves nothing.
5. Stop on green and await human approval — the loop never auto-advances a phase ([[loop-harness]]); approval is the human's.

## Pitfalls
- A positive-only fixture (no SILENT twin) — a query that always fires would pass it.
- Weakening a fixture, a gate, or a contract to get green — the methodology is the product's credibility; change the code, not the gate.
- Marking a failing test `xfail` / `skip` to fake green — a no-op pass is a false green.
- Claiming "tests pass" without pasted output from THIS session — a protocol violation.
