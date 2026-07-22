---
id: cyclonedx-spec
license: Apache-2.0
sources:
  - https://cyclonedx.org/specification/overview/
  - https://github.com/CycloneDX/specification
doc_refs:
  - Doc 9 (Dependency Collector & Bridge)
  - Doc 11 (Fixtures & Oracle)
status: vetted
gap_addressed: SBOM parsing; evidence.identity -> provenance; component.scope -> finding suppression.
verify_cmd: pytest tests/test_collectors.py -k "dependency or sbom"
---

# cyclonedx-spec

CycloneDX 1.6 is the SBOM format the dependency collector parses. Load-bearing
mappings (Doc 9): `components[]` is the inventory; `evidence.identity.methods[].technique`
drives provenance (`manifest-analysis -> declared`, heuristic -> `inferred`);
`component.scope` carries `required|optional|excluded` so dev-only deps do not
raise production findings. The `vulnerabilities[]` array is deliberately NOT read
— the CVE is earned via the reference join, not read off the input (Doc 11 s3).
