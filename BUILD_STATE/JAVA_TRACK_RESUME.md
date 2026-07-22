# Java Detection Track — RESUME (handoff 2026-07-06)

Read this to pick up exactly. Branch: **`control-plane`**. Working tree: **clean** (code committed; `docs/robustness/` run-scratch is untracked and can be ignored — preflight skips it).

## TIER 2 TAINT — BUILT + GREEN + owner-APPROVED (2026-07-06)

Source→sink taint capability (incl. the §11 interproc stitch) is built end-to-end, all gates green + §1.4-falsified, and **owner-APPROVED 2026-07-06**.

- **§9 schema edge `FLOWS_TO`** (CpgCall→CpgCall, optional `arg_index`, provenance proven|inferred): `schema.json` bumped to `2.0.0-draft.6` + `INV-FLOWS-TO`. Owner approved the edge 2026-07-06. Gate `G-TAINT-SCHEMA`.
- **Adapter `collapse_flows`** (`collectors/joern_adapter.py`): a CALL→CALL collapse of Joern's `REACHING_DEF` DDG that bypasses `IDENTIFIER`/`LITERAL`/`<operator>.*` (transparent) and records the entered `arg_index`. Prune (`fixtures/docling_cpg/prune_graphson.py`) keeps `REACHING_DEF`+`ARGUMENT`+`IDENTIFIER`/`LITERAL`. Gate `G-TAINT-ADAPTER`.
- **Verdict `reachable_tainted_sink`** (`verdict/reachable_tainted_sink.py` + registry): FIRES iff a taint SOURCE reaches a SINK's DANGEROUS arg via `FLOWS_TO*` AND the sink is reachable. Two axes, both falsified. Gate `G-TAINT-VERDICT`.
- **Catalog `dispatch/taint_catalog.py`** + driver binding (`_flow_records`/`_taint_source_records`/`_taint_sink_records`/`_run_reachable_tainted_sink` + `_VERDICT_BINDINGS`). Sources: `Map.get`, `HttpServletRequest.getParameter`. Sinks (dangerous_arg verified vs real captures): SQLi `JdbcTemplate.query` a1, cmdi `Runtime.exec` a1, path `Paths.get` a1, redirect `sendRedirect` a1, XSS `PrintWriter.write` a1, LDAP `DirContext.search` **a2** (filter). Gates `G-TAINT-SQLI-E2E`, `G-TAINT-BREADTH-E2E`, `G-TAINT-INTEGRATION`.
- **Fixtures** `fixtures/java_tier2_gold/` — 12 tiny both-polarity javasrc captures + `capture.sh`. Full no-DB suite **303 passed**.
- **§11 INTERPROCEDURAL STITCH — BUILT + green (2026-07-06).** `collapse_flows` now stitches caller arg `i` → resolved callee param `i` (via the `CALL`→`METHOD` edge + `AST` `METHOD`→`METHOD_PARAMETER_IN`) and continues the walk into the callee; boundary-crossing flows are `inferred`, intraproc stay `proven`. Prune keeps the `AST` METHOD→param edges; all 14 `java_tier2_gold` fixtures re-captured. Gate `G-TAINT-INTERPROC-E2E` (both-polarity + stitch-disabled falsification). Live VulnerableApp SQLi now spans `getCarInformationLevel1/2/3` + `doesCarInformationExists*` across controller→service (was Level1/2 only). Full no-DB suite **305 passed**.
- **REMAINING LIVE GAP (honest, distinct from the stitch):** the 5 non-SQLi classes fire on the intraproc **and** interproc fixtures but stay SILENT on the live app. Cause is **source/sink catalog coverage, not the stitch**: VulnerableApp receives input via Spring `@RequestParam`/`@PathVariable`/`@RequestBody` **method parameters** (a parameter-taint source) — but `dispatch/taint_catalog.SOURCES` only models CALL sources (`Map.get`, `getParameter`), and `_taint_source_records` only scans `CpgCall` nodes, never `METHOD_PARAMETER_IN`. The app's sink FQNs for those classes may also differ from the catalog. NEXT: add a **parameter-taint source model** (treat annotated controller params as sources) + verify each class's real sink FQN in the app. Then the 5 classes light up live.
- Spec `docs/superpowers/specs/2026-07-06-java-tier2-taint-design.md`; plan `docs/superpowers/plans/2026-07-06-java-tier2-taint.md`. Commits on `control-plane` after `51448bc`.

