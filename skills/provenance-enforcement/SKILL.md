# SKILL: provenance-enforcement

**When to use:** setting `provenance` (`proven | declared | inferred | human`) on EVERY node and edge at write time, by the fixed derivation rules — never as a judgement call. Provenance is first-class and load-bearing: the verdict's confidence is capped by the weakest-provenance edge on the evidence path (Doc 2 §3).

**Gate it must pass:** G-GRAPH-PROVENANCE (+ the framework validator) — `pytest tests/test_graph_invariants.py -k provenance` and `tests/test_schema_conformance.py`. Every element carries a provenance in the enum and in the label's `provenance_allowed` set; a malformed/absent one is rejected by the existence constraint.

**References:** `collectors/framework.py` (`dispatch_to_provenance`, `bridge_provenance`, `validate_node`/`validate_edge` enforcing the enum + allowed set), Doc 2 §2.5 (the derivation rules). See also [[neo4j-ingestion]], [[cpg-adapter-normalization]], [[purl-module-bridge]].

## Procedure
1. Apply the FIXED rules (Doc 2 §2.5), never improvise:
   - `RESOLVES_TO`: `proven` if the call is `STATIC_DISPATCH`, else `inferred` (`dispatch_to_provenance`).
   - `EXPORTS_MODULE`: `declared` if package metadata states the module, else `inferred` (`bridge_provenance`).
   - `MATCHES_CPE`: `proven` only on exact cpe23 identifier match; a heuristic purl→cpe map is `inferred`.
   - reference structured spine: `declared`; NLP-extracted reference: `inferred`.
   - `human`: only for human-authored facts; treated as an explicit cap floor.
2. Set provenance on EDGES too, not just nodes — the weakest-edge cap walks relationship provenance.
3. Emit through the framework so `validate_node`/`validate_edge` reject any provenance not in the enum or not in the label's `provenance_allowed` set before the write.
4. In the verdict, take `min_strength` over the path (`proven > declared > inferred > human`) — confidence is `strict` iff every edge is `proven`, else `provisional`; never a number a model picks.

## Pitfalls
- Treating provenance as confidence to "estimate" — it is derived, not judged.
- Tagging nodes but not edges — the cap then reads a missing/default value and mis-rates confidence.
- Marking a dynamic-dispatch `RESOLVES_TO` as `proven`, or a heuristic `MATCHES_CPE` as `proven` — falsely promotes a provisional verdict to strict.
- Inventing a provenance value outside the enum — schema-conformance defect.
