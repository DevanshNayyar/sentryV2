# SKILL: docker-graph-env

**When to use:** bringing up / verifying the Neo4j data-plane environment (Doc 3) before any graph gate. The stack is `restart: "no"` (parked by default), so it must be brought up on demand — this is the first step of any `-m neo4j` run.

**Gate it must pass:** Phase-0 smoke + G-RBAC-WALL — `pytest tests/test_graph_invariants.py -k rbac`. Provisioning is correct when the init container exits 0 (databases → constraints → composite → RBAC roles → users) and the narrator write is rejected while the sanctioned role's write succeeds.

**References:** `scripts/bootstrap.sh` (up + wait-for-init + run gates), `infra/docker-compose.yml`, `infra/init/*.cypher` (ordered provisioning), Doc 3. See also [[neo4j-dev-env-cpu]], [[loop-harness]], [[rbac-writer-role-privileges]].

## Procedure
1. Use `./scripts/bootstrap.sh` (not a bare `up -d`): it brings up the stack, WAITS for the one-shot init container exit (its exit code IS the provisioning verdict), then runs the structural + RBAC gates so you see the Wall stand up.
2. Physical DB names are dash-separated (`sentry-system`/`-reference`/`-version`/`-fabric`); backtick-escape them in Cypher, pass them bare to `cypher-shell -d` / the driver `database=`.
3. Confirm the composite `sentry-fabric` exposes `live` (→ system) and `canon` (→ reference) for the cross-store verdict read.
4. After the gates, `docker compose -f infra/docker-compose.yml stop` to park it (CPU relief on a laptop, see [[neo4j-dev-env-cpu]]). Avoid needless `down -v` re-provisions — reuse existing data.
5. If `-m neo4j` tests SKIP, the DB is probably just stopped — `up -d` it; the fixtures skip cleanly when no bolt connection is present.

## Pitfalls
- Bare `docker compose up -d` without waiting for the init container — gates run against a half-provisioned graph and flake.
- Using underscores in physical DB names (Neo4j forbids them) or the reserved `system` alias prefix for a user DB.
- Assuming the stack is already up — it is `restart: "no"`; a reboot leaves it down by design.
- Hand-rolling provisioning instead of the ordered `infra/init/*.cypher` — drift from the locked contract.