---
### (prior handoff below — Tier 1)

## What is DONE (committed)

- **Java Tier-1 detection layer: ALL 4 UNITS BUILT + both-polarity green** (`7aae2cf`, `8fd5d40`, `4fb4612`, `4ee3cdc`). Spec: `docs/superpowers/specs/2026-07-05-java-tier1-detection-design.md`.
  - **Unit 0 — fqn candidate-set** (`dispatch/driver._fqn_candidates` + `_sink_records` fqns; `sink_catalog._spec_for` multi-candidate): a call matches the catalog on EITHER its regex callee OR its `method_full_name` split at ':'. Unblocks Java instance/chained calls (`Runtime.getRuntime().exec` regex gives the receiver; mfn gives `java.lang.Runtime.exec`) while keeping the Python north-star byte-identical (its mfn is the file-scope `yaml.py:<module>.load`, so the regex candidate is what matches).
  - **Unit 1 — weak crypto**: `javax.crypto.Cipher.getInstance` (DES/RC4/ECB) + `java.security.MessageDigest.getInstance` (MD2/4/5, SHA-1). Argument-literal predicates, **silent-on-unknown** (deliberate correction vs yaml.load — no documented unsafe default).
  - **Unit 2 — XXE**: sibling-call predicate + the driver's `sibling_calls` plumbing (other calls sharing `enclosing_method`, off CONTAINS_CALL — structural, not dataflow, no new schema). Sinks: Unmarshaller.unmarshal, SAXParser.parse, SAXParserFactory.newSAXParser, DocumentBuilder.parse. Safe iff a sibling setFeature disables the external-entity surface.
  - **Unit 3 — insecure deser**: `ObjectMapper.readValue`, reuses Unit 2's plumbing. Dangerous iff a sibling enables default typing without a PolymorphicTypeValidator.
  - **Proven:** 4 inert both-polarity gates under `docs/robustness/proposed_gates/test_java_tier1_unit{0,1,2,3}_*.py` (**35/35**, real docling+java_gold captures + real sibling-plumbing over synthetic graphs). Full no-DB suite **237 passed, 0 regressions**. §1.4 falsification sweep: all 4 discriminators proven load-bearing. **Live `sentry scan ./VulnerableApp-master`: was 0 findings → now 5 dangerous+reachable sinks (2 weak-crypto + 3 XXE), 5 correctly SILENT (strong MessageDigest ×3 + safe Jackson ×2), `check_invariants` CLEAN.**
  - **REGISTERED + APPROVED (owner approved 2026-07-05):** the 4 no-DB gates are in `gate_registry.yaml` (`G-JAVA-T1-FQN-CANDIDATES` / `-WEAK-CRYPTO` / `-XXE` / `-INSECURE-DESER`), test files relocated `docs/robustness/proposed_gates/` → `tests/`. Full no-DB suite **272 passed**, registry-coverage green.
  - **Captured-CPG e2e gate (repeatable in CI without Joern): BUILT + registered** — `G-JAVA-T1-E2E` (`tests/test_java_tier1_e2e.py`) over committed tiny javasrc2cpg captures `fixtures/java_tier1_gold/` (6 both-polarity: crypto/xxe/deser × vuln/safe; sources + `capture.sh` + pruned graphsons ~45KB each). Drives the real `findings_for_captured_cpg` path: each vulnerable FIRES / each safe SILENT (6/6). Falsified: regex-only fqn → all 3 vulnerable RED (every Java sink needs Unit 0's mfn candidate — the catalog is full-FQN-keyed); symbol-only → safe RED. Full no-DB suite **278 passed**. The live VulnerableApp scan remains the whole-target proof.
- **Control-plane track (Doc 23): all 12 `cp.*` units built to green via the fleet, committed** (`de841d7`). `sentry scan <local-path>` runs end-to-end.
- **`harness/verify_repo.py` — the repo acceptance / self-healing loop — BUILT + TUNED** (7 TDD tasks, 15 unit tests green). Live-scans a repo, logs each failure to append-only `docs/robustness/VERIFY_EVENTS.log`, and per failure runs a bounded (`MAX_ITERS=3`) DEBUGGER↔MANAGER loop of headless `claude -p` sessions → generalizing fix + INERT both-polarity gate under `docs/robustness/proposed_gates/` + postmortem; MANAGER fail-closed; `git diff` guard rejects any touch of `tests/`/`fixtures/`/`gate_registry.yaml`/`schema/`; STOPS for human review, never approves/registers.
  - Config: `DEBUGGER_MODEL` + `MANAGER_MODEL` = `claude-opus-4-8` (separate sessions = independence), `MAX_TURNS=80`. **Lesson learned:** 30 turns was too few — agents exhausted turns before finishing fix→gate→postmortem→ledger and the loop spun forever. Fable-at-medium as debugger also failed this way; back on Opus.
  - Dispute resolution + "off-limits" rule are baked into `harness/prompts/roles/repo_debugger.tmpl.md` / `repo_manager.tmpl.md`: agents may NOT read the target repo's solution/answer key; disputes resolved by re-running the gate, not persuasion.
  - Plan doc: `docs/superpowers/plans/2026-07-05-repo-verification-loop.md`.
- **Java CPG adapter: DONE / works.** `sentry scan ./VulnerableApp-master` builds a real Java CPG — **14,558 nodes / 17,039 edges**, `CpgMethod`/`CpgCall`, resolved `method_full_name`, `RESOLVES_TO` present. `collectors/joern_adapter.py` is language-agnostic; Java (`javasrc2cpg`) is wired + installed. **No adapter work needed.**
- The `str→Path` seam bug the loop found + fixed (manager-verified 5/5) is committed (`dc4c3c6`).
- CLAUDE.md §10 refreshed + committed (`588ba97`).

## The PROBLEM to solve (the track)

`sentry scan ./VulnerableApp-master` returns **0 findings** — NOT because the app is safe (it's deliberately vulnerable), but because **detection is Python-narrow**: the front door binds only 2 collectors (`joern_adapter`, `dependency_collector`) + **2 of 5 verdicts** + a **1-sink catalog (`yaml.load`)** into `run_verdicts`/`_run_task`. The Java vulns are all present in the graph; nothing looks for them.

**Decision made (owner):** build the WHOLE Java detection layer, phased (narrow-first, §9), driven by the `verify_repo` loop, and it must work well on re-runs. Also **wire optional Neo4j persistence into the scan** so the graph is viewable every run.

## Key architecture fact that shapes everything

The engine (`verdict/reachable_dangerous_sink.py`) does **REACHABILITY + arg-safety, NOT taint.** It fires iff a call the sink catalog judged *intrinsically* dangerous is reachable from an exposed entry point. There are **no dataflow edges** in the captured CPG (only `RESOLVES_TO`/`CONTAINS_CALL`/`DEFINED_IN`). So Java splits into two tiers:

- **Tier 1 — arg/config-decidable (fits today's engine):** XXE, weak crypto, insecure deserialization. Just add sink signatures + both-polarity gates.
- **Tier 2 — taint-required (NEW capability needed):** SQLi, LDAP, path traversal, open redirect, command injection, XSS. Need source→sink dataflow (capture Joern's flows + a taint verdict). Bigger build.

## Confirmed Java sink FQNs found in the VulnerableApp graph (reference — NOT the answer key)

(These are `method_full_name` values observed in the CPG; found by graph inspection, not by reading the app's `ExpectedIssue` benchmark, which stays OFF-LIMITS.)

- **SQLi (Tier 2):** `org.springframework.jdbc.core.JdbcTemplate.query`
- **XXE (Tier 1, arg/config-sensitive — best first, mirrors yaml.load):** `javax.xml.parsers.SAXParserFactory.setFeature` / `.newInstance`
- **Path traversal (Tier 2):** `java.nio.file.Paths.get`, `Path.resolve`, `Path.toFile`, `PathTraversalVulnerability.readFile`
- **File upload (Tier 2):** `org.springframework.web.multipart.MultipartFile.getOriginalFilename`
- **LDAP injection (Tier 2):** `LDAPInjectionVulnerability.searchUsers` / `.searchEntries`
- **Open redirect (Tier 2):** `Http3xxStatusCodeBasedInjection.getURLRedirectionResponseEntity`
- **Insecure deserialization (Tier 1):** `com.fasterxml.jackson.databind.ObjectMapper.readValue`
- **Weak crypto (Tier 1):** `javax.crypto.Cipher.init/doFinal`, `java.security.MessageDigest.digest`
- **Taint SOURCE (for Tier 2):** `java.util.Map.get` (= `queryParams.get(...)`, HTTP request params)

## Gotchas (remember)

- `driver.scan` is **DB-independent** — computes findings in memory, writes NOTHING to Neo4j. To SEE the graph you must persist it (that's the wiring TODO).
- **Joern** located via `$JOERN_HOME` / `~/joern/joern-cli/bin`, NOT PATH. `drive_joern` auto-shims `greadlink`. Java CPG of VulnerableApp is ~16 MB / 137 files — no OOM.
- Run the raw scan standalone: `PYTHONPATH=.:collectors:oracle:verdict .venv/bin/python -c "from dispatch import driver; r=driver.scan('./VulnerableApp-master', workdir='/tmp'); print(len(r.findings), r.node_count)"`.
- Neo4j viewer creds: `neo4j` / `sentry_admin_changeme`, browser `http://localhost:7474`, bolt `7687`. Bring up: `docker compose -f infra/docker-compose.yml up -d neo4j`. (The one-off `persist_scan.py` viewer was in the session scratchpad — ephemeral; the permanent version is part of the Neo4j-wiring scope below.)
- `VulnerableApp-master/` is gitignored (a local scan target, not product code).

## NEXT STEPS (in order)

0. Optional: register the loop's proposed gate for the `str→Path` fix via the §2 procedure (`docs/robustness/proposed_gates/`), or leave it.
1. ~~**Brainstorm → spec → writing-plans** for the Java detection layer.~~ **DONE** — spec `docs/superpowers/specs/2026-07-05-java-tier1-detection-design.md`.
2. ~~**Tier 1 build** (weak crypto, XXE, insecure deser).~~ **DONE + both-polarity green** (see "What is DONE"). **← YOU ARE HERE: human review → register the 4 proposed gates into `gate_registry.yaml` + approve (§2).**
3. **(Optional) commit sliced Java CPG fixtures** so the captured-CPG e2e gates run in CI without Joern (mirror `fixtures/docling_cpg/` slice+prune; stage under `proposed_gates/` until you relocate into `fixtures/`). The live VulnerableApp scan is the current real-data proof.
4. **Neo4j persistence wiring** into the scan (optional `--persist` → write the graph to Neo4j so it's viewable every run). Wall-legal (persisting collector FACTS via a writer role).
5. **Tier 2 taint capability** (the big one): capture Joern dataflow edges into the CPG + schema + a taint (source→sink) verdict; then SQLi/LDAP/path-traversal/redirect/cmd-injection/XSS.
6. After findings exist: compare against VulnerableApp's own `ExpectedIssue`/benchmark (owner-side, AFTER the fact — never fed to the loop).

## Discipline (non-negotiable, CLAUDE.md §0/§1/§2)

Wall intact (LLM never decides a verdict); both-polarity gates; humans register gates + approve; never fake green / weaken a gate; agents never read the target's answer key. Prove narrow first, build broad.
