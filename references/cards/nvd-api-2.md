---
id: nvd-api-2
license: US-Government-Public-Domain
sources:
  - https://nvd.nist.gov/developers/vulnerabilities
doc_refs:
  - Doc 5 (Reference Knowledge Graph)
status: vetted
gap_addressed: Reference graph source for the structured spine (CVE/CWE/CPE/CVSS), NVD API 2.0 (not the legacy v1 feeds).
verify_cmd: pytest tests/test_graph_invariants.py -k provenance
---

# nvd-api-2

NVD API 2.0 is a source for the immutable reference snapshot: CVE records, their
CWE mappings, affected CPEs, and CVSS scorings — the structured spine
(`provenance=declared`, `reference_layer=structured_spine`). Enriched with CISA
KEV and EPSS as properties on `Cve`.

**Known limitation (see Doc 5 open decision):** NVD is CPE-keyed and has no native
purl support, so `purl -> CPE` matching is lossy. A purl-native source (OSV/GHSA)
is the recommended primary join with NVD as enrichment; this card covers the NVD
spine only.
