// Doc 5 companion — OSV/GHSA purl-native sublayer WRITE (run on sentry-reference AS
// reference_refresh_role; Doc 3 s7 — canon's ONLY writer). Sprint S2.
//
// Parses fixtures/pyyaml_gold/osv_record.json (OSV v1.6 shape) into the PURL-NATIVE
// anchor (Design 5.6/B4, Doc 5 s2): an OsvVuln keyed by its OSV id, one AffectedRange
// per affected version range, AFFECTS_RANGE between them, and ALIASES_CVE back to the
// CVE spine S1 already loaded — so CWE/CVSS still attach WITHOUT any Cpe / purl->cpe23
// mapping. Structured spine (reference_layer='structured_spine', provenance='declared').
//
// Pinned to the SAME snapshot_id S1 used (so the ALIASES_CVE MATCH below finds the gold
// CVE and the purl path is complete; a different snapshot_id would silently skip the
// alias edge — caught loudly by the loader's verification step and by G-GRAPH-PURL-MATCH).
// MERGE-on-NODE-KEY => idempotent load / immutable snapshot. A changed record is a NEW
// snapshot_id, never an in-place rewrite (Doc 2 s6).
//
// NOTE: no MATCHES_PURL edge is written here. That cross-store join (system Dependency
// -> reference AffectedRange) is COMPUTED by verdict/purl_match.py and materialized only
// by the verdict transaction at S8 (as verdict_role) — Neo4j cannot hold a relationship
// spanning two databases, and the join is the verdict layer's job, not the loader's.

// :params {snapshot_id}

// --- OsvVuln: the GHSA record that aliases CVE-2020-14343 ---
MERGE (osv:OsvVuln {snapshot_id: $snapshot_id, osv_id: 'GHSA-6757-jp84-gxfx'})
SET osv.source = 'ghsa', osv.reference_layer = 'structured_spine', osv.provenance = 'declared',
    osv.summary = 'Arbitrary code execution in PyYAML via full_load / load with FullLoader',
    osv.published = datetime('2021-02-09T00:00:00Z');

// --- AffectedRange: PyPI pyyaml, half-open [introduced=0, fixed=5.4).
// uid = sha1(osv_id|ecosystem|package|introduced|fixed) per schema (apoc.util.sha1 of a
// single pre-joined string == hashlib.sha1 of the same bytes; verified this session). ---
MERGE (ar:AffectedRange {snapshot_id: $snapshot_id,
                         uid: apoc.util.sha1(['GHSA-6757-jp84-gxfx|PyPI|pyyaml|0|5.4'])})
SET ar.ecosystem = 'PyPI', ar.package = 'pyyaml',
    ar.introduced = '0', ar.fixed = '5.4',
    ar.reference_layer = 'structured_spine', ar.provenance = 'declared';

// --- AFFECTS_RANGE: OsvVuln -> its affected range ---
MATCH (osv:OsvVuln {snapshot_id: $snapshot_id, osv_id: 'GHSA-6757-jp84-gxfx'})
MATCH (ar:AffectedRange {snapshot_id: $snapshot_id,
                         uid: apoc.util.sha1(['GHSA-6757-jp84-gxfx|PyPI|pyyaml|0|5.4'])})
MERGE (osv)-[r:AFFECTS_RANGE]->(ar) SET r.snapshot_id = $snapshot_id, r.provenance = 'declared';

// --- ALIASES_CVE: OsvVuln -> the CVE it aliases (the Cve must already exist from S1's
// gold seed under this snapshot_id). This is the bridge from the purl-native sublayer
// into the CVE/CWE/CVSS spine — reached with NO Cpe. ---
MATCH (osv:OsvVuln {snapshot_id: $snapshot_id, osv_id: 'GHSA-6757-jp84-gxfx'})
MATCH (cve:Cve {snapshot_id: $snapshot_id, cve_id: 'CVE-2020-14343'})
MERGE (osv)-[r:ALIASES_CVE]->(cve) SET r.snapshot_id = $snapshot_id, r.provenance = 'declared';
