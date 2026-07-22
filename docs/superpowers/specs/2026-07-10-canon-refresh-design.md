# Spec — Scan-driven OSV canon refresh (populate `sentry-reference`)

**Date:** 2026-07-10
**Status:** design approved (brainstorming), pending written-spec review → writing-plans
**Sequence:** Spec A of two. Spec B (`2026-07-10-fabric-flagship-verdict-design.md`) stacks on this,
built only AFTER this ships green + both-polarity + owner-approved (CLAUDE.md §1, blocking gates).

## 1. Context & goal

`sentry-reference` (the CVE/CPE/OSV canon) currently holds only the 1-CVE P5 gold seed (1 each of
`Cve`/`Cwe`/`Cvss`/`Cpe`/`OsvVuln`/`AffectedRange` — the pyyaml record). Every `sentry scan` should
**additively** refresh the canon for the dependencies it found, so a repo's known-vulnerable deps
become durably Cypher-queryable canon and the dependency-CVE flagship join over `sentry-fabric` has
real data to join against.

The ingester already exists and is gold-gated: `collectors/osv_scan.py` normalizes osv-scanner JSON
into the exact reference shape (`OsvVuln`/`AffectedRange`/`Cve` + `AFFECTS_RANGE`/`ALIASES_CVE`),
partitioned on `snapshot_id`, `provenance='declared'`, `reference_layer='structured_spine'`, with a
deterministic `AffectedRange.uid`. `reference_refresh_user`/`reference_refresh_role` is canon's only
writer (`GRANT WRITE ON sentry-reference`). **The only missing piece is the live fetch + write** —
today `osv_scan` is fed a static committed `fixtures/osv_gold/vuln.json`.

**Decided approach (owner, 2026-07-10):**
- Route **A** — osv-scanner CLI → `osv_scan` ingester (osv-scanner is installed at
  `/opt/homebrew/bin/osv-scanner`; it queries the OSV.dev API for us).
- Coupling **A** — feed osv-scanner the scan's own CycloneDX SBOM (one dependency source of truth;
  the canon cannot disagree with the system graph).
- Snapshot **A** — per-scan immutable snapshot `snapshot_id = "osv-<scan_id>"`.
- SBOM generation **folded in** — wire the documented-but-unwired `syft <root>` step so real repos
  (which ship lockfiles, not CycloneDX SBOMs) get `:Dependency` nodes AND an osv-scanner input.

## 2. The Wall / discipline (CLAUDE.md §0/§1)

This is **inside** the Wall (it writes canon facts) — gate-first, both-polarity, owner-approved; it
is NOT the GraphRAG track's outside-the-Wall exception. Guarantees:

- Runs **after** `run_verdicts`; the in-memory verdict path is untouched (a scan still runs with zero
  infra — the no-db gates and CI depend on this).
- Writes **only reference facts**, never a `Finding`. `osv_scan` already refuses to "grade its own
  homework" — the dependency↔advisory join stays the verdict's job across the Wall (Spec B).
- **No `schema.json` change, no `schema_version` bump** — every label/edge already exists.
- Best-effort and **fail-silent**: nothing here may ever fail a scan.

## 3. Architecture & data flow

```
sentry scan <repo>
  resolve_target → ctx(scan_id, root)
  [NEW] _generate_sbom(ctx): syft <root> -o cyclonedx-json > <root>/sbom.json   (if absent & syft present)
  inventory → route → collect_and_correlate
       └ dependency_collector reads <root>/sbom.json → :Dependency nodes        ← now populated on real repos
  run_verdicts                        (UNCHANGED — in-memory, DB-independent)
  _maybe_persist(graph)               (existing: system graph → sentry-system  AS collector_user)
  [NEW] _maybe_refresh_canon(ctx)     (SBOM → osv-scanner → osv_scan.collect(snapshot="osv-<scan_id>")
                                        → write to sentry-reference  AS reference_refresh_user)
```

One syft SBOM feeds **both** the dependency collector (system side) and osv-scanner (reference side).

## 4. Components (one concern per file)

- **`collectors/sbom_generate.py`** (NEW) — `generate_sbom(root) -> str | None`. Wraps syft as a LIVE
  tool (like `drive_joern`): runs `syft <root> -o cyclonedx-json`, writes `<root>/sbom.json`, returns
  the path or `None`. Fail-silent: syft missing / non-zero / timeout → `None` → honest absence (the
  current no-SBOM behavior). Bounded timeout.
- **`collectors/canon_refresh.py`** (NEW) — mirrors `collectors/graph_persist.py`:
  - `reference_refresh_driver_from_env()` — a Neo4j driver authenticated as `reference_refresh_user`
    (mirror of `graph_persist.collector_driver_from_env`). Returns `None` if the backend is
    parked/absent.
  - `refresh_canon(driver, scan_id, sbom_path) -> dict | None` — runs
    `osv-scanner --format json --sbom <sbom_path>` (LIVE tool, bounded timeout), passes the JSON to
    `osv_scan.collect(json, snapshot_id="osv-"+scan_id)`, and writes the framework batch via
    `system_store.write_batch(driver, batch, database="sentry-reference")` (schema-driven
    MERGE-on-NODE-KEY — already writes reference labels). Returns
    `{"osv_vulns","ranges","cves","snapshot_id"}` or `None`.
