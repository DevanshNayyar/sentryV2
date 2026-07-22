# Doc 3 — Environment & Infrastructure Specification

| Field | Value |
|---|---|
| **Document** | 03 — Environment & Infrastructure Specification |
| **Tier** | 0 — Contracts (freeze third) |
| **Status** | DRAFT FOR REVIEW |
| **Conforms upward to** | `SENTRY_V2_DESIGN.md` (§7.2, §12), `SENTRY_V2_ARCHITECTURE.md` (Part A access matrix) |
| **Provisions** | the engine that enforces Docs 1–2 at the database layer |
| **Companion files** | `infra/docker-compose.yml`, `infra/init/*.cypher`, `infra/init/init.sh` |
| **Repo path** | `docs/contracts/03_ENVIRONMENT_INFRASTRUCTURE.md` |

> **How Claude Code must use this document.** This is the deterministic workspace. Bring it up with `docker compose -f infra/docker-compose.yml up -d`; the init container provisions the three databases, the constraints, the composite database, and the RBAC roles, then exits. Do not write code against the graph until `SHOW DATABASES` shows all four online and `SHOW CONSTRAINTS` shows the keys. The constraints and roles here are not optional hardening — they are how Docs 1–2 become enforced rather than merely documented.

---

## 1. Why this configuration (the resourcing decision)

This is a **production system that v3 and v4 are built on top of**, not a proof-of-concept. The infrastructure is chosen accordingly: where a POC would accept Community-edition limits and shape the architecture around them, this build runs **Neo4j Enterprise** and lets the architecture drive the infrastructure. Enterprise buys four things the design needs and Community cannot give:

