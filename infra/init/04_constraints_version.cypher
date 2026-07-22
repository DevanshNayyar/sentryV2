// Doc 3 s5 — constraints on sentry-version. NODE KEY matching schema.json node_key
// plus provenance existence. Run on sentry-version. Enterprise edition required.

CREATE CONSTRAINT scan_key  IF NOT EXISTS FOR (n:Scan)     REQUIRE n.scan_id IS NODE KEY;
CREATE CONSTRAINT snap_key  IF NOT EXISTS FOR (n:Snapshot) REQUIRE n.snapshot_id IS NODE KEY;
CREATE CONSTRAINT delta_key IF NOT EXISTS FOR (n:Delta)    REQUIRE (n.scan_id, n.uid) IS NODE KEY;
CREATE CONSTRAINT rc_key    IF NOT EXISTS FOR (n:RejectedCandidate) REQUIRE n.uid IS NODE KEY;

CREATE CONSTRAINT scan_prov  IF NOT EXISTS FOR (n:Scan)     REQUIRE n.provenance IS NOT NULL;
CREATE CONSTRAINT snap_prov  IF NOT EXISTS FOR (n:Snapshot) REQUIRE n.provenance IS NOT NULL;
CREATE CONSTRAINT delta_prov IF NOT EXISTS FOR (n:Delta)    REQUIRE n.provenance IS NOT NULL;
CREATE CONSTRAINT rc_prov    IF NOT EXISTS FOR (n:RejectedCandidate) REQUIRE n.provenance IS NOT NULL;
