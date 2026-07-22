---
id: joern-cpg-export
license: Apache-2.0
sources:
  - https://github.com/joernio/joern
doc_refs:
  - Doc 8 (CPG Adapter Normalization)
  - Doc 1 (Canonical Schema)
status: vetted
gap_addressed: CPG generation + Neo4j export for the code region (production frontend behind the canonical labels).
verify_cmd: pytest tests/test_collectors.py -k cpg
---

# joern-cpg-export

Joern produces a Code Property Graph and exports to a Neo4j-compatible format
(`--format neo4jcsv`). The adapter (Doc 8) normalizes Joern's native node types
(`METHOD`/`CALL`/...) to the canonical labels, preserving the original in
`cpg_type`, and adds `scan_id` + the synthesized `uid` at the export seam. The
`CALL.dispatchType` becomes `CpgCall.dispatch` and drives `RESOLVES_TO` provenance.

**Adaptation rule:** never write Joern's raw vocabulary into the store; relabel
deterministically to the canonical schema first (Doc 1 L2), then pass the same
gate any hand-written adapter passes.
