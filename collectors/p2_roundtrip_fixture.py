"""The canonical P2/S3 round-trip batch.

A tiny, schema-conformant slice of a real CPG — a handler method that STATICALLY calls
yaml.load, plus the yaml module — built THROUGH the framework so it exercises exactly
what P2 must get right: emit-time schema validation, the deterministic uid (Doc 2 §5.3),
and the fixed provenance-derivation rules (STATIC_DISPATCH -> proven, Doc 2 §2.5).

Shared by:
  * scripts/populate_system_roundtrip.sh — writes the persistent 'p2-roundtrip'
    partition (the non-vacuity evidence the provenance/partition gate checks), and
  * the round-trip gate test (writes an ephemeral partition, reads it back, deletes it),
so the persisted shape and the asserted shape cannot drift apart.

It is NOT a collector (the real CPG adapter is P3/S8); it is the minimal honest batch
that proves the write/read layer round-trips a conformant fact.
"""
from __future__ import annotations

import framework as fw


def build_batch(scan_id: str, commit_sha: str) -> dict:
    """A framework batch: CpgModule(yaml) + CpgMethod(handle_request) + CpgCall(yaml.load)
    with a CONTAINS_CALL edge. provenance is derived, never hand-picked."""
    c = fw.Collector(scan_id=scan_id, commit_sha=commit_sha)

    c.emit_node("CpgModule", {"import_name": "yaml", "provenance": "declared"})

    c.emit_node("CpgMethod", {
        "full_name": "app.handle_request", "name": "handle_request",
        "cpg_type": "METHOD", "is_external": False, "provenance": "proven"})

    call_uid = fw.synthesize_uid(scan_id, "CALL", "app.py", 12, 4, "yaml.load(data)")
    c.emit_node("CpgCall", {
        "uid": call_uid, "cpg_type": "CALL", "method_full_name": "yaml.load",
        "dispatch": "STATIC_DISPATCH",
        "provenance": fw.dispatch_to_provenance("STATIC_DISPATCH")})  # -> 'proven'

    c.emit_edge("CONTAINS_CALL",
                "CpgMethod", {"scan_id": scan_id, "full_name": "app.handle_request"},
                "CpgCall", {"scan_id": scan_id, "uid": call_uid},
                {"provenance": "proven"})
    return c.batch()
