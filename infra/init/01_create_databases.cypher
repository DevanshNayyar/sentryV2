// Doc 3 s3 — create the three standard databases (run on the reserved `system` db).
// 'system' is reserved by Neo4j, so the data-plane stores are sentry- prefixed.
// Names are dash-separated and backtick-escaped: Neo4j forbids underscores in
// database names (even when quoted).
// Idempotent (IF NOT EXISTS), so re-running init is safe.

CREATE DATABASE `sentry-system` IF NOT EXISTS;
CREATE DATABASE `sentry-reference` IF NOT EXISTS;
CREATE DATABASE `sentry-version` IF NOT EXISTS;