1. **`NODE KEY` constraints** — composite uniqueness + mandatory key-presence in one declared constraint. Identity and partitioning (Doc 2) become database-enforced.
2. **Property-existence constraints** — `provenance` becomes mandatory at the engine layer, on nodes *and* relationships. (On Community, existence constraints don't exist and the gate would be the only enforcement.)
3. **Multi-database isolation** — the three stores are physically separate databases, so the immutable reference canon is genuinely unwritable by a scan, not unwritable by convention.
4. **RBAC** — the Wall enforced at the privilege layer: no LLM-operated role can write a verdict store (§7).

Enterprise also unlocks what v3/v4 will need anyway — online backup, clustering for the v4 event load — so adopting it now avoids a migration later.

## 2. The image and base settings

`neo4j:5.26-enterprise` (the current LTS line; pin the exact patch in production). Key environment settings (`infra/docker-compose.yml`):

- `NEO4J_ACCEPT_LICENSE_AGREEMENT=yes` — required for Enterprise.
- `NEO4J_PLUGINS='["apoc"]'` + `NEO4J_dbms_security_procedures_unrestricted=apoc.*` — APOC for ingestion/migration utilities.
- **Memory** — `server_memory_heap_max__size=16g`, `pagecache_size=8g` as generous starting points; tune per host. (Note the Docker env-var form: `NEO4J_` prefix, dots→`_`, literal `_`→`__`, and the 5.x setting names are `server.memory.*`, not the retired `dbms.memory.*`.)
- **Transaction timeout** — `NEO4J_db_transaction_timeout=0` (no global limit). A tight global timeout would kill legitimate bulk-MERGE ingestion of a large CPG. The fail-fast timeout for combinatorial path explosions is applied **per-transaction in the verdict executor** (§8), not globally.
- **Volumes** — named volumes for `/data`, `/logs`, `/plugins`, and `/backups`; `./init` mounted read-only.
- **Healthcheck** — `neo4j status`, so the init container can gate on `condition: service_healthy`.

## 3. The four databases

`system` is a **reserved** Neo4j database name, so the data-plane stores are physically named with a `sentry_` prefix. The mapping between the logical names used in Docs 1–2 and the physical names here:

| Logical (Docs 1–2) | Physical (this doc) | Type | Role |
|---|---|---|---|
| system | `sentry-system` | standard | Per-scan live system graph (CPG + dependency/secret/config + findings). |
| reference | `sentry-reference` | standard | Immutable reference canon (CVE/CWE/CPE/CVSS + NLP enrichment). |
| version | `sentry-version` | standard | Version store: deltas, scan/snapshot metadata, rejection log. |
| fabric | `sentry-fabric` | **composite** | Joins `sentry-system` + `sentry-reference` for the verdict query. |

Created by `infra/init/01_create_databases.cypher` (the three standard DBs) and `05_composite_database.cypher` (the composite). Standard DBs are created against the reserved `system` database; that is why the init runner targets `-d system` for `CREATE DATABASE`.

**Per-scan partitioning is within `sentry-system`, by `scan_id` property — not a database per scan** (Doc 2 §4.4). The three-store separation (this section) and the per-scan partition (Doc 2 §4) are two different axes; do not conflate them.

## 4. The composite database (the cross-store join)

Neo4j 5.x replaced 4.x Fabric with **composite databases**: a composite stores no data; it holds aliases pointing at constituent databases, and a single Cypher query can read across them with `USE`/`CALL { USE … }` (`infra/init/05_composite_database.cypher`).

- Constituents: `sentry-fabric.live → sentry-system`, `sentry-fabric.canon → sentry-reference` (the local names are `live`/`canon` because `system` is a reserved alias prefix in Neo4j).
- **Write rule (load-bearing):** a composite-database transaction may *read* from multiple constituents and *write* to **at most one**. The verdict query reads `sentry-system` (the code + dependency graph) and `sentry-reference` (CVE/CWE/CPE), and writes the resulting `Finding` (and the `IS_INSTANCE_OF`/`MATCHES_CPE` join edges) into `sentry-system`. That is read-many/write-one — within the limit. This is the exact mechanism by which the dual-graph join (Doc 1 §5.1) executes as one query.
- **Constraints, indexes, and RBAC are defined on the constituents, never on the composite.** The composite is a query surface only.

## 5. Constraints (identity + provenance, engine-enforced)

`infra/init/02–04_constraints_*.cypher` create, per constituent:

- **`NODE KEY`** on every label, matching the `node_key` in `schema.json`. This enforces Doc 2 identity (uniqueness) and partitioning (key-presence of `scan_id`/`snapshot_id`) together. Example: `FOR (n:Dependency) REQUIRE (n.scan_id, n.purl) IS NODE KEY`.
- **Node property-existence** making `provenance` mandatory on every label.
- **Relationship property-existence** making `provenance` mandatory on the flagship edges (`EXPORTS_MODULE`, `RESOLVES_TO`, `CONTAINS_CALL`, `ENTERS_AT`).
- **Reference-layer presence** on `Cve`/`ExtractedEntity` so the structured-vs-enrichment split (Doc 1 §7) cannot be omitted.

These run once at init and are idempotent (`IF NOT EXISTS`). A collector write that violates a key (duplicate, or missing `scan_id`/`provenance`) is rejected by the database before it ever reaches the gate — the database is the first line, the gate (Doc 12) the second.

## 6. Initialization sequence (how the Cypher actually runs)

Neo4j does **not** auto-run mounted Cypher. The mechanism is the **healthcheck-gated `sentry-init` container** (`depends_on: condition: service_healthy`) running `infra/init/init.sh`, which applies the files in order against the correct database:

1. `01_create_databases.cypher` on `system` → create the three standard DBs.
2. `02/03/04_constraints_*.cypher` on `sentry-system` / `sentry-reference` / `sentry-version` → constraints.
3. `05_composite_database.cypher` on `system` → composite DB + aliases.
4. `06_rbac_roles.cypher` on `system` → roles + privileges.

The runner uses `cypher-shell --fail-fast`, so any DDL error stops init loudly rather than leaving a half-provisioned DBMS. Verify with `SHOW DATABASES`, `SHOW CONSTRAINTS`, `SHOW ROLES`.

## 7. RBAC — the Wall at the privilege layer (the showpiece)

The Wall (Architecture A-A1) says collectors write, deterministic Cypher decides, the LLM narrates and never writes a verdict. Docs 1–2 enforce this structurally (provenance, the access matrix as data). Here it is enforced by **who holds which database privilege** (`infra/init/06_rbac_roles.cypher`):

| Role | Writes | Reads | Notes |
|---|---|---|---|
| `collector_role` | `sentry-system` (facts) | `sentry-reference` | The fact-writers. |
| `migration_role` | `sentry-system` | — | Human-fact carry-forward only (Doc 2 §7). |
| `reference_refresh_role` | `sentry-reference` | — | The **only** writer of canon. |
| `memory_role` | `sentry-version` | — | Writes deltas/rejections at scan end. |
| `verdict_role` | `sentry-system` **`Finding` + `IS_INSTANCE_OF` + `MATCHES_CPE` only** | `sentry-system`, `sentry-reference` (via composite) | The deterministic verdict executor. Granular write — cannot write arbitrary facts. |
| `narrator_role` | **nothing** | `sentry-system` `Finding` only | **The LLM role.** Read-only. No write grant on any database. |
| `sentry_admin_role` | all (schema/roles) | all | Operator. |

Two properties make this the Wall and not just access hygiene:

1. **The LLM's role (`narrator_role`) has zero write privilege anywhere.** It can read finished `Finding`s to narrate them and nothing else. A model running under this role *physically cannot* write a verdict, regardless of what it is prompted to do.
2. **`verdict_role` can write only `Finding` and the two join edges** — never `CpgCall`, `Dependency`, etc. The deterministic query produces verdicts; it cannot fabricate the facts underneath them.

This is defense-in-depth with the in-code Wall and the access matrix (Doc 2 §8): three independent guarantees that no model writes a verdict. `INV-RBAC-WALL` (Doc 1 §10) tests it by authenticating as `narrator_role`, attempting a write, and asserting an authorization failure.

## 8. Transaction-timeout scoping (fail fast without killing ingestion)

The global transaction timeout is left unbounded (§2) because bulk CPG ingestion legitimately runs long. The fail-fast guard against combinatorial path explosions in reachability traversals is applied **per-transaction in the verdict executor**, e.g. with the Python driver:

```python
with driver.session(database="sentry-fabric", default_access_mode=READ) as s:
    s.run(verdict_query, timeout=15)   # tight timeout, verdict queries only
```

So an unbounded reachability traversal fails its own transaction in seconds, while a multi-minute ingestion MERGE is untouched. The exact timeout value is tuned in the control-plane build; the contract here is only that it is **per-transaction, scoped to verdict/reachability queries, never global**.

## 9. Backup and the immutability of canon

The reference canon's immutability (Design §7.2) has three independent guarantees in this environment: (a) a **separate database** (`sentry-reference`); (b) an RBAC layer where only `reference_refresh_role` can write it (§7); (c) immutable `snapshot_id` pinning (Doc 2 §6). Backup completes the picture:

- **Reference canon** — Enterprise supports **online backup** (`neo4j-admin database backup sentry-reference`) without stopping the DBMS; each snapshot is dumped to the `/backups` volume and shipped offsite. Because canon is immutable, a restored snapshot is bit-identical to the one a historical verdict pinned.
- **Version store** — backed up on a regular cadence (it is append-only and holds the rejection corpus and deltas).
- **System graph** — rebuilt per scan, so least critical; partitions can be re-derived by re-scanning a commit against the pinned snapshot.

## 10. What "ready" looks like (the Phase-0 smoke target)

This environment is correctly provisioned when:

- `SHOW DATABASES` lists `sentry-system`, `sentry-reference`, `sentry-version` (standard, online) and `sentry-fabric` (composite, online).
- `SHOW CONSTRAINTS` on each constituent shows the `NODE KEY` and existence constraints.
- `SHOW ROLES` shows the seven roles; a write attempt as `narrator_role` fails with an authorization error.
- A trivial `MERGE` of one `Dependency` (with `scan_id`, `purl`, `provenance`) succeeds as `collector_role`, and a second identical MERGE does **not** duplicate it (NODE KEY idempotency).
- A composite query `CALL { USE sentry-fabric.live … } CALL { USE sentry-fabric.canon … }` returns without error.

These five checks are the Phase-0 smoke test the Master Build Plan (Doc 17) runs before any collector is written.

## 11. Crosswalk to the authorities

| This document | Design | Architecture |
|---|---|---|
| Multi-database store isolation | §12.1 | A-C |
| Reference canon read-only / immutable | §7.2 | A-C |
| RBAC = Wall at privilege layer | §3.x | A-A1, A-(access matrix) |
| Composite DB for the dual-graph join | §7.3 | A-C4 |
| NODE KEY identity / partition enforcement | §12.4 | A-B5, A-C |
| Per-transaction verdict timeout | §8.x | A-C5.2 |

---

*End Doc 3. With Docs 1–3 frozen, the data plane has a fixed vocabulary (1), fixed semantics (2), and an engine that enforces both (3). The next tier builds the build-process machinery (CLAUDE.md, loop engineering, fixtures, the gate) before any store or collector — so quality is enforced from the first line of code.*
