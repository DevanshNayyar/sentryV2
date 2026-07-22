// Doc 3 companion — run against the reserved `system` database.
// THE WALL AT THE PRIVILEGE LAYER. The role an LLM ever runs under
// (narrator_role) has ZERO write privilege on any verdict-bearing store. The
// deterministic verdict executor (verdict_role) may write ONLY Finding nodes and
// the two join edges -- never arbitrary facts. No LLM-operated role can write a
// verdict store. This is the database-enforced complement to the in-code Wall.

// ---------- collector_role: writes facts into the system graph (P2/S3) ----------
// THE WALL, WRITE SIDE: collector_role writes sentry-system ONLY. It has read-only
// canon (MATCH on sentry-reference, never WRITE) and ZERO access to sentry-version or
// any verdict store. A collector can never write a Finding, the reference canon, or the
// version store — the database enforces it, complementing the in-code framework Wall.
CREATE ROLE collector_role IF NOT EXISTS;
GRANT ACCESS ON DATABASE `sentry-system` TO collector_role;
GRANT WRITE  ON GRAPH    `sentry-system` TO collector_role;
// MERGE is read-then-write, and Neo4j 5.x WRITE does NOT imply read/traverse — without
// MATCH the `MERGE (a) MATCH (b) MERGE (a)-[r]->(b)` edge writes would find nothing and
// silently create no relationships (a partial load). Read+write here is scoped to the
// single graph this role owns; it does not widen the Wall.
GRANT MATCH {*} ON GRAPH `sentry-system` TO collector_role;
// First write into sentry-system mints new property-key / label tokens; WRITE does not
// include token creation, so the first MERGE fails without NAME MANAGEMENT. Scoped to
// this one graph (P2 turns this on, as the reference_refresh_role comment foretold).
GRANT NAME MANAGEMENT ON DATABASE `sentry-system` TO collector_role;
GRANT ACCESS ON DATABASE `sentry-reference` TO collector_role;
GRANT MATCH {*} ON GRAPH `sentry-reference` TO collector_role;   // read-only canon

// ---------- migration_role: human-fact carry-forward only ----------
CREATE ROLE migration_role IF NOT EXISTS;
GRANT ACCESS ON DATABASE `sentry-system` TO migration_role;
GRANT WRITE  ON GRAPH    `sentry-system` TO migration_role;

// ---------- reference_refresh_role: the ONLY writer of canon ----------
// Needs MATCH as well as WRITE: the snapshot loader is MERGE-based (read-then-write)
// and relates nodes via `MATCH ... MATCH ... MERGE (a)-[r]->(b)`. In Neo4j 5.x WRITE
// does NOT imply read/traverse, so without MATCH those edge statements would find
// nothing and silently create no relationships (a partial load). Read+write here is
// scoped to the single graph this role owns; it does not widen the Wall.
CREATE ROLE reference_refresh_role IF NOT EXISTS;
GRANT ACCESS ON DATABASE `sentry-reference` TO reference_refresh_role;
GRANT MATCH {*} ON GRAPH `sentry-reference` TO reference_refresh_role;
GRANT WRITE  ON GRAPH    `sentry-reference` TO reference_refresh_role;
// Populating a FRESH database mints new labels / relationship types / property
// names; WRITE does not include token creation, so the first load fails without
// NAME MANAGEMENT. Scoped to this one graph — does not widen the Wall. (The same
// grant will be needed on sentry-system for collector_role when P2 first writes.)
GRANT NAME MANAGEMENT ON DATABASE `sentry-reference` TO reference_refresh_role;

