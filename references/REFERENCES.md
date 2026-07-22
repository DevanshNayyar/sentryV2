# Reference Library — index (Doc 14)

Maps build tasks to **vetted prior art** (doc citations R1–R52 + licensed OSS) and to a
skill (Doc 15). The scout loop (L4) consults this BEFORE writing from scratch: find the
closest reference, adapt it to the canonical schema, then pass the SAME gate any
hand-written code passes. License is MANDATORY metadata — no license recorded, do not use.

| Card | Gap addressed | Status | License | Skill |
|---|---|---|---|---|
| joern-cpg-export | CPG generation + Neo4j export for the code region | vetted | Apache-2.0 | cpg-adapter-normalization |
| tree-sitter-frontend | Alternative multi-language CPG frontend | vetted | MIT | cpg-adapter-normalization |
| cyclonedx-spec | SBOM parsing; evidence.identity → provenance; scope | vetted | Apache-2.0 | purl-module-bridge |
| nvd-api-2 | Reference graph source (CVE/CWE/CPE/CVSS) | vetted | US-Gov public domain | reference-graph-build |
| cyber-vpem | CVE→reachability MERGE entity-resolution pattern | blocked-pending-license | UNVERIFIED — confirm on repo before use | neo4j-ingestion |

Each row has a card in `cards/<id>.md` with full provenance, license, doc_refs, the gap it
addresses, and the `verify_cmd` that proves an adaptation works.
