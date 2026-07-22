// Doc 3 s5 — constraints on sentry-reference. NODE KEY (uniqueness + key-presence)
// matching schema.json node_key, provenance existence, and reference_layer existence
// so the structured-spine-vs-enrichment split (Doc 1 s7) can never be omitted.
// Run on sentry-reference. Enterprise edition required.

CREATE CONSTRAINT cve_key   IF NOT EXISTS FOR (n:Cve)   REQUIRE (n.snapshot_id, n.cve_id) IS NODE KEY;
CREATE CONSTRAINT cwe_key   IF NOT EXISTS FOR (n:Cwe)   REQUIRE (n.snapshot_id, n.cwe_id) IS NODE KEY;
CREATE CONSTRAINT cpe_key   IF NOT EXISTS FOR (n:Cpe)   REQUIRE (n.snapshot_id, n.cpe23) IS NODE KEY;
CREATE CONSTRAINT cvss_key  IF NOT EXISTS FOR (n:Cvss)  REQUIRE (n.snapshot_id, n.cve_id, n.version) IS NODE KEY;
CREATE CONSTRAINT ee_key    IF NOT EXISTS FOR (n:ExtractedEntity) REQUIRE (n.snapshot_id, n.uid) IS NODE KEY;
// purl-native sublayer (schema draft.3; constraints added in S2 with the OSV loader,
// matching schema.json node_key). OsvVuln key = (snapshot_id, osv_id); AffectedRange
// key = (snapshot_id, uid) where uid = sha1(osv_id|ecosystem|package|introduced|fixed).
CREATE CONSTRAINT osv_key   IF NOT EXISTS FOR (n:OsvVuln)       REQUIRE (n.snapshot_id, n.osv_id) IS NODE KEY;
CREATE CONSTRAINT ar_key    IF NOT EXISTS FOR (n:AffectedRange) REQUIRE (n.snapshot_id, n.uid) IS NODE KEY;

CREATE CONSTRAINT cve_prov  IF NOT EXISTS FOR (n:Cve)  REQUIRE n.provenance IS NOT NULL;
CREATE CONSTRAINT cwe_prov  IF NOT EXISTS FOR (n:Cwe)  REQUIRE n.provenance IS NOT NULL;
CREATE CONSTRAINT cpe_prov  IF NOT EXISTS FOR (n:Cpe)  REQUIRE n.provenance IS NOT NULL;
CREATE CONSTRAINT cvss_prov IF NOT EXISTS FOR (n:Cvss) REQUIRE n.provenance IS NOT NULL;
CREATE CONSTRAINT ee_prov   IF NOT EXISTS FOR (n:ExtractedEntity) REQUIRE n.provenance IS NOT NULL;
CREATE CONSTRAINT osv_prov  IF NOT EXISTS FOR (n:OsvVuln)       REQUIRE n.provenance IS NOT NULL;
CREATE CONSTRAINT ar_prov   IF NOT EXISTS FOR (n:AffectedRange) REQUIRE n.provenance IS NOT NULL;

CREATE CONSTRAINT cve_layer IF NOT EXISTS FOR (n:Cve)  REQUIRE n.reference_layer IS NOT NULL;
CREATE CONSTRAINT ee_layer  IF NOT EXISTS FOR (n:ExtractedEntity) REQUIRE n.reference_layer IS NOT NULL;
