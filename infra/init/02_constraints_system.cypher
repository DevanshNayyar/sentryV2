// Doc 3 companion — run with: cypher-shell -d sentry-system
// NODE KEY = composite uniqueness + mandatory key-presence (Enterprise).
// Existence constraints make `provenance` mandatory (Enterprise). Together these
// enforce Doc 2 identity + partitioning + provenance-presence at the engine layer.
// (The gate in Doc 12 is defense-in-depth on top of these.)

// ---- identity (NODE KEY) ----
CREATE CONSTRAINT dependency_key   IF NOT EXISTS FOR (n:Dependency)       REQUIRE (n.scan_id, n.purl)                    IS NODE KEY;
CREATE CONSTRAINT cpgmodule_key    IF NOT EXISTS FOR (n:CpgModule)        REQUIRE (n.scan_id, n.import_name)             IS NODE KEY;
CREATE CONSTRAINT cpgmethod_key    IF NOT EXISTS FOR (n:CpgMethod)        REQUIRE (n.scan_id, n.full_name)               IS NODE KEY;
CREATE CONSTRAINT cpgcall_key      IF NOT EXISTS FOR (n:CpgCall)          REQUIRE (n.scan_id, n.uid)                     IS NODE KEY;
CREATE CONSTRAINT cpgfile_key      IF NOT EXISTS FOR (n:CpgFile)          REQUIRE (n.scan_id, n.uid)                     IS NODE KEY;
CREATE CONSTRAINT cpgparam_key     IF NOT EXISTS FOR (n:CpgParameter)     REQUIRE (n.scan_id, n.uid)                     IS NODE KEY;
CREATE CONSTRAINT cpgreturn_key    IF NOT EXISTS FOR (n:CpgReturn)        REQUIRE (n.scan_id, n.uid)                     IS NODE KEY;
CREATE CONSTRAINT entrypoint_key   IF NOT EXISTS FOR (n:EntryPoint)       REQUIRE (n.scan_id, n.uid)                     IS NODE KEY;
CREATE CONSTRAINT secret_key       IF NOT EXISTS FOR (n:Secret)           REQUIRE (n.scan_id, n.fingerprint, n.location) IS NODE KEY;
CREATE CONSTRAINT configitem_key   IF NOT EXISTS FOR (n:ConfigItem)       REQUIRE (n.scan_id, n.resource_path)           IS NODE KEY;
CREATE CONSTRAINT finding_key      IF NOT EXISTS FOR (n:Finding)          REQUIRE (n.scan_id, n.uid)                     IS NODE KEY;
// ---- Doc 21 §8.2 universal-collector surface (draft.5) ----
CREATE CONSTRAINT service_key      IF NOT EXISTS FOR (n:Service)          REQUIRE (n.scan_id, n.service_id)              IS NODE KEY;
CREATE CONSTRAINT endpoint_key     IF NOT EXISTS FOR (n:Endpoint)         REQUIRE (n.scan_id, n.uid)                     IS NODE KEY;
CREATE CONSTRAINT image_key        IF NOT EXISTS FOR (n:Image)            REQUIRE (n.scan_id, n.uid)                     IS NODE KEY;
CREATE CONSTRAINT observation_key  IF NOT EXISTS FOR (n:Observation)      REQUIRE (n.scan_id, n.uid)                     IS NODE KEY;

// ---- provenance presence on NODES (existence) ----
CREATE CONSTRAINT dependency_prov  IF NOT EXISTS FOR (n:Dependency)   REQUIRE n.provenance IS NOT NULL;
CREATE CONSTRAINT cpgmodule_prov   IF NOT EXISTS FOR (n:CpgModule)    REQUIRE n.provenance IS NOT NULL;
CREATE CONSTRAINT cpgmethod_prov   IF NOT EXISTS FOR (n:CpgMethod)    REQUIRE n.provenance IS NOT NULL;
CREATE CONSTRAINT cpgcall_prov     IF NOT EXISTS FOR (n:CpgCall)      REQUIRE n.provenance IS NOT NULL;
CREATE CONSTRAINT entrypoint_prov  IF NOT EXISTS FOR (n:EntryPoint)   REQUIRE n.provenance IS NOT NULL;
CREATE CONSTRAINT secret_prov      IF NOT EXISTS FOR (n:Secret)       REQUIRE n.provenance IS NOT NULL;
CREATE CONSTRAINT configitem_prov  IF NOT EXISTS FOR (n:ConfigItem)   REQUIRE n.provenance IS NOT NULL;
CREATE CONSTRAINT finding_prov     IF NOT EXISTS FOR (n:Finding)      REQUIRE n.provenance IS NOT NULL;
// ---- Doc 21 §8.2 universal-collector surface (draft.5) ----
CREATE CONSTRAINT service_prov     IF NOT EXISTS FOR (n:Service)      REQUIRE n.provenance IS NOT NULL;
CREATE CONSTRAINT endpoint_prov    IF NOT EXISTS FOR (n:Endpoint)     REQUIRE n.provenance IS NOT NULL;
CREATE CONSTRAINT image_prov       IF NOT EXISTS FOR (n:Image)        REQUIRE n.provenance IS NOT NULL;
CREATE CONSTRAINT observation_prov IF NOT EXISTS FOR (n:Observation)  REQUIRE n.provenance IS NOT NULL;

// ---- provenance presence on the flagship RELATIONSHIPS (existence) ----
CREATE CONSTRAINT exports_prov     IF NOT EXISTS FOR ()-[r:EXPORTS_MODULE]-() REQUIRE r.provenance IS NOT NULL;
CREATE CONSTRAINT resolves_prov    IF NOT EXISTS FOR ()-[r:RESOLVES_TO]-()    REQUIRE r.provenance IS NOT NULL;
CREATE CONSTRAINT contains_prov    IF NOT EXISTS FOR ()-[r:CONTAINS_CALL]-()  REQUIRE r.provenance IS NOT NULL;
CREATE CONSTRAINT enters_prov      IF NOT EXISTS FOR ()-[r:ENTERS_AT]-()      REQUIRE r.provenance IS NOT NULL;

// ---- provenance presence on the Doc 21 §8.3 correlation RELATIONSHIPS (existence) ----
CREATE CONSTRAINT svc_in_image_prov IF NOT EXISTS FOR ()-[r:SERVICE_IN_IMAGE]-() REQUIRE r.provenance IS NOT NULL;
CREATE CONSTRAINT file_in_svc_prov  IF NOT EXISTS FOR ()-[r:FILE_IN_SERVICE]-()  REQUIRE r.provenance IS NOT NULL;
CREATE CONSTRAINT exposes_ep_prov   IF NOT EXISTS FOR ()-[r:EXPOSES_ENDPOINT]-() REQUIRE r.provenance IS NOT NULL;
CREATE CONSTRAINT routes_to_prov    IF NOT EXISTS FOR ()-[r:ROUTES_TO]-()        REQUIRE r.provenance IS NOT NULL;
CREATE CONSTRAINT calls_ep_prov     IF NOT EXISTS FOR ()-[r:CALLS_ENDPOINT]-()   REQUIRE r.provenance IS NOT NULL;
