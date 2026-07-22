# Sentry v2

Sentry v2 is a static application security testing system built on a code property graph. It parses a
target repository into a graph of files, methods, calls, parameters, and data flows, writes only
normalized facts into that graph, and lets deterministic queries decide whether a finding fires. A
language model helps drive collection and narrates results. It never decides a verdict.

> **The Wall.** Collectors write facts. Deterministic queries read the graph and produce the verdict.
> The model only chooses which collector to run next, and narrates a verdict after the query has
> already concluded. The database enforces the same boundary: the narrator role has zero write
> privilege on any verdict store. Full operating contract: [`CLAUDE.md`](CLAUDE.md).

The design trades recall for trust. Every finding is backed by a graph query and proven by a paired
test, so a reported finding is one you can act on rather than one you have to triage.

## What it finds

**OWASP VulnerableApp (Java / Spring), scanned live from a local checkout:**

```
$ ./sentry scan ./VulnerableApp-master
nodes 14575   edges 19188   findings 2

reachable_tainted_sink    SQL injection
    this.applicationJdbcTemplate.query
    BlindSQLInjectionVulnerability.getCarInformationLevel1

reachable_dangerous_sink  weak cryptography
    Cipher.getInstance
    EncryptionUtils.encrypt
```

The SQL injection is a real source-to-sink taint path: request input reaches a JDBC query across the
controller and service layers, tracked over the graph's data-flow edges (intraprocedural, then
stitched across the method boundary). No pattern list flagged a line. The graph proved the flow, so
the finding carries the exact call and the enclosing method as evidence.

**OWASP NodeGoat (Node / Express), the honest counter-example:**
the stock deterministic catalog found nothing, because NodeGoat's vulnerabilities live in request
shapes and sink APIs the catalog does not yet enumerate. A research agent with read-only Cypher
access to the same graph found 13 of 15 documented vulnerabilities with zero false positives. That
result is why the graph-plus-agent hybrid is the project's chosen forward direction (see [Roadmap](#roadmap)).

## Capabilities

- **End-to-end scanning.** `sentry scan <repo>` builds a real Joern code property graph, normalizes it
  to one canonical schema, and runs the bound verdicts in memory. It is database-independent, so a
  scan produces findings with zero infrastructure running.
- **Broad ingestion.** Ten Joern language frontends are wired through a single language-agnostic
  adapter: Python, JavaScript, TypeScript, Go, Java, Kotlin, Ruby, C, C++, C#.
- **A complete verdict engine.** All six verdicts are bound into the live scan, not partially wired:
  - `reachable_tainted_sink`: source-to-sink taint over a data-flow edge, intraprocedural and stitched
    across method boundaries. Richest coverage in Java, including five Spring parameter-source
    annotations, plus request-derived field-access sources in JavaScript.
  - `reachable_dangerous_sink`: single-call sinks gated by an argument-safety predicate (weak crypto,
    XXE, insecure deserialization, and more) across all wired languages.
  - `reachable_vulnerable_dependency` and its cross-service twin: a dependency-to-CVE reachability
    join over a composite graph.
  - `secret_reachable`: reachable hardcoded secrets.
  - `dangerous_config`: configuration keys judged on both a value axis and a reachability axis.
- **Durable, queryable results.** Every scan can additively persist its correlated graph into a Neo4j
  store, and verdict findings are written as first-class graph nodes, so a scanned repo and its taint
  paths become Cypher-queryable. Persistence is fail-silent: a scan still runs with the store parked.
- **A product surface, not just a CLI.** A localhost scan service (drop a zip or paste a public GitHub
  URL) sits outside the Wall with zip-slip, zip-bomb, and SSRF guards plus per-user API-key auth and
  isolation. A Next.js interaction plane renders live scans and findings on top of the same API.

## How it stays honest: gate discipline

Every detection feature is proven with both polarities: a known-vulnerable fixture that must fire, and
a known-safe fixture that must stay silent. Every registered gate must be able to go red on a real
defect, so a test that passes on broken code is rejected. The core no-DB gate suite (370+ both-polarity
tests) runs with no external services, and the scan-service suite adds 50 more. This discipline is the
product's credibility: it is why a reported finding can be trusted without a human re-checking it.

