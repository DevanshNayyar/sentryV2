// Doc 4 companion — system graph WRITE surface (run on sentry-system as collector_role).
// Every write is idempotent MERGE-on-NODE-KEY, sets provenance at write time, and
// carries the scan_id (+commit_sha) partition. Re-running a write does not duplicate
// (NODE KEY). Structural nodes use the deterministic uid (Doc 2 s5.3) computed by the
// adapter and passed as $uid. These are parameterized templates, not literals.

// --- Dependency (natural key purl) ---
// :params {scan_id, commit_sha, purl, name, version, scope, provenance}
MERGE (d:Dependency {scan_id: $scan_id, purl: $purl})
SET d.commit_sha = $commit_sha, d.name = $name, d.version = $version,
    d.scope = $scope, d.provenance = $provenance;

// --- CpgModule (natural key import_name) ---
// :params {scan_id, commit_sha, import_name, provenance}
MERGE (m:CpgModule {scan_id: $scan_id, import_name: $import_name})
SET m.commit_sha = $commit_sha, m.provenance = $provenance;

// --- CpgMethod (natural key full_name) ---
// :params {scan_id, commit_sha, full_name, name, is_external, provenance}
MERGE (mt:CpgMethod {scan_id: $scan_id, full_name: $full_name})
SET mt.commit_sha = $commit_sha, mt.name = $name, mt.cpg_type = 'METHOD',
    mt.is_external = $is_external, mt.provenance = $provenance;

// --- CpgCall (synthesized uid) ---
// :params {scan_id, commit_sha, uid, method_full_name, dispatch, provenance}
MERGE (c:CpgCall {scan_id: $scan_id, uid: $uid})
SET c.commit_sha = $commit_sha, c.cpg_type = 'CALL',
    c.method_full_name = $method_full_name, c.dispatch = $dispatch, c.provenance = $provenance;

// --- EntryPoint (synthesized uid) ---
// :params {scan_id, commit_sha, uid, kind, method_full_name, exposure, provenance}
MERGE (e:EntryPoint {scan_id: $scan_id, uid: $uid})
SET e.commit_sha = $commit_sha, e.kind = $kind,
    e.method_full_name = $method_full_name, e.exposure = $exposure, e.provenance = $provenance;

// --- ENTERS_AT (EntryPoint -> CpgMethod) ---
// :params {scan_id, uid, method_full_name, provenance}
MATCH (e:EntryPoint {scan_id: $scan_id, uid: $uid})
MATCH (mt:CpgMethod {scan_id: $scan_id, full_name: $method_full_name})
MERGE (e)-[r:ENTERS_AT]->(mt)
SET r.scan_id = $scan_id, r.provenance = $provenance;

// --- CONTAINS_CALL (CpgMethod -> CpgCall) ---
// :params {scan_id, method_full_name, call_uid, provenance}
MATCH (mt:CpgMethod {scan_id: $scan_id, full_name: $method_full_name})
MATCH (c:CpgCall {scan_id: $scan_id, uid: $call_uid})
MERGE (mt)-[r:CONTAINS_CALL]->(c)
SET r.scan_id = $scan_id, r.provenance = $provenance;

// --- RESOLVES_TO (CpgCall -> CpgMethod). provenance driven by dispatch (Doc 2 s2.5) ---
// :params {scan_id, call_uid, callee_full_name, provenance}  // provenance = proven if STATIC_DISPATCH else inferred
MATCH (c:CpgCall {scan_id: $scan_id, uid: $call_uid})
MATCH (callee:CpgMethod {scan_id: $scan_id, full_name: $callee_full_name})
MERGE (c)-[r:RESOLVES_TO]->(callee)
SET r.scan_id = $scan_id, r.provenance = $provenance;

// --- EXPORTS_MODULE bridge (Dependency -> CpgModule). LOCKED, built before flagship join. ---
// :params {scan_id, purl, import_name, provenance}  // declared if pkg metadata states module else inferred
MATCH (d:Dependency {scan_id: $scan_id, purl: $purl})
MATCH (m:CpgModule {scan_id: $scan_id, import_name: $import_name})
MERGE (d)-[r:EXPORTS_MODULE]->(m)
SET r.scan_id = $scan_id, r.provenance = $provenance;

// --- Secret (key fingerprint+location) ---
// :params {scan_id, commit_sha, fingerprint, location, kind, provenance}
MERGE (s:Secret {scan_id: $scan_id, fingerprint: $fingerprint, location: $location})
SET s.commit_sha = $commit_sha, s.kind = $kind, s.provenance = $provenance;

// --- ConfigItem (key resource_path) ---
// :params {scan_id, commit_sha, resource_path, key, value, provenance}
MERGE (cfg:ConfigItem {scan_id: $scan_id, resource_path: $resource_path})
SET cfg.commit_sha = $commit_sha, cfg.key = $key, cfg.value = $value, cfg.provenance = $provenance;

