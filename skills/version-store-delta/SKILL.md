# SKILL: version-store-delta

**When to use:** writing the append-only VERSION store (`sentry-version`, Doc 6) as `memory_role`: the authoritative `Snapshot` METADATA node every Finding pins to, `Scan` metadata, append-only `Delta`s (time-travel / the v4 delta-per-event seam), and the objective `RejectedCandidate` rejection→regression log.

**Gate it must pass:** G-GRAPH-PIN (INV-PIN, cross-store) — `pytest tests/test_graph_invariants.py -k pin`. Every `Finding.reference_snapshot_id` (in `sentry-system`) must resolve to a real `Snapshot` node (in `sentry-version`) — a genuine CROSS-DATABASE check, non-vacuous (at least one real Finding must exist).

**References:** `stores/version/write_records.cypher` (`Snapshot`/`Scan`/`Delta`/`RejectedCandidate` MERGE templates), `scripts/populate_version_snapshot.sh`, Doc 6. See also [[reference-graph-build]] (reference nodes carry the matching `snapshot_id`), [[rbac-writer-role-privileges]].

## Procedure
1. Run as `memory_user`/`memory_role` — the version store's ONLY writer (it has `MATCH` + `WRITE` + `NAME MANAGEMENT` on `sentry-version`, zero write on system/reference).
2. MERGE the `Snapshot` METADATA node (key `snapshot_id`) with `created_at`, `extraction_model_version`, `provenance='proven'`. This `snapshot_id` MUST equal the one the reference canon was loaded under, so the Finding's pin resolves.
3. MERGE `Scan` metadata (key `scan_id`) recording `commit_sha` + the pinned `reference_snapshot_id`.
4. Append `Delta` records (key `scan_id`+`uid`, `change_kind`, `prev_scan_id`) — append-only, never overwrite a prior scan's history.
5. Append `RejectedCandidate` records (objective rejection reason + `fixture_path`) so each rejection becomes a regression fixture (Doc 11 §7). All version writes carry `provenance='proven'` (recorded fact).

## Pitfalls
- Mutating instead of appending — the version store is the immutable history; deltas/rejections are append-only.
- A `snapshot_id` mismatch between the `Snapshot` node and the Finding's `reference_snapshot_id` — the pin (INV-PIN) goes RED.
- Writing the `Snapshot` to the reference or composite store instead of the version store — INV-PIN is a cross-DB check by design; the old single-default-db form passed vacuously.
- Using an over-privileged admin role instead of `memory_role` — breaches the Wall's least-privilege boundary.
