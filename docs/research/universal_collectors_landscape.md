# Research Brief — Universal Collectors for Multi-Service, Cross-Language, Container-Aware Scanning

> Status: EXPLORATION (not a contract doc; informs a possible post-data-plane track — see
> memory `p7-generalized-reachability-track`). Goal: "plug in any codebase (any size, any
> language, multiple services/containers) → get one correlated graph of every vulnerability
> and every attack-surface entry point." This brief maps the prior art that tells us how to
> build the collectors, and how to do it WITHOUT breaking the Wall (CLAUDE.md §0/§4).

## 0. The central finding (the reference architecture)

The user's "fleet of agents, each a collector" is published, evaluated prior art — and the
best-in-class version is **Wall-compatible by construction**:

- **Neo** — *Agentic Program Analysis for Privilege Escalation Detection*, arXiv:2605.15569.
  Polyglot (Go/Java/JS/Python/C#/C/C++), cross-service, agentic. Design principle:
  **deterministic static analysis produces grounded structured facts; LLM agents reason
  over those retrievals (semantic labeling, planning, fuzzy matching) but never see raw
  files as truth and never invent facts.** The LLM receives "structured results returned by
  search operations — function signatures, call relationships, targeted snippets — not
  entire source files." Path feasibility is checked with **Z3/SMT**; when the LLM can't
  reliably model a constraint it **conservatively keeps the case as a potential vuln**.

This is exactly Sentry's Wall: facts are written deterministically and normalized before
write; the LLM chooses/reasons but a deterministic query decides the verdict. Neo is our
architectural north star for the agentic layer.

- **Argus** — *Reorchestrating Static Analysis via a Multi-Agent Ensemble for Full-Chain
  Security Vulnerability Detection*, arXiv:2604.06633. A multi-agent ensemble that
  **reorchestrates existing tools (CodeQL/Joern/taint)** for full-chain source→sink
  detection. Confirms the "ensemble of specialized agents over deterministic tools" pattern.

**Mapping to Sentry.** Each agent-collector = (deterministic retrieval via Joern/Trivy/SBOM)
+ (LLM reasoning over the *structured* results) → emits **canonical-schema facts** with
`provenance` set by the fixed rules: `proven`/`declared` when the fact is deterministic,
`inferred` when it rests on fuzzy matching or semantic judgment (schema already allows
`inferred`; Doc 2 §2.5 classes NLP-extracted edges as `inferred`). Inert until a
deterministic Cypher verdict reads them. The Wall holds.

---

## 1. Substrate — the "one graph of code" (universal fact schema)

The idea of a single, language-agnostic graph of code facts is mature industrial prior art.
Our canonical schema is squarely in this tradition; "plug in any language" = a per-language
extractor that emits canonical facts.

- **Code Property Graph (CPG)** — Yamaguchi et al., IEEE S&P 2014, *Modeling and Discovering
  Vulnerabilities with Code Property Graphs* (IEEE **Test-of-Time Award 2024**). AST + CFG +
  PDG joined into one property graph; the basis of **Joern**. This is our current code
  substrate. https://joern.io/impact/
- **Kythe** (Google) — language-agnostic code-indexing schema; extractors per language emit a
  common fact format. The canonical "many languages → one fact schema" system.
- **Glean** (Meta) — "collecting, deriving, and querying facts about code"; storage/query
  layer for code facts. Integrates **SCIP**.
- **SCIP / LSIF** (Sourcegraph) — cross-repo, cross-language code-navigation index (defs,
  refs, symbols). Protobuf-typed, ~8× smaller / 3× faster than LSIF.
  https://sourcegraph.com/blog/announcing-scip
- **Stack Graphs** (GitHub) — incremental, language-agnostic name resolution across files.

**Takeaway.** Sentry's canonical schema *is* a code-fact schema à la Kythe/Glean. The
plug-and-play seam is: per input type, a normalizer that emits canonical nodes/edges. Nothing
about "any language" requires rebuilding the engine — only more normalizers.

---

## 2. Polyglot (multi-language) — tractable

- **Joern** builds a CPG for many languages (C/C++, Java, JS/TS, Python, Go, PHP, Kotlin,
  …) behind one query surface — already validated here in Phase 0 for Python.
- **Neo's unified code-search primitives** abstract language syntax: one `Q_ast` "method
  call" query maps to `MethodAccess` (Java), `Call` (Python), `CallExpr` (JS). The pattern
  for language-agnostic collectors.
- **LLMxCPG** (arXiv:2507.16585) — CPG + LLM, **Joern-based taint** context extraction; our
  exact stack (Joern CPG feeding an LLM reasoning layer).

**Takeaway.** Run the right Joern frontend per language; normalize each to the canonical
schema. Language differences are absorbed at the adapter, not the engine. Each new language ≈
extend the CPG adapter's relabeling + a per-language sink catalog.

---

## 3. Cross-service / interface matching — the hard frontier (the real research)

This is where tools silo per-repo. The recovered primitive is a **cross-service edge**:
`(producer endpoint) —channel-id→ (consumer endpoint)`.

- **MScan** — *Detecting Taint-Style Vulnerabilities in Microservice-Structured Web
  Applications*, IEEE (ieeexplore 11023345). **Gateway-centric entry-point identification**
  + a **service dependence graph** that bridges inter-service communication using **unique
  channel identifiers** to correlate an outbound call in one service with inbound data in
  another. The canonical method for cross-service taint.
- **The Microservice Dependency Matrix** — arXiv:2309.02804. Three deterministic phases:
  **(1) Endpoint Extraction** (framework annotations/routes → path, method, params, return),
  **(2) Call Extraction** (client HTTP calls → path, method, params), **(3) Signature
  Matching** (associate calls ↔ endpoints). The extraction is deterministic; the *match* is
  the fuzzy part.
- **Neo** — `Q_inter(service)` detects outgoing **HTTP, RPC, Kafka, WebSocket, GraphQL**;
  assigns each a **channel identifier** (e.g., URL for HTTP); `Q_globalflow` stitches
  intra-service flow (`Q_flow`) then links each inter-service call to its target endpoint by
  channel-id match. Explicitly builds on MScan's channel-identifier idea.
- **Microservice Vulnerability Analysis: A Literature Review** — arXiv:2408.03960. Survey of
  the space and its empirical gaps.
- **Semantic Dependency in Microservice Architecture** — a framework for *defining and
  detecting* semantic (not just syntactic) inter-service dependencies.

**Takeaway / Sentry mapping.** Model a cross-service edge as
`(:Endpoint)-[:CALLS_ENDPOINT {channel_id, provenance:inferred}]->(:Endpoint)`. Extract each
side deterministically (routes via framework annotations; client calls via HTTP-lib call
signatures) → those are `declared`. The **match** (does `fetch('/api/x')` ⟷ `@app.route('/api/x')`)
is inherently fuzzy → the legitimate **agent-collector** job, emitting the edge as `inferred`.
This is precisely the Wall-legal seam for the fleet.

---

## 4. Message-queue / event-driven — same shape, async

- Producer → **topic** → consumer(group). The **channel id is the topic name**; matching is
  the same `(producer, channel, consumer)` correlation as HTTP, minus a synchronous return.
- The runtime analog is **OpenTelemetry context propagation** through Kafka messages — a v3
  (runtime) seam, not v2, but the static edge is recoverable now from producer/consumer
  topic literals.

**Takeaway.** Queue edges reuse the cross-service edge model; `channel_id = topic`. Producer
and consumer registration are deterministic (`declared`); pairing by topic is `inferred` when
topics are dynamic/config-driven.

---

## 5. Containers / IaC — the EASY axis (mature deterministic collectors)

Unlike cross-service, this axis has ready-made deterministic tools — wrap them, normalize to
schema, get `proven`/`declared` facts.

- **Syft** (Anchore) — CycloneDX/SPDX **SBOM** from images/filesystems/dirs. Feeds our
  existing dependency collector directly. https://github.com/anchore/syft
- **Trivy** (Aqua) — one CLI for **image vulns (OS + language pkgs), secrets, IaC misconfig,
  licenses**. Deterministic, CI-ready. **Grype** is an alternative for image vulns.
  https://trivy.dev
- **Checkov / KICS / Hadolint** — Terraform/K8s/Dockerfile misconfig linters.

**Takeaway.** Containers/IaC are wrap-and-normalize. They add a **containment layer** to the
graph: `Image ⊃ Service ⊃ File ⊃ Method`, plus base-image CVEs as `Dependency`/`Finding`
inputs. Highest coverage-per-effort of any axis.

---

## 6. Agentic extraction — the fleet, done soundly

- **Neo** (2605.15569) — grounding + Z3 + conservative fallback (see §0). The blueprint.
- **Argus** (2604.06633) — multi-agent ensemble over CodeQL/Joern/taint; full-chain source→sink.
- **RepoAudit** — autonomous LLM-agent, repository-level auditing (memory + tool use, ReAct).
- **LLMxCPG** (2507.16585) — CPG-guided LLM vuln detection (Joern taint context).
- **VulReaD** (arXiv:2602.10787) / **VUL-RAG** — knowledge-graph-guided vulnerability
  reasoning and RAG over vuln knowledge.
- **LLMs in Software Security: A Survey** — arXiv:2502.07049 (landscape).
- **Holistic Neuro-symbolic** static vuln detection — arXiv:2504.16057.
- **Scalable Compositional Static Taint Analysis** (Sui et al., ICSE'23) — scalable taint,
  the deterministic backbone agents should sit on.

**Common lesson across all of them:** the sound systems put the LLM *on top of* deterministic
program analysis and feed it **structured retrievals**, never raw files as ground truth; they
verify (SMT, cross-check, consensus) and fail conservatively. The unsound ones let the LLM
read code and "decide." Sentry must be the former — which the Wall already mandates.

---

## 7. What "multi-service" forces on the schema (decide these seams now)

Cross-service/container support needs schema extensions (via Doc 1 §9 — identity + provenance
+ flagship flag + invariant + `schema_version` bump). The forward-compat seams:

- **New nodes:** `Service`/`DeployableUnit`, `Image`/`Container`, `Endpoint`, `Channel`
  (route/topic).
- **New edges:** `EXPOSES_ENDPOINT` (service→endpoint, `declared`), `CALLS_ENDPOINT`
  (endpoint→endpoint cross-service, `inferred` via matching), `CONTAINED_IN`
  (file→service→image, `declared`).
- **Containment hierarchy:** `Image ⊃ Service ⊃ File ⊃ Method` — so reachability and
  correlation can be scoped per service and stitched across services.
- **Partitioning:** `scan_id` still the partition; add a `service_id` dimension so a scan of
  a monorepo/mesh holds N services in one partition without collisions.

---

## 8. Recommended reference architecture (synthesis)

**"Neo-style, Wall-preserving universal collectors."**

```
  INGEST (any repo / monorepo / image; local path or git@commit)
     │  inventory: languages, services, manifests, Dockerfiles, IaC
     ▼
  DETERMINISTIC EXTRACTORS  (facts: proven / declared)
     • Joern per language        → CPG: files, methods, calls, RESOLVES_TO, endpoints
     • Syft / SBOM               → Dependency + EXPORTS_MODULE bridge
     • Trivy / Grype             → image + OS-pkg vulns, IaC misconfig, secrets
     ▼
  AGENT-COLLECTORS  (facts: inferred; grounded on the above, never raw files)
     • cross-service interface matching (route ⟷ client call, producer ⟷ consumer)
     • semantic entry-point / sink labeling (is this an attacker-reachable surface?)
     • all output = canonical edges w/ provenance:inferred, inert
     ▼
  ONE CANONICAL GRAPH  (Neo4j; scan_id + service_id partition; Image⊃Service⊃File⊃Method)
     ▼
  DETERMINISTIC CYPHER VERDICTS  (the Wall's read side; the only verdict authority)
     • reachability from attack surface (incl. cross-service channel-id stitching)
     • correlation: which findings intersect on one reachable surface
     • confidence = weakest-edge over the evidence path (proven>declared>inferred)
```

Cross-service edges via **channel-id matching (MScan/Neo)**. Everything the fleet produces is
`inferred` and inert; deterministic queries decide. Prove narrow first: one small **polyglot,
multi-service** target (2 services, 2 languages, 1 cross-service call, 1 Dockerfile) before
breadth.

---

## Sources

- CPG / Joern (Yamaguchi 2014, ToT 2024): https://joern.io/impact/
- SCIP / Glean (Meta) / LSIF: https://sourcegraph.com/blog/announcing-scip
- Neo — agentic polyglot cross-service: https://arxiv.org/abs/2605.15569
- Argus — multi-agent ensemble, full-chain: https://arxiv.org/pdf/2604.06633
- MScan — microservice taint (IEEE): https://ieeexplore.ieee.org/document/11023345/
- Microservice Dependency Matrix: https://arxiv.org/pdf/2309.02804
- Microservice Vulnerability Analysis (survey): https://arxiv.org/html/2408.03960v1
- LLMxCPG (CPG + LLM, Joern taint): https://arxiv.org/html/2507.16585v1
- VulReaD (KG-guided reasoning): https://arxiv.org/pdf/2602.10787
- LLMs in Software Security (survey): https://arxiv.org/pdf/2502.07049
- Holistic neuro-symbolic detection: https://arxiv.org/pdf/2504.16057
- Compositional static taint (Sui, ICSE'23): https://yuleisui.github.io/publications/icse23.pdf
- Scalable defect detection via graph traversal: https://arxiv.org/pdf/2406.08098
- Trivy: https://trivy.dev  •  Syft: https://github.com/anchore/syft
