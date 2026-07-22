// Doc 3 companion — provision role-bound users (run on the reserved `system` db).
// 06 creates the ROLES; this binds USERS to them. S0 needs `narrator_user` (the
// LLM role) so the RBAC-wall gate can attempt a write AS the narrator and prove
// the Wall rejects it. Other role-users are created by their owning sprints as
// they first need to write. Dev passwords here; use a secret manager in
// production. Idempotent (IF NOT EXISTS), so re-running init is safe.

// --- narrator_user: the LLM. READ-ONLY (Finding read on sentry-system only). ---
CREATE USER narrator_user IF NOT EXISTS
  SET PASSWORD 'narrator_pw_changeme' CHANGE NOT REQUIRED;
GRANT ROLE narrator_role TO narrator_user;

// --- reference_refresh_user: canon's ONLY writer (S1). Binds the snapshot loader
// to reference_refresh_role so the gold seed is written through the Wall, not as
// admin. WRITE on sentry-reference only; zero write anywhere else (06 grants). ---
CREATE USER reference_refresh_user IF NOT EXISTS
  SET PASSWORD 'reference_refresh_pw_changeme' CHANGE NOT REQUIRED;
GRANT ROLE reference_refresh_role TO reference_refresh_user;

// --- collector_user: the system-graph fact writer (P2/S3). Binds the collector
// framework's store layer to collector_role so every system write goes through the
// Wall (WRITE on sentry-system only), never as admin. Zero write on canon/version. ---
CREATE USER collector_user IF NOT EXISTS
  SET PASSWORD 'collector_pw_changeme' CHANGE NOT REQUIRED;
GRANT ROLE collector_role TO collector_user;

// --- verdict_user: the deterministic verdict executor (P5). Binds the flagship
// verdict query to verdict_role so the ONE write a verdict performs — a Finding into
// sentry-system — goes through the Wall (read system+reference via the composite; write
// only Finding + the two join edges), never as admin and never as an LLM role. This is
// the role the reach/pin gates prove WROTE the Finding, complementing the narrator wall. ---
CREATE USER verdict_user IF NOT EXISTS
  SET PASSWORD 'verdict_pw_changeme' CHANGE NOT REQUIRED;
GRANT ROLE verdict_role TO verdict_user;

// --- memory_user: the version-store writer (Doc 6). Binds the version writes
// (Snapshot / Scan / Delta / RejectedCandidate metadata) to memory_role — WRITE on
// sentry-version only, zero write on system/reference. P5 uses it to materialize the
// gold Snapshot node every Finding pins to (INV-PIN). ---
CREATE USER memory_user IF NOT EXISTS
  SET PASSWORD 'memory_pw_changeme' CHANGE NOT REQUIRED;
GRANT ROLE memory_role TO memory_user;
