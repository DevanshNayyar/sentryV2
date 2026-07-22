# SKILL: cpg-adapter-normalization

**When to use:** normalizing any CPG frontend's output (Joern / tree-sitter / CodeQL / Semgrep) to the canonical schema before any fact reaches storage (Doc 8). This is how the reachable code region the flagship traversal walks gets produced (P3).

**Gate it must pass:** G-FIXTURE-POLARITY + G-GRAPH-PROVENANCE — `pytest tests/test_collectors.py -k cpg` (no-db) and `tests/test_graph_invariants.py -k "provenance or partition"` (graph). Both gold partitions (`cpg-vuln`, `cpg-patched`) must land schema-valid and the AST-oracle polarity must still hold.

**References:** `collectors/cpg_adapter.py` (the adapter), `collectors/framework.py` (`synthesize_uid`, `dispatch_to_provenance`), `stores/system/write_upserts.cypher` (the MERGE targets). Doc 14 cards: joern-cpg-export, tree-sitter-frontend. See also [[neo4j-ingestion]], [[provenance-enforcement]].

## Procedure
1. Parse with the frontend; obtain methods, calls (with dispatch kind), imports, files.
2. Relabel deterministically to canonical labels (`CpgMethod`/`CpgCall`/`CpgModule`/`CpgFile`/`EntryPoint`), preserving the original type in `cpg_type`. Never interpret — the relabel is mechanical.
3. For every structural node compute `uid` via `framework.synthesize_uid(scan_id, cpg_type, file, line, column, code)` (Doc 2 §5.3); stamp `scan_id` (+`commit_sha`). Natural-key nodes (`CpgMethod.full_name`, `CpgModule.import_name`) key on the natural id.
4. Set `RESOLVES_TO` provenance from dispatch via `framework.dispatch_to_provenance`: `STATIC_DISPATCH → proven`, else `inferred`. Never hand-set it.
5. Emit `EntryPoint` (+ `exposure`) and `ENTERS_AT`; emit `CONTAINS_CALL` and `RESOLVES_TO` so the entry→sink path exists for the reachability read.
6. Emit through the framework (`emit_node`/`emit_edge`) so each record is schema-validated before it can become a write; hand the batch to the store layer ([[neo4j-ingestion]]).

## Pitfalls
- Writing raw vendor labels straight through (defect — normalize first; preserve the vendor type in `cpg_type`).
- Random ids instead of `uid` — re-scans then duplicate structural nodes instead of MERGE-ing.
- Hand-setting `RESOLVES_TO` provenance instead of deriving it from dispatch (a dynamic call falsely marked `proven` corrupts the weakest-edge confidence downstream).
- Forgetting the sink→module name tie (`yaml.load` → module `yaml`) the bridge ([[purl-module-bridge]]) depends on.
