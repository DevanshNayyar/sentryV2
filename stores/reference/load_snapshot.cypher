// Doc 5 companion — reference canon WRITE (run on sentry-reference as reference_refresh_role).
// This is the GOLD SNAPSHOT SEED for Phase 1: the minimal CVE-2020-14343 chain so the
// flagship join has a right side. Structured spine only (provenance=declared,
// reference_layer=structured_spine). Every node carries snapshot_id; the snapshot is
// immutable once created. Sourced from NVD API 2.0 / MITRE in production; literal here
// for the seed. The authoritative Snapshot METADATA node lives in the version store
// (Doc 6); reference nodes carry the matching snapshot_id.

// :params {snapshot_id}

// --- CWE-502 (Deserialization of Untrusted Data) ---
MERGE (w:Cwe {snapshot_id: $snapshot_id, cwe_id: 'CWE-502'})
SET w.reference_layer = 'structured_spine', w.provenance = 'declared',
    w.name = 'Deserialization of Untrusted Data';

// --- CPE for PyYAML ---
MERGE (p:Cpe {snapshot_id: $snapshot_id, cpe23: 'cpe:2.3:a:pyyaml:pyyaml:5.3.1:*:*:*:*:*:*:*'})
SET p.reference_layer = 'structured_spine', p.provenance = 'declared',
    p.vendor = 'pyyaml', p.product = 'pyyaml';

// --- CVE-2020-14343 (the coherent CVE: incomplete fix, affects < 5.4) ---
MERGE (cve:Cve {snapshot_id: $snapshot_id, cve_id: 'CVE-2020-14343'})
SET cve.reference_layer = 'structured_spine', cve.provenance = 'declared',
    cve.description = 'Arbitrary code execution via full_load / load with the default loader in PyYAML before 5.4',
    cve.is_kev = false, cve.epss_score = 0.0;

// --- CVSS for the CVE (one of possibly many versions) ---
MERGE (cvss:Cvss {snapshot_id: $snapshot_id, cve_id: 'CVE-2020-14343', version: '3.1'})
SET cvss.reference_layer = 'structured_spine', cvss.provenance = 'declared',
    cvss.base_score = 9.8, cvss.severity = 'CRITICAL',
    cvss.vector = 'CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H';

// --- structured mappings ---
MATCH (cve:Cve {snapshot_id: $snapshot_id, cve_id: 'CVE-2020-14343'})
MATCH (w:Cwe {snapshot_id: $snapshot_id, cwe_id: 'CWE-502'})
MERGE (cve)-[r:HAS_WEAKNESS]->(w) SET r.snapshot_id = $snapshot_id, r.provenance = 'declared';

MATCH (cve:Cve {snapshot_id: $snapshot_id, cve_id: 'CVE-2020-14343'})
MATCH (p:Cpe {snapshot_id: $snapshot_id, cpe23: 'cpe:2.3:a:pyyaml:pyyaml:5.3.1:*:*:*:*:*:*:*'})
MERGE (cve)-[r:AFFECTS]->(p) SET r.snapshot_id = $snapshot_id, r.provenance = 'declared';

MATCH (cve:Cve {snapshot_id: $snapshot_id, cve_id: 'CVE-2020-14343'})
MATCH (cvss:Cvss {snapshot_id: $snapshot_id, cve_id: 'CVE-2020-14343', version: '3.1'})
MERGE (cve)-[r:HAS_SCORE]->(cvss) SET r.snapshot_id = $snapshot_id, r.provenance = 'declared';
