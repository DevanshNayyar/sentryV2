---
id: tree-sitter-frontend
license: MIT
sources:
  - https://github.com/tree-sitter/tree-sitter
doc_refs:
  - Doc 8 (CPG Adapter Normalization)
status: vetted
gap_addressed: Alternative multi-language parse frontend behind the same canonical labels (one schema, many frontends).
verify_cmd: pytest tests/test_collectors.py -k cpg
---

# tree-sitter-frontend

tree-sitter gives fast, incremental, multi-language parse trees. It is a lighter
frontend than Joern where a full CPG is not yet needed; its parse output is
normalized to the same canonical `CpgMethod`/`CpgCall`/`CpgModule`/`EntryPoint`
labels. Because the canonical schema is frontend-agnostic (Doc 1 L1), a
tree-sitter adapter and a Joern adapter converge on identical node/edge shapes.
