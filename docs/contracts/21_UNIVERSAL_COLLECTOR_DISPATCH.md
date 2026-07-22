# Doc 21 — Universal Collector & Dispatch Layer

| Field | Value |
|---|---|
| **Document** | 21 — Universal Collector & Dispatch Layer |
| **Tier** | 2 — Collectors (generalization of Docs 7–10) |
| **Status** | DRAFT FOR REVIEW |
| **Conforms upward to** | Docs 1–3 (LOCKED), 7–10 (collectors), 18 (seams), 20 (downstream map) |
| **Companion files** | `dispatch/` (inventory + router), `collectors/adapters/` (per-substrate) — *not yet built* |
| **Verified** | **NOT YET.** Design draft. The schema seams in §8 are Doc 1 §9 **proposals**, unapplied to `schema.json`. Nothing here has a green gate. |
| **Built in** | The universal-collector track (post-P6; the data plane P0–P6 is `plan_complete`) |
| **Repo path** | `docs/contracts/21_UNIVERSAL_COLLECTOR_DISPATCH.md` |

> **How Claude Code must use this document.** This generalizes the gold-case collectors (Docs 8–10, which are Python-`ast`, single-file, hand-fed) into a layer that ingests **any repo, any language, any number of services** and produces **one correlated graph** — *broad by design, up front*. It is **DESIGN, not implementation**: the §8 schema seams are §9 **proposals**; applying them (edit `schema.json`, add invariants + their gates, bump `schema_version`) is a separate, human-approved, gated step. **The Wall is unchanged (CLAUDE.md §0):** every layer here is *collection* (below the Wall); the deterministic verdict query (Doc 20 control plane) remains the only decider. Nothing in this doc lets an LLM decide a verdict.

---

## 1. Purpose and the broad-first principle

The gold collectors proved the Wall on one file / one language / one CVE. This layer makes the same machinery **universal**. The organizing rule the author has set is **broad first**:

- **Design broad, up front.** The superset schema (§8), the inventory profiler (§3), the dispatch router (§4), the substrate + agentic fleet (§5), and the correlation model (§7) are specified for **all** languages/services/finding-classes from day one. We do **not** ship a Python-only shape and retrofit; every language and service maps into shapes that already exist.
- **Prove per-capability.** Broad *design* does not mean unproven *coverage*. Each capability (a language frontend, a finding class, the cross-service edge) is *trusted* only once it lands with a both-polarity fixture (Doc 11, CLAUDE.md §1.4). This is validation cadence, not a narrowing of scope — the two live on different axes.
- **Degrade gracefully, never silently.** Where a repo maps cleanly we emit strong (`proven`/`declared`) facts; where it maps poorly we emit `inferred`/`indeterminate` — always **stored correctly, always labeled**. Provenance + confidence + the fail-closed `indeterminate` verdict encode the breadth×depth gradient into the data, so "works on any repo" is a *defensible* claim (correct, comparable graph for any input) rather than a promise to find every bug.

