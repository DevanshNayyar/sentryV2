# Spec — Composite flagship verdict over `sentry-fabric` (the S8 executor)

**Date:** 2026-07-10
**Status:** Spec A APPROVED + registered (2026-07-10); building B now.
**Sequence:** Spec B of two. Stacks on Spec A (needs a populated `osv-<scan_id>` snapshot).

## DESIGN UPDATE (2026-07-10, discovered during build) — PURL-NATIVE, not CPE

The existing composite verdict `verdict/reachable_vulnerable_dependency.py` (`run_verdict`/`evaluate`)
is fully built and runs over `sentry-fabric` AS `verdict_role` — **but its `.canon` half joins the
CPE spine** (`Cpe`/`AFFECTS`/`HAS_WEAKNESS`/`Cwe`), which is the P5 **gold seed**. Spec A's canon
refresh populates the **OSV/purl-native path** (`OsvVuln`/`AffectedRange`/`Cve`), with **no `Cpe`
nodes**. So the existing CPE verdict finds zero matches in an `osv-<scan_id>` snapshot — it does NOT
"work with A". Therefore Spec B is a **sibling purl-native composite verdict**, which is also what the
schema declares the **proven primary** join (`MATCHES_PURL`, gated by `G-GRAPH-PURL-MATCH`):
- **VULNERABLE** (`sentry-fabric.canon` @ `osv-<scan_id>`): dep version ∈ OSV `AffectedRange`
  `[introduced, fixed)` via `verdict/purl_match.py` (the gated predicate).
- **REACHABLE** (`sentry-fabric.live`): the vulnerable dep's module is imported/used — the
  `EXPORTS_MODULE` bridge (`Dependency→CpgModule`) exists in the scan partition. Module-level
  reachability (the library is actually used, not just declared — keeps an unused pinned dep SILENT).
  Full entrypoint→sink-function reachability needs a per-CVE sink catalog OSV does not provide; that
  remains the CPE/P5 path's stronger claim, out of scope here.
- **The ONE write** is the `Finding` into `sentry-system` AS `verdict_role`. The cross-store purl join
  is **COMPUTED, never stored** — Neo4j can't hold a relationship spanning two DBs (`Dependency` in
  system, `AffectedRange` in reference); this is the established precedent (`purl_match` /
  `G-GRAPH-PURL-MATCH`: "materializing `MATCHES_PURL` is the verdict's job" = computed at verdict
  time, not a stored edge). So §3 below's "materialize `MATCHES_PURL` edge" is superseded: write the
  Finding only.
- New module `verdict/reachable_vulnerable_dependency_purl.py`; the existing CPE verdict is left
  untouched (its gold gates stay green). New gate `G-FABRIC-FLAGSHIP-PURL-E2E`.

## 1. Context & goal

Once a scan persists its system graph (`_maybe_persist` → `sentry-system`) and refreshes canon
(Spec A → `sentry-reference @ osv-<scan_id>`), run the flagship join **over the composite
`sentry-fabric`** and write a real `Finding`. This is the **"S8" executor the gate registry
explicitly defers**: `G-GRAPH-PURL-MATCH` states the purl-native join "is NOT a stored `MATCHES_PURL`
edge... materializing `MATCHES_PURL` is the verdict's job at S8 (`verdict_role`)." It is the first
live use of `verdict_role`'s DB-enforced Wall write, and it is what makes `sentry-fabric` earn its
name — the dual-graph join as one composite read.

**Already built and gold-gated (reused unchanged):**
- `sentry-fabric` composite DB + aliases `.live → sentry-system`, `.canon → sentry-reference`
  (`infra/init/05_composite_database.cypher`).
- `verdict_role`/`verdict_user` — reads both graphs via the composite, may write ONLY `Finding` (+
  join edges) into `sentry-system` (`infra/init/06_rbac_roles.cypher`). `G-RBAC-WALL` proves
  `narrator_role` cannot.
- `verdict/purl_match.py` — the version-range containment predicate (half-open `[introduced, fixed)`,
  PEP440 ordering; `provenance = proven` if orderable else `inferred`). Gated by `G-GRAPH-PURL-MATCH`.
- Reachability over the graph (the `EXPORTS_MODULE` bridge) — gated by `G-GRAPH-REACH`.
- `scripts/populate_verdict.sh` — the current MANUAL gold-seed materialization AS `verdict_role`. Part
  B generalizes this into a live pipeline step.