```bash
.venv/bin/python -m pytest tests/ -m "not neo4j" -q     # core gate, no external services
.venv/bin/python -m pytest service/tests -q             # scan-service gate
```

## Quick start

The scan itself needs [Joern](https://joern.io) on the machine (found via `$JOERN_HOME` or
`~/joern/joern-cli/bin`). No database is required to produce findings.

```bash
# scan a local path or a git-url@commit and print JSON findings
./sentry scan ./VulnerableApp-master
```

Prefer a browser? Run the scan service and the UI:

```bash
# 1. scan service on http://127.0.0.1:8000
.venv/bin/python -m pip install -r service/requirements.txt
.venv/bin/python -m service

# 2. interaction-plane UI on http://localhost:3000 (talks to the service)
cd sentry-ui && npm install && npm run dev
```

Full walkthrough for a recorded demo: [DEMO.md](DEMO.md).

## Architecture

```
target repo
   -> Joern frontend            build a language-specific CPG
   -> joern_adapter             normalize to one canonical schema (facts only)
   -> correlate                 assemble the scan graph, synthesize data-flow edges
   -> deterministic verdicts    query the graph; a finding fires or it does not
   -> findings                  each carries provenance, confidence, and evidence
```

```
schema/schema.json     machine source of truth: every label, edge, property, identity, provenance
collectors/            joern_adapter, dependency_collector, normalize-before-write
dispatch/              scan front door: driver, router, cli, sink and taint catalogs
verdict/               the deterministic verdicts and their registry (all six bound)
service/               localhost scan service: auth, upload and URL guards, outside the Wall
sentry-ui/             Next.js interaction plane over the scan-service API
tests/ + fixtures/     the gate: both-polarity fixtures and captured-CPG end-to-end gates
gate_registry.yaml     registered gates
infra/                 Neo4j, four databases, healthcheck-gated provisioning, RBAC roles
docs/                  documentation (see docs/README.md); internal build state under docs/internal/
```

## Honest limitations

- **Detection breadth is real but narrow.** The engine generalizes across languages, but the catalog
  enumerates a modest set of sinks and taint pairs. That is why a genuinely vulnerable app can return
  few findings, or none, until the matching rules are added. Breadth is added one gated rule at a time.
- **Non-Java taint sources are still mostly single-level.** Chained accessors outside Java and Express
  (for example `params[:x]` in Rails, `request.args.get(...)` in Flask) are not yet resolved into taint
  sources, which starves the taint verdict on many real input patterns. This is the highest-leverage
  engine gap.
- **The CVE reference is seeded, not fed.** The dependency-to-CVE join logic is proven, but no live
  CVE feed is loaded yet, so that verdict cannot fire on a real repository's actual dependencies.
- **Two known graph-collector gaps** are tracked: some calls nested in an arrow function lose the edge
  back to their file, and a cross-partition merge key can fan out on a populated store. Neither affects
  the in-memory verdict path; both are documented and scoped.

## Roadmap

| Track | Goal |
|---|---|
| Chained taint-source resolution (highest leverage) | Flatten multi-level accessors into taint sources, unlocking realistic coverage for every non-Java language at once, with no catalog change. |
| Real CVE reference feed | Load a real CVE and CPE feed so the dependency-to-CVE flagship fires on real dependencies. |
| Multi-language detection breadth | Keep porting sink and taint catalog entries across the wired adapters, each proven with a both-polarity gate. |
| Fix the two collector gaps | Two well-isolated bugs found through live use. |
| GraphRAG agent (chosen primary direction) | A read-only graph-query agent found 13 of 15 real vulnerabilities on a target the deterministic catalog missed entirely, at zero false positives. The forward plan is a four-stage hybrid: a deterministic pass, autonomous discovery, independent verification, and gated promotion, with no direct write to a trusted finding. The PoC is built; the hybrid is designed, not yet built, and runs outside the Wall today. |

## Status

The data plane, the breadth and control-plane tracks, and the verdict engine (all six verdicts bound)
are built and gated. Scan persistence, per-user service auth, the interaction-plane UI, and the
repo-acceptance and robustness loop are shipped. Current work is detection breadth, the chained
taint-source engine gap, and a real CVE reference feed. The GraphRAG hybrid is the chosen direction
going forward.