The convergent prior art for "broad **and** deep at once" is a **unified intermediate representation + one interprocedural engine + per-language frontends** (Joern's CPG; Ant Group's YASA "Unified AST", arXiv:2601.17390; CodeQL's relational DB). Sentry's canonical schema **is** that unified IR. This layer is the ingest/dispatch/normalize machinery that feeds it.

## 2. The layered architecture

```
 INGEST        repo @ commit ─▶ scan_id + commit_sha                    ← the pin
──────────────────────────────────────────────────────────────────────────────
 L0 INVENTORY  [DETERMINISTIC — a FACT] tokei/Linguist · Syft→SBOM ·
               Docker/compose/k8s parse · framework route detection
               ▶ languages, dependencies, services, images, entry points+exposure
──────────────────────────────────────────────────────────────────────────────
 L1 DISPATCH   [LLM ROUTER — the ONE Wall-legal LLM decision] reasons over the L0
               FACT ▶ selects substrate + collectors per service-slice, by
               PRESENCE + ROLE (an exposed 2%-LOC gateway outranks 60% internal libs)
──────────────────────────────────────────────────────────────────────────────
 L2 COLLECT    DETERMINISTIC SUBSTRATE (proven/declared): Joern (CPG depth, primary) ·
               CodeQL (deepest, opt) · Semgrep/Opengrep (breadth net) ·
               Trivy/Grype/Syft/OSV (deps · IaC · containers · secrets)
               AGENTIC FLEET (inferred; Neo/Argus pattern, grounded on the substrate,
               NEVER raw files): semantic sink/entry-point labeling · cross-service
               channel-id matching · build-time schema/query drafting
──────────────────────────────────────────────────────────────────────────────
 L3 NORMALIZE  [normalize-before-write, ENFORCED] ▶ ONE superset schema; identity +
               partition(scan_id, service_id) + provenance stamped; off-contract
               rejected; generic Observation bucket ⇒ nothing is ever unstorable
──────────────────────────────────────────────────────────────────────────────
 L4 CORRELATE  one graph:  Image ⊃ Service ⊃ File ⊃ Method  +
               cross-service  (CpgCall)-[:CALLS_ENDPOINT{channel_id}]->(Endpoint)
══════════════════════════════════ THE WALL ═══════════════════════════════════
 L5 VERDICT    [DETERMINISTIC CYPHER — the ONLY decider] verdict-query library, one
               query per SHAPE · strict/provisional/indeterminate · weakest-edge cap
──────────────────────────────────────────────────────────────────────────────
 L6 INTERACT   narrator (read-only) · chat · human triage (provenance=human)
```

**What exists (P0–P6):** the superset framework + schema (L3), a Python-`ast` CPG adapter (L2 — to be superseded by a Joern-backed adapter), the dependency bridge + reference graph, the flagship verdict + RBAC Wall (L5), the gate methodology. **What this doc adds:** L0, L1, the L2 breadth substrate + agentic fleet, L4 correlation, and the §8 schema seams that make it possible.

## 3. L0 — Inventory (the deterministic profile)

The profile is a **fact**, produced by deterministic tools, not an LLM guess:

| Signal | Tool (wrap-and-normalize) | Emits |
|---|---|---|
| Languages + LOC | `tokei` / GitHub Linguist | per-language presence + weight |
| Dependencies | Syft → CycloneDX SBOM | `Dependency` (existing collector, Doc 9) |
| Services / deploy units | docker-compose / k8s / build manifests | `Service`, `Image` (§8) |
| Containers / base images | Dockerfile / image parse | `Image` (§8) |
| Entry points + exposure | framework route/handler detection | `EntryPoint` / `Endpoint` (§8) |

L0 writes only facts and is fully deterministic → `declared` (from a manifest) or `proven` (directly observed). It is the input the router reasons over; the router never re-derives it.

## 4. L1 — Dispatch (the router; the one Wall-legal LLM seat)

Selecting *which collector to run next when evidence is missing* is the single action CLAUDE.md §0 grants the LLM. The router:

- reads the L0 profile (structured facts, not raw files),
- for each service-slice, picks the **substrate** (Joern / CodeQL / Semgrep frontend for that language) and the collectors to run,
- dispatches on **presence + attack-surface role**, not raw LOC % (percentage orders cost/priority; it never decides what to skip — a small exposed service outranks a large internal library),
- may run coarse-to-fine (MulVul's Router→Detector pattern, arXiv:2601.18847), but *grounded on the deterministic L0 fact*, not on an LLM guess about the code.

The router chooses collectors; it never emits a verdict. Its choices are logged (auditable) but carry no verdict authority.

## 5. L2 — Collect (substrate + fleet)

**Deterministic substrate** (the depth + breadth backbone; `proven`/`declared`):
- **Joern** — primary depth engine. Open-source polyglot CPG (C/C++/Java/JVM-bytecode/JS/Python/Kotlin/Go/PHP/binary), interprocedural via a pre-resolved call graph. Its CPG maps natively onto the canonical 7-label code subset — the least-lossy substrate for this schema. Already installed.
- **CodeQL** — optional deepest interprocedural taint across ~13 languages (the substrate Neo and Argus both chose). Trade-offs: proprietary (free for OSS), build required for compiled languages.
- **Semgrep Pro / Opengrep** — the breadth net (12–30 languages, cross-function; cross-file in Pro, degrades past ~1000 files). Wide, shallow, cheap — the long tail.
- **Trivy / Grype / Syft / OSV-Scanner** — deps, IaC misconfig, container/base-image CVEs, secrets. Deterministic, image/repo-scale.

**Agentic fleet** (the fuzzy layer; `inferred`; Neo/Argus pattern): grounded on the substrate's **structured retrievals, never raw files** (the soundness rule both Neo and Argus attribute their results to). Jobs: semantic labeling (is this a privileged op / an entry point / a sink?), cross-service channel-id matching (§7), and **build-time** drafting of schema extensions and verdict queries (proposals, inert until a gate ratifies — §10).

Every collector is a Doc 7 framework subclass: it **normalizes to the canonical schema before write**, and a non-conformant record raises `SchemaConformanceError` and never becomes a write.

## 6. L3 — Normalize (superset + the escape-hatch)

Every fact, whatever engine produced it, lands in the **one superset schema** with identity (NODE KEY / synthesized `uid`), partition (`scan_id`, `commit_sha`, and the new `service_id`), and provenance stamped at write time. The structure is **rigid**; the *content* is per-repo dynamic. For anything a specialized collector cannot yet map to a first-class shape, the generic **`Observation`** node (§8) is a pre-declared home — so **nothing is ever unstorable**, and the unknown arrives as an honest low-confidence `inferred` fact rather than a schema mutation. (This mirrors the reference graph's `ExtractedEntity`.)

## 7. L4 — Correlate (containment + cross-service)

Two correlations turn N per-language subgraphs into one graph:

- **Containment** — `Image ⊃ Service ⊃ File ⊃ Method`, via `SERVICE_IN_IMAGE` and `FILE_IN_SERVICE` (§8). Scopes reachability per service and lets findings be attributed to a deployable unit.
- **Cross-service edge** — `(CpgCall)-[:CALLS_ENDPOINT {channel_id}]->(Endpoint)-[:ROUTES_TO]->(CpgMethod)` (§8). The outbound client call in service A is matched to the target endpoint in service B by **channel identifier** (URL / topic / RPC method), the recovered primitive from MScan and Neo. Modeling the edge *from* `CpgCall` lets the existing reachability walk cross the service boundary with no new traversal logic: `EntryPoint → … → CpgCall → CALLS_ENDPOINT → Endpoint → ROUTES_TO → CpgMethod → …` continues in service B. The match is heuristic → `inferred` (§9), which caps any cross-service finding at `provisional`.

## 8. The schema seams (Doc 1 §9 proposal — NOT yet applied)

These are the exact additions the universal layer requires, written in `schema.json`'s own shape so they can be lifted in verbatim when ratified. **They are proposals.** Applying them = the §9 ritual: paste these into `schema.json`, add each invariant's gate to `gate_registry.yaml` (so `test_registry_coverage` stays green), land a both-polarity fixture per capability, bump `schema_version` to `2.0.0-draft.5`, human approves.

### 8.1 Partition extension

```json
"partition_keys": {
  "system_graph": ["scan_id", "commit_sha", "service_id"],
  "rule": "service_id disambiguates services within one scan of a monorepo/mesh. Code/service/container-layer nodes carry service_id; dependency/secret/config nodes carry it when service-scoped. One scan_id partition may hold N services. Backward-compatible: single-service scans use a constant service_id."
}
```

### 8.2 New nodes

```json
"Service": {
  "database": "system", "layer": "service",
  "description": "A deployable unit (microservice, worker, function). The correlation anchor: reachability is scoped per Service and stitched across Services.",
  "node_key": ["scan_id", "service_id"],
  "required_properties": {
    "scan_id": "STRING", "commit_sha": "STRING", "service_id": "STRING",
    "name": "STRING", "provenance": "STRING (provenance enum)"
  },
  "optional_properties": {"primary_language": "STRING", "framework": "STRING", "root_path": "STRING"},
  "provenance_default": "declared", "provenance_allowed": ["declared", "inferred", "human"],
  "required_for_flagship": false
},
"Endpoint": {
  "database": "system", "layer": "service",
  "description": "An externally-addressable interface of a Service (HTTP route, RPC method, queue-topic consumer). The target side of a cross-service call; ROUTES_TO its handler CpgMethod.",
  "node_key": ["scan_id", "uid"],
  "required_properties": {
    "scan_id": "STRING", "commit_sha": "STRING", "service_id": "STRING", "uid": "STRING",
    "kind": "STRING (http|rpc|grpc|topic|graphql|...)",
    "channel_id": "STRING (URL path | topic | rpc method — the correlation key)",
    "exposure": "STRING (exposure enum)", "provenance": "STRING (provenance enum)"
  },
  "optional_properties": {"http_method": "STRING", "route": "STRING"},
  "provenance_default": "declared", "provenance_allowed": ["proven", "declared", "inferred", "human"],
  "required_for_flagship": false
},
"Image": {
  "database": "system", "layer": "container",
  "description": "A container image / deployable artifact. Top of the containment hierarchy; carries base-image CVE inputs.",
  "node_key": ["scan_id", "uid"],
  "required_properties": {
    "scan_id": "STRING", "commit_sha": "STRING", "uid": "STRING",
    "image_ref": "STRING (repo@digest or repo:tag)", "provenance": "STRING (provenance enum)"
  },
  "optional_properties": {"base_image": "STRING", "digest": "STRING"},
  "provenance_default": "declared", "provenance_allowed": ["declared", "inferred"],
  "required_for_flagship": false
},
"Observation": {
  "database": "system", "layer": "generic",
  "description": "The escape-hatch. A typed low-fidelity fact a specialized collector cannot yet map to a first-class shape. Keeps 'nothing is unstorable' true without mutating the schema per repo. NEVER proven (a proven fact deserves a real shape). Analogue of reference ExtractedEntity.",
  "node_key": ["scan_id", "uid"],
  "required_properties": {
    "scan_id": "STRING", "commit_sha": "STRING", "uid": "STRING",
    "kind": "STRING (typed category, e.g. 'suspected_sink'|'framework_route'|'unresolved_symbol')",
    "provenance": "STRING (provenance enum; never 'proven')"
  },
  "optional_properties": {"service_id": "STRING", "subject_uid": "STRING (node this annotates)", "summary": "STRING", "file_path": "STRING", "line": "INT"},
  "provenance_default": "inferred", "provenance_allowed": ["declared", "inferred", "human"],
  "required_for_flagship": false
}
```

### 8.3 New relationships

```json
"SERVICE_IN_IMAGE": {
  "database": "system", "from": "Service", "to": "Image",
  "description": "Containment: this Service is deployed in this Image. Declared from Dockerfile/compose/build manifest.",
  "required_properties": {"scan_id": "STRING", "provenance": "STRING (declared if from a build manifest else inferred)"},
  "provenance_allowed": ["declared", "inferred"], "required_for_flagship": false, "crosses_wall": false
},
"FILE_IN_SERVICE": {
  "database": "system", "from": "CpgFile", "to": "Service",
  "description": "Containment: this file belongs to this Service (by root_path/ownership). Declared from the repo/service layout.",
  "required_properties": {"scan_id": "STRING", "provenance": "STRING (declared)"},
  "provenance_allowed": ["declared", "inferred"], "required_for_flagship": false, "crosses_wall": false
},
"EXPOSES_ENDPOINT": {
  "database": "system", "from": "Service", "to": "Endpoint",
  "description": "This Service declares this externally-addressable Endpoint. Declared from framework routes/annotations.",
  "required_properties": {"scan_id": "STRING", "provenance": "STRING (declared if route/annotation extracted else inferred)"},
  "provenance_allowed": ["declared", "inferred", "human"], "required_for_flagship": false, "crosses_wall": false
},
"ROUTES_TO": {
  "database": "system", "from": "Endpoint", "to": "CpgMethod",
  "description": "This Endpoint dispatches to this handler method — the service-side analogue of ENTERS_AT. Reachability continues from the handler via CONTAINS_CALL/RESOLVES_TO.",
  "required_properties": {"scan_id": "STRING", "provenance": "STRING (proven if the handler binding is static else inferred)"},
  "provenance_allowed": ["proven", "declared", "inferred"], "required_for_flagship": false, "crosses_wall": false
},
"CALLS_ENDPOINT": {
  "database": "system", "from": "CpgCall", "to": "Endpoint",
  "description": "THE CROSS-SERVICE EDGE. An outbound client call in one Service targets an Endpoint in another, matched by channel_id (MScan/Neo). Always inferred in v2 (channel-id string match is heuristic); proven is reserved for v3 runtime-confirmed. Caps any cross-service finding at provisional. The v4 traversal-condition seam rides here.",
  "required_properties": {"scan_id": "STRING", "channel_id": "STRING", "provenance": "STRING (inferred in v2)"},
  "provenance_allowed": ["inferred", "proven", "human"], "required_for_flagship": false, "crosses_wall": false
}
```

### 8.4 New invariants (each needs a gate before it is applied)

```json
"INV-PART-SERVICE":  "Every service/container-layer node carries service_id.",
"INV-XSERVICE-PROV": "Both-polarity: a CpgCall whose channel_id matches an Endpoint's channel_id gets a CALLS_ENDPOINT edge (FIRE); a non-matching literal gets none (SILENT). Guards the fuzzy match against silent over/under-linking.",
"INV-XSERVICE-CAP":  "Any Finding whose evidence path includes a CALLS_ENDPOINT edge has confidence != 'strict' (the weakest-edge cap holds across the service boundary). The load-bearing soundness invariant for cross-service reachability.",
"INV-OBS-NOPROVEN":  "No Observation node carries provenance='proven' (the escape-hatch never claims proof)."
```

### 8.5 Proposed change_log entry

```json
{
  "version": "2.0.0-draft.5",
  "procedure": "Doc 1 Section 9 extension",
  "authorizes": "Doc 21 (Universal Collector & Dispatch) + research brief docs/research/universal_collectors_landscape.md Sections 7-8; the MScan/Neo channel-identifier cross-service primitive; YASA/Joern unified-IR breadth+depth pattern.",
  "summary": "Add the multi-service / container correlation surface. New partition dimension service_id. New system nodes Service, Endpoint, Image, and the generic Observation escape-hatch. New system edges SERVICE_IN_IMAGE, FILE_IN_SERVICE, EXPOSES_ENDPOINT, ROUTES_TO, and the cross-service CALLS_ENDPOINT (inferred, channel-id matched). New invariants INV-PART-SERVICE, INV-XSERVICE-PROV, INV-XSERVICE-CAP, INV-OBS-NOPROVEN. Provenance derivation rules for the new edges are fixed (Doc 21 Section 9), never a model judgement. Proof is neo4j-marked and skipped until the dispatch layer + a polyglot multi-service fixture exist."
}
```

## 9. Provenance derivation rules for the new edges (fixed; Doc 2 §2.5 extension)

Never a model judgement — a fixed function of the fact, exactly like the RESOLVES_TO / EXPORTS_MODULE / MATCHES_CPE rules:

- **`EXPOSES_ENDPOINT`** — `declared` if the route/endpoint is extracted from a framework annotation or a declared manifest; else `inferred`.
- **`ROUTES_TO`** — `proven` if the handler binding resolves statically to exactly one method (static route table); else `inferred`.
- **`CALLS_ENDPOINT`** — `inferred` in v2, always (channel-id string matching is heuristic). `proven` is reserved for v3 (a runtime trace confirms the call actually crossed). This is what deterministically caps cross-service findings at `provisional`.
- **`SERVICE_IN_IMAGE` / `FILE_IN_SERVICE`** — `declared` from a build manifest / repo layout; else `inferred`.
- **`Observation`** — `inferred` by default; `declared` only if it comes verbatim from an authoritative manifest; **never `proven`**.

## 10. The Wall, preserved

- **Everything L0–L4 is collection** — inert facts, below the Wall. **L5 (deterministic Cypher) is the only decider**; L6 (narrator/chat/triage) only reads/annotates.
- **The LLM's reach is bounded to two sanctioned spots:** the L1 router (choose collectors) and the agentic fleet (emit `inferred` facts, grounded on structured retrievals — never raw files as truth). Neither writes a verdict.
- **Build-time proposals cross the Wall inertly.** An LLM may draft a schema seam (§8) or a verdict query; it is inert until a deterministic gate (both-polarity fixtures + review + `schema_version` bump) accepts it. Draft-at-build-time is allowed; decide-at-scan-time is not.
- **RBAC extends, never weakens (Doc 3 §7).** New collector engines run under `collector_role` (write facts only). The cross-service fleet gets no new verdict grant. `narrator_role` stays zero-write. A future `runtime_collector_role` (v3) is additive.

## 11. Broad-first build cadence

Broad **design**, per-capability **proof**, honest **degradation**:

- **Coverage tiers (all stored correctly; differing in depth):** **A** — mainstream language + known framework (Joern/CodeQL) → `strict`/`provisional`. **B** — heavy dynamic/reflective / unmodeled framework → mostly `inferred`/`indeterminate`. **C** — no CPG frontend, or pure IaC/config → dependency/secret/config/containment facts, no deep reachability. The router records the tier; the verdict layer never treats B/C silence as safe (fail-closed `indeterminate`).
- **The first proof is a polyglot multi-service spike** (the narrow proof *inside* the broad design): one Python + Go, 2-service target, one cross-service call, one Dockerfile. Inventory → dispatch → Joern facts both languages → **one** `CALLS_ENDPOINT` edge → deterministic verdict, **both polarities**. Green ⇒ the whole layer is proven end-to-end on real, previously-unseen code.
- **Then broaden, each as one both-polarity proof:** +language (frontend + fixture), +finding class (one verdict-query shape + fixture), +depth (CodeQL where needed), +breadth net (Opengrep long tail), +more agentic stitching. The superset makes each additive — a mapping into shapes that already exist, never a rewrite.

## 12. Phase mapping

This opens the **universal-collector track**, sequenced **after** the `plan_complete` data plane (P0–P6) and alongside/under the control plane (Doc 20 Stage 1). It is not part of the frozen P0–P6 sequence; it is a new blocking sub-sequence with its own gates, each capability human-approved. The §8 seams are applied only when their gates exist and pass — breadth never precedes the narrow proof.

## Downstream / Forward
- **Consumed by (downstream):** the control-plane verdict library (Doc 20 Stage 1) reads the correlated graph — cross-service reachability queries traverse `CALLS_ENDPOINT`; per-service scoping uses containment. The narrator surfaces service-scoped findings; triage disposes them.
- **Seams kept open (Doc 18):** **A** — `CALLS_ENDPOINT` and `RESOLVES_TO` carry the v4 traversal-condition property (unset in v2). **B** — `service_id` generalizes toward the v3/v4 event axis. **E** — MERGE-by-key keeps ingestion incremental. **F** — fact-writers only, never `Finding`s.
- **v2 leaves empty / v3–v4 fills:** `CALLS_ENDPOINT` gains `proven` from runtime confirmation (v3); traversal conditions on edges fire at run time (v4); the schema shapes do not change.

---

*End Doc 21. It generalizes Docs 7–10 into a broad-first, Wall-preserving universal collector + dispatch layer, and writes out the exact §9 schema seams (Service / Endpoint / Image / Observation; the containment and cross-service edges; service_id; four new invariants) as proposals. Applying the seams and building the layer is the next step — gated, per-capability, both-polarity, human-approved.*