// ===========================================================================
// Doc 21 s8.2/8.3 — universal-collector surface (draft.5). service_id is the third
// partition dimension (Doc 21 s8.1): Service/Endpoint carry it (identity/required),
// Observation may (optional). Image is the container aggregate and is EXEMPT.
// The framework stamps service_id at emit time (framework.py service_id_applies); this
// layer only persists it. Every write stays idempotent MERGE-on-NODE-KEY.
// ===========================================================================

// --- Service (NODE KEY scan_id, service_id) ---
// :params {scan_id, commit_sha, service_id, name, provenance}  // + optional primary_language, framework, root_path
MERGE (svc:Service {scan_id: $scan_id, service_id: $service_id})
SET svc.commit_sha = $commit_sha, svc.name = $name, svc.provenance = $provenance;

// --- Endpoint (NODE KEY scan_id, uid) ---
// :params {scan_id, commit_sha, service_id, uid, kind, channel_id, exposure, provenance}  // + optional http_method, route
MERGE (ep:Endpoint {scan_id: $scan_id, uid: $uid})
SET ep.commit_sha = $commit_sha, ep.service_id = $service_id, ep.kind = $kind,
    ep.channel_id = $channel_id, ep.exposure = $exposure, ep.provenance = $provenance;

// --- Image (NODE KEY scan_id, uid) — container aggregate, no service_id ---
// :params {scan_id, commit_sha, uid, image_ref, provenance}  // + optional base_image, digest
MERGE (img:Image {scan_id: $scan_id, uid: $uid})
SET img.commit_sha = $commit_sha, img.image_ref = $image_ref, img.provenance = $provenance;

// --- Observation (NODE KEY scan_id, uid) — the escape-hatch; NEVER provenance='proven' ---
// :params {scan_id, commit_sha, uid, kind, provenance}  // + optional service_id, subject_uid, summary, file_path, line
MERGE (o:Observation {scan_id: $scan_id, uid: $uid})
SET o.commit_sha = $commit_sha, o.kind = $kind, o.provenance = $provenance;

// --- SERVICE_IN_IMAGE (Service -> Image) — containment: service deployed in image ---
// :params {scan_id, service_id, image_uid, provenance}  // declared from a build manifest else inferred
MATCH (svc:Service {scan_id: $scan_id, service_id: $service_id})
MATCH (img:Image {scan_id: $scan_id, uid: $image_uid})
MERGE (svc)-[r:SERVICE_IN_IMAGE]->(img)
SET r.scan_id = $scan_id, r.provenance = $provenance;

// --- FILE_IN_SERVICE (CpgFile -> Service) — containment: file belongs to service ---
// :params {scan_id, file_uid, service_id, provenance}  // declared from repo/service layout
MATCH (f:CpgFile {scan_id: $scan_id, uid: $file_uid})
MATCH (svc:Service {scan_id: $scan_id, service_id: $service_id})
MERGE (f)-[r:FILE_IN_SERVICE]->(svc)
SET r.scan_id = $scan_id, r.provenance = $provenance;

// --- EXPOSES_ENDPOINT (Service -> Endpoint) — service declares an addressable endpoint ---
// :params {scan_id, service_id, endpoint_uid, provenance}  // declared if route/annotation else inferred
MATCH (svc:Service {scan_id: $scan_id, service_id: $service_id})
MATCH (ep:Endpoint {scan_id: $scan_id, uid: $endpoint_uid})
MERGE (svc)-[r:EXPOSES_ENDPOINT]->(ep)
SET r.scan_id = $scan_id, r.provenance = $provenance;

// --- ROUTES_TO (Endpoint -> CpgMethod) — endpoint dispatches to its handler ---
// :params {scan_id, endpoint_uid, method_full_name, provenance}  // proven if handler binding is static else inferred
MATCH (ep:Endpoint {scan_id: $scan_id, uid: $endpoint_uid})
MATCH (mt:CpgMethod {scan_id: $scan_id, full_name: $method_full_name})
MERGE (ep)-[r:ROUTES_TO]->(mt)
SET r.scan_id = $scan_id, r.provenance = $provenance;

// --- CALLS_ENDPOINT (CpgCall -> Endpoint) — THE CROSS-SERVICE EDGE. Always inferred in
//     v2 (channel-id string match is heuristic), which caps cross-service findings at
//     provisional. proven is reserved for v3 runtime confirmation. ---
// :params {scan_id, call_uid, endpoint_uid, channel_id, provenance}  // provenance = inferred (v2)
MATCH (c:CpgCall {scan_id: $scan_id, uid: $call_uid})
MATCH (ep:Endpoint {scan_id: $scan_id, uid: $endpoint_uid})
MERGE (c)-[r:CALLS_ENDPOINT]->(ep)
SET r.scan_id = $scan_id, r.channel_id = $channel_id, r.provenance = $provenance;
