// Doc 4 companion — system graph READ surface (read-only; run on sentry-system).
// Exposes only the SYSTEM HALF of the dual-graph join. The cross-store join (system
// + reference -> write Finding) is the control plane's, run over the composite
// (Doc 20). Each query is parameterized by $scan_id (partition isolation, Doc 2 s4).

// --- R1: reachability — exposed EntryPoint to a reachable sink method, with the
//         per-edge provenance list (input to the weakest-edge confidence rule). ---
// :params {scan_id, sink_substr}   e.g. sink_substr = 'yaml.load'
MATCH path = (e:EntryPoint {scan_id: $scan_id, exposure: 'exposed'})
             -[:ENTERS_AT]->(:CpgMethod {scan_id: $scan_id})
             (()-[:CONTAINS_CALL]->(:CpgCall {scan_id: $scan_id})-[:RESOLVES_TO]->(:CpgMethod {scan_id: $scan_id}))+
RETURN e.uid AS entry,
       [r IN relationships(path) | r.provenance] AS edge_provenance,
       last(nodes(path)) AS sink
LIMIT 100;

// --- R2: dependency <-> module (bridge resolved) ---
// :params {scan_id}
MATCH (d:Dependency {scan_id: $scan_id})-[:EXPORTS_MODULE]->(m:CpgModule {scan_id: $scan_id})
RETURN d.purl AS purl, m.import_name AS import_name;

// --- R3: in-scope dependencies (exclude dev-only so they cannot raise prod findings) ---
// :params {scan_id}
MATCH (d:Dependency {scan_id: $scan_id})
WHERE d.scope <> 'optional'
RETURN d.purl AS purl, d.scope AS scope;

// --- R4: finding read (what the narrator / interaction plane reads; never writes) ---
// :params {scan_id}
MATCH (f:Finding {scan_id: $scan_id})
RETURN f.uid AS uid, f.finding_type AS finding_type, f.confidence AS confidence,
       f.reference_snapshot_id AS snapshot, f.severity AS severity, f.summary AS summary;