// ---------- memory_role: writes the version store at scan end ----------
CREATE ROLE memory_role IF NOT EXISTS;
GRANT ACCESS ON DATABASE `sentry-version` TO memory_role;
GRANT WRITE  ON GRAPH    `sentry-version` TO memory_role;
// Needs MATCH as well as WRITE: the version writes are MERGE-based (read-then-write,
// e.g. the Snapshot metadata record), and Neo4j 5.x WRITE does NOT imply read/traverse,
// so without MATCH the MERGE would not see an existing node and re-create / mis-write.
// Scoped to the single graph this role owns; it does not widen the Wall.
GRANT MATCH {*} ON GRAPH `sentry-version` TO memory_role;
// Populating a FRESH database mints new labels / property names; WRITE does not include
// token creation, so the first write fails without NAME MANAGEMENT (same rule that
// collector_role / reference_refresh_role already carry for their own graphs). Scoped to
// sentry-version — does not widen the Wall.
GRANT NAME MANAGEMENT ON DATABASE `sentry-version` TO memory_role;

// ---------- verdict_role: deterministic verdict executor ----------
// Reads both graphs via the composite DB; may write ONLY Finding + join edges.
CREATE ROLE verdict_role IF NOT EXISTS;
GRANT ACCESS ON DATABASE `sentry-fabric`    TO verdict_role;
GRANT ACCESS ON DATABASE `sentry-system`    TO verdict_role;
GRANT ACCESS ON DATABASE `sentry-reference` TO verdict_role;
GRANT MATCH {*} ON GRAPH `sentry-system`    TO verdict_role;
GRANT MATCH {*} ON GRAPH `sentry-reference` TO verdict_role;
// granular write: Finding nodes + the two join edges, nothing else
GRANT CREATE ON GRAPH `sentry-system` NODES Finding TO verdict_role;
GRANT SET PROPERTY {*} ON GRAPH `sentry-system` NODES Finding TO verdict_role;
GRANT CREATE ON GRAPH `sentry-system` RELATIONSHIPS IS_INSTANCE_OF TO verdict_role;
GRANT CREATE ON GRAPH `sentry-system` RELATIONSHIPS MATCHES_CPE    TO verdict_role;
// verdict_role OWNS the Finding store: it may also DELETE the Findings it wrote, so a
// re-scan/re-run can supersede a stale verdict (and the P5 RED->GREEN falsification can
// remove a Finding AS verdict_role, proving the gate is non-vacuous). Scoped to Finding
// NODES only — NOT the reference/version stores, NOT other system labels — so this does
// not breach the Wall (verdict_role still touches only Finding + the two join edges).
GRANT DELETE ON GRAPH `sentry-system` NODES Finding TO verdict_role;
// The FIRST Finding write mints new property-key tokens (finding_type, confidence,
// verdict_query_version, reference_snapshot_id, ...) that no prior write created. WRITE /
// SET PROPERTY do NOT include token creation, so without NAME MANAGEMENT that first
// verdict write fails — exactly the rule collector_role / reference_refresh_role already
// carry for their graphs. This does NOT widen what verdict_role may WRITE (still only
// Finding nodes + the two join edge types); it only lets the sanctioned write mint the
// property keys those Finding rows need. Scoped to sentry-system; the Wall is unchanged.
GRANT NAME MANAGEMENT ON DATABASE `sentry-system` TO verdict_role;

// ---------- narrator_role: the LLM. READ-ONLY. NO WRITE ANYWHERE. ----------
CREATE ROLE narrator_role IF NOT EXISTS;
GRANT ACCESS ON DATABASE `sentry-system` TO narrator_role;
GRANT MATCH {*} ON GRAPH `sentry-system` NODES Finding TO narrator_role;
// (deliberately no WRITE / CREATE / SET grant on any database -> the Wall)

// ---------- admin_role: schema / constraints / roles ----------
CREATE ROLE sentry_admin_role IF NOT EXISTS;
GRANT ALL DATABASE PRIVILEGES ON DATABASE `sentry-system`    TO sentry_admin_role;
GRANT ALL DATABASE PRIVILEGES ON DATABASE `sentry-reference` TO sentry_admin_role;
GRANT ALL DATABASE PRIVILEGES ON DATABASE `sentry-version`   TO sentry_admin_role;

// NOTE: create users and assign roles separately, e.g.
//   CREATE USER collector_user SET PASSWORD '...' CHANGE NOT REQUIRED;
//   GRANT ROLE collector_role TO collector_user;
