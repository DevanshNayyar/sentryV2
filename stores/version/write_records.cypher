// Doc 6 companion — version store WRITE (run on sentry-version as memory_role, at scan end).
// Append-only. Records scan/snapshot metadata, deltas, and the objective rejection log.

// --- Scan metadata (records the commit and the pinned reference snapshot) ---
// :params {scan_id, commit_sha, started_at, reference_snapshot_id}
MERGE (sc:Scan {scan_id: $scan_id})
SET sc.commit_sha = $commit_sha, sc.started_at = datetime($started_at),
    sc.reference_snapshot_id = $reference_snapshot_id, sc.provenance = 'proven';

// --- Snapshot metadata (authoritative home of the reference snapshot record) ---
// :params {snapshot_id, created_at, extraction_model_version}
MERGE (sn:Snapshot {snapshot_id: $snapshot_id})
SET sn.created_at = datetime($created_at),
    sn.extraction_model_version = $extraction_model_version, sn.provenance = 'proven';

// --- Delta (append-only change between scans; time-travel; v4 delta-per-event seam) ---
// :params {scan_id, uid, prev_scan_id, change_kind, element_ref}
MERGE (dl:Delta {scan_id: $scan_id, uid: $uid})
SET dl.prev_scan_id = $prev_scan_id, dl.change_kind = $change_kind,
    dl.element_ref = $element_ref, dl.provenance = 'proven';

// --- RejectedCandidate (objective rejection -> regression fixture, Doc 11 s7) ---
// :params {uid, rejected_at, rejection_reason, candidate_kind, fixture_path}
MERGE (rc:RejectedCandidate {uid: $uid})
SET rc.rejected_at = datetime($rejected_at), rc.rejection_reason = $rejection_reason,
    rc.candidate_kind = $candidate_kind, rc.fixture_path = $fixture_path, rc.provenance = 'proven';
