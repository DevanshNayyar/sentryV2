// Doc 3 s4 — the composite database (Neo4j 5.x Fabric successor). Stores no data;
// holds aliases to the constituents so the dual-graph verdict join runs as one
// query. A composite transaction reads many constituents and writes AT MOST ONE
// (read system + reference, write Finding to system). Constraints/indexes/RBAC live
// on the constituents, NEVER on the composite. Run on the reserved `system` db.

CREATE COMPOSITE DATABASE `sentry-fabric` IF NOT EXISTS;
// Constituent alias local names: 'system' is a RESERVED alias prefix in Neo4j,
// so the constituents are named 'live' (the per-scan system graph) and 'canon'
// (the immutable reference canon). Address them as `sentry-fabric`.live / .canon.
// IF NOT EXISTS keeps init idempotent: re-running bootstrap against an already-
// provisioned volume is a no-op here instead of 'alias already exists' (exit 1).
CREATE ALIAS `sentry-fabric`.live IF NOT EXISTS FOR DATABASE `sentry-system`;
CREATE ALIAS `sentry-fabric`.canon IF NOT EXISTS FOR DATABASE `sentry-reference`;