- **`dispatch/driver.py`** (EDIT) — add `_generate_sbom(ctx)` into the `_resolve_sbom` path; add
  `_maybe_refresh_canon(ctx)` (fail-silent, `SENTRY_REFRESH_CANON`-gated) called from `scan()` beside
  `_maybe_persist`; add `ScanResult.canon_refreshed` (the `refresh_canon` summary or `None`).
- **`dispatch/cli.py`** (EDIT) — add `"canon_refreshed"` to the JSON output.

## 5. Identity / partition / provenance

Handled entirely by the existing `osv_scan` emitter — no new normalization. `snapshot_id =
"osv-<scan_id>"` on every node/edge; `scan_id` stripped (reference partitions on `snapshot_id`);
`provenance='declared'`, `reference_layer='structured_spine'`; `AffectedRange.uid` deterministic so
re-scans MERGE idempotently. `system_store.write_batch` MERGEs on each label's NODE KEY from
`schema.json`, so a re-scan never duplicates.

## 6. Configuration

- `SENTRY_REFRESH_CANON` — **default ON** (mirrors `SENTRY_PERSIST`); `0/false/no` skips the whole
  step. **Note:** default-on means each scan makes an outbound OSV.dev call via osv-scanner.
- Bounded timeouts on both `syft` and `osv-scanner` subprocess runs — a slow/offline OSV never adds
  scan latency; it fail-silently skips.

## 7. Error handling / failure modes

Every failure mode returns `None` and never raises into `scan()`:
- syft absent / errors → no SBOM → dependency_collector sees honest absence → no canon (SILENT).
- osv-scanner absent / offline / timeout → no refresh.
- reference backend parked / driver absent → honest skip.
- present-but-empty osv-scanner result (all deps patched) → `osv_scan` emits no vuln facts (SILENT).
All log a one-line stderr note (mirroring `_maybe_persist`); the scan still returns its findings.

## 8. Testing — both-polarity, gate-first (CLAUDE.md §1.4)

1. **No-DB wiring gate** `tests/test_canon_refresh_wiring.py` (`runs_without_db: true`) — mirrors
   `test_scan_persist_wiring.py`. Asserts: reference backend absent → `scan()` succeeds, findings
   unchanged, `canon_refreshed is None`; `SENTRY_REFRESH_CANON=0` → step skipped; syft absent → no
   crash. No Neo4j, no network (osv-scanner/syft neutralized).
2. **Neo4j both-polarity round-trip gate** `G-CANON-REFRESH-ROUNDTRIP-E2E`
   (`tests/test_canon_refresh_roundtrip_e2e.py`, `marker: neo4j`, `runs_without_db: false`) — uses
   **committed osv-scanner JSON captures** (extend `fixtures/osv_gold/`) so it needs no network
   (osv-scanner is a LIVE tool neutralized at gate time, like `drive_joern`).
   - **POSITIVE:** the vuln capture → `OsvVuln`/`AffectedRange`/`Cve` written to `sentry-reference`
     under `osv-<scan_id>` **AS `reference_refresh_user`**, queried back → present (FIRES).
   - **NEGATIVE:** the safe/empty capture → no vuln facts under that snapshot (SILENT).
   - **Falsifiable:** drop a node from the write (or corrupt the `snapshot_id`) → RED. Prove RED→GREEN.
3. **Unblocked for free:** `G-GRAPH-PURL-MATCH` is registered but skipped "until the reference-refresh
   loader populates the OSV snapshot." Confirm in planning whether its skip is lifted by this loader
   or by a gate-local OSV fixture; either way this spec is what satisfies its stated precondition.

**Gate registration is the owner's act (§2).** The build adds only `collectors/*` + `dispatch/*`
wiring; the owner registers `G-CANON-REFRESH-ROUNDTRIP-E2E` and approves.

## 9. Open items to confirm during planning

- `system_store.write_batch` covers the reference labels' NODE KEYs (very likely — it's schema-driven;
  `graph_persist` relies on the same `node_key` lookup). Verify, else add a thin reference-store shim.
- Exact `reference_refresh_user` credential resolution (mirror `collector_driver_from_env`'s env/default).
- osv-scanner v2 flag: `--sbom` is marked DEPRECATED in help; confirm the current invocation
  (`osv-scanner scan --sbom=<file> --format json` vs. the plugin form) at build time.

## 10. Non-goals (this spec)

- Binding the composite flagship verdict over `sentry-fabric` (that is **Spec B**).
- The CPE fallback join (`MATCHES_CPE`), NVD spine enrichment (`Cvss`/`Cwe`/`Cpe` detail), and the
  cross-service twin — all follow-ons; OSV/`MATCHES_PURL` is the proven primary.