## 2. The Wall / discipline

FIRE/SILENT is entirely `purl_match` + reachability (deterministic Python/Cypher) — no LLM, no prose.
The write is the ONE sanctioned Wall write, DB-enforced by `verdict_role`. Additive and fail-silent:
the in-memory verdict path is untouched; a missing composite/driver never fails a scan. No
`schema.json` change (`MATCHES_PURL`, `Finding`, `reference_snapshot_id` all exist).

## 3. Pipeline placement (a 3rd additive, fail-silent, DB-gated step)

```
run_verdicts (in-memory, UNCHANGED)
_maybe_persist(graph)             → sentry-system                       AS collector_user
_maybe_refresh_canon(ctx)         → sentry-reference @ osv-<scan_id>    AS reference_refresh_user   (Spec A)
[NEW] _maybe_fabric_flagship(ctx) → READ sentry-fabric; WRITE Finding + MATCHES_PURL → sentry-system  AS verdict_user
```

Runs **last** (depends on both prior writes). `SENTRY_FABRIC_VERDICT`-gated (**default ON**; local,
no network). Best-effort; never fails a scan.

## 4. The executor (`collectors/fabric_flagship.py`, NEW)

Mirrors `populate_verdict.sh`, parameterized by the live `scan_id` / `osv-<scan_id>`:

1. **READ over the composite** (AS `verdict_user`, one fabric transaction): from `.live`
   (sentry-system) this scan's `Dependency` facts (`purl, ecosystem, name, version`) **+ the
   reachability signal** (`EXPORTS_MODULE` bridge → reachable module — the same reachability
   `G-GRAPH-REACH` proves); from `.canon` (sentry-reference @ `osv-<scan_id>`) the `AffectedRange`
   rows (+ `OsvVuln`/`Cve` via `AFFECTS_RANGE`/`ALIASES_CVE`). Reuses `purl_match.py`'s Dependency
   read query for the `.live` side.
2. **DECIDE** (deterministic Python): `purl_match` — version ∈ `[introduced, fixed)` — **AND** the
   reachability gate. `provenance` = proven/inferred per `purl_match`.
3. **WRITE** (the ONE sanctioned write, AS `verdict_user`): for each firing match, `MERGE` a
   `MATCHES_PURL` edge (`Dependency → AffectedRange`, materialized at verdict time) + `CREATE` a
   `Finding` in `sentry-system` with `reference_snapshot_id = osv-<scan_id>`. Patched/unreachable →
   no write (SILENT).

Add `_maybe_fabric_flagship(ctx)` + `verdict_driver_from_env()` to the driver, and
`ScanResult.fabric_findings`.

## 5. What Spec A unblocks for free

`G-GRAPH-PURL-MATCH` (registered, skipped) lights up once Spec A populates the OSV snapshot — no new
test authoring. `G-GRAPH-REACH`/`-PIN`/`-BRIDGE` continue to hold over their gold seed.

## 6. New both-polarity gate (§1.4, owner-registered)

`G-FABRIC-FLAGSHIP-E2E` (neo4j): persist a system graph with a **reachable** `Dependency` at a
vulnerable version + refresh canon with the matching advisory @ `osv-<scan_id>`, run the executor AS
`verdict_user`.
- **POSITIVE:** reachable + in-range → a `Finding` (+ `MATCHES_PURL`) in sentry-system, queried back → FIRES.
- **TWO NEGATIVES:** patched version (`== fixed`, half-open excludes) → no Finding; **and**
  in-range-but-unreachable → no Finding (SILENT) — both discriminators proven.
- **Falsifiable:** break the snapshot pin / delete the materialization → RED. Prove RED→GREEN.
- Exercises the full `verdict_user` RBAC write path.

## 7. Non-goals

Cross-service twin (`xservice_reachable_vulnerable_dependency`) and the CPE fallback join
(`MATCHES_CPE`) remain follow-ons. OSV/`MATCHES_PURL` is the proven primary.

## 8. Open items to confirm during planning (after Spec A lands)

- Whether the composite READ is one `sentry-fabric` transaction (`USE sentry-fabric.live` /
  `.canon`) or two constituent reads stitched in Python — pick the simplest that keeps the read a
  genuine composite.
- Whether the `Finding` write goes to `sentry-system` directly or over `sentry-fabric.live` (both are
  granted to `verdict_role`).
- Reuse vs. adapt the reachability query from the P5 graph flagship (`test_graph_invariants.py`).
