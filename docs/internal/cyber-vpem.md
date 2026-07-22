---
id: cyber-vpem
license: UNVERIFIED — confirm on repo before use
sources:
  - https://github.com/neo4j-field/cyber-vpem
doc_refs: [R40]
status: blocked-pending-license
gap_addressed: "CVE→asset reachability with MERGE-based entity resolution (pattern reference, Doc 4)"
verify_cmd: "pytest tests/test_collectors.py -k dependency"
---
# cyber-vpem
Demonstrates CVE→reachability with MERGE entity resolution — a useful pattern reference for
idempotent ingestion. STATUS BLOCKED: license not yet confirmed. Per Doc 14, a source with
no confirmed license must NOT be used; confirm the repo license and update this card before
adapting anything from it.
