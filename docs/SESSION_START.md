# SESSION_START — how to kick off and run the build

This is the operating guide for building the Sentry v2 **data plane**. The build
is a queue of one-gate-at-a-time sessions. You are the human at each gate; the
agent does the building. Nothing advances until a gate is green **and** you
approve it (CLAUDE.md §1).

> You do **not** orchestrate a swarm to reach the first verdict. The path S0→S8
> is a dependency chain — build it serially, one agent, one gate. Swarm only the
> P6 breadth layer, in isolated worktrees, merged serially. (See the end.)

---

## The loop (every session, same shape)

1. **Load context:** `./scripts/kickoff.sh P<n>` — prints the phase objective,
   its gates, the docs to read, and the exact run command. Read what it lists.
2. **Open a Claude Code session in the repo.** `CLAUDE.md` auto-loads.
3. **Paste the sprint prompt** (below). The agent writes the design doc if it's
   `(pending)`, builds the one component, runs the gate, and pastes real output.
4. **You review the pasted gate output.** Green + both polarities → approve →
   next sprint. Red → it iterates against the *same* gate (never weakens it).

The first runnable thing is `./scripts/bootstrap.sh` (sprint S0).

---

## Data-plane sprint map (S0 → S11)

| Sprint | Phase | You build | Gate that flips skip→green |
|---|---|---|---|
| **S0** | P0 | infra up + provisioned (no code) | `G-RBAC-WALL` |
| **S1** | P1 | reference loader — gold CVE spine (NVD/MITRE) | `G-GRAPH-PROVENANCE/PARTITION` (ref) |
| **S2** | P1 | OSV/GHSA loader + purl version-range match | `G-GRAPH-PURL-MATCH` |
| **S3** | P2 | system store — real Neo4j writes, idempotent MERGE | `G-GRAPH-PROVENANCE/PARTITION` (sys) |
| **S4** | P3 | CPG frontend integration (Joern **or** tree-sitter) | (internal milestone) |
| **S5** | P3 | normalize CPG → canonical nodes + RESOLVES_TO | `G-FIXTURE-POLARITY` in-graph |
| **S6** | P3 | EntryPoint discovery + ENTERS_AT + exposure | reach polarity holds |
| **S7** | P4 | dependency collector + EXPORTS_MODULE bridge | `G-GRAPH-BRIDGE` |
| **S8** | P5 | **verdict query — first real Finding** ⭐ | `G-GRAPH-REACH` + `PIN` + `RBAC` |
| **S9** | P5 | switch join to purl-native (uses S2) | reach holds via `MATCHES_PURL` |
| **S10** | P5 | provisional query form (admits inferred edges) | provisional polarity |
| **S11** | P5 | fail-closed on the graph → indeterminate finding | `INV-FAIL-CLOSED` in-graph |

**Critical path to the first verdict:** S0 → S1 → S3 → S4 → S5 → S6 → S7 → S8.
(S2 may run alongside S1; S7 alongside S4–S6 once S3 lands.)

---

## Ready-to-paste session prompts

Each is self-contained. Run `./scripts/kickoff.sh P<n>` first for the live gate
details, then paste.

### S0 — stand up infra
```
Sprint S0 (phase P0). Run ./scripts/bootstrap.sh, then verify provisioning:
sentry-system/reference/version online, sentry-fabric composite online, NODE KEY
+ existence constraints present, 7 roles present. Make G-RBAC-WALL pass (narrator
write rejected) and confirm a duplicate MERGE does not duplicate. Follow CLAUDE.md.
Paste the real gate output. Stop for my approval. Do not start S1.
```

### S1 — reference knowledge graph (gold CVE spine)
```
Sprint S1 (phase P1). First write the pending Doc 05 (reference graph contract).
Then load a minimal immutable snapshot into sentry-reference for the gold chain:
Cve(CVE-2020-14343) -HAS_WEAKNESS-> Cwe(CWE-502), -AFFECTS-> Cpe(pyyaml),
-HAS_SCORE-> Cvss. Source NVD 2.0 / MITRE. reference_layer=structured_spine,
provenance=declared, snapshot_id pinned. Write ONLY what schema.json declares.
Make G-GRAPH-PROVENANCE and G-GRAPH-PARTITION pass on the reference db. Paste real
output. Stop for approval.
```

### S2 — OSV/GHSA loader + purl matching
```
Sprint S2 (phase P1). Per the authority (Design §5.6/B4) purl maps to OSV/GHSA.
Load fixtures/pyyaml_gold/osv_record.json into sentry-reference as OsvVuln +
AffectedRange with AFFECTS_RANGE and ALIASES_CVE(CVE-2020-14343). Implement purl
version-range containment for MATCHES_PURL. Any NEW node/edge goes through the
Doc 1 §9 extension procedure (schema bump + invariant + gate). Prove BOTH
polarities: pyyaml@5.3.1 MATCHES, pyyaml@5.4 does NOT. Make G-GRAPH-PURL-MATCH
pass. Paste real output. Stop for approval.
```

### S3 — system store + framework (real writes)
```
Sprint S3 (phase P2). First write pending Docs 04 + 07. Wire collectors/framework.py
to Neo4j: MERGE-on-NODE-KEY idempotency, partition-by-scan_id, provenance set at
write time. A conformant write must round-trip; a malformed write must be rejected
by a constraint; a re-write must not duplicate. Make G-GRAPH-PROVENANCE and
G-GRAPH-PARTITION pass on sentry-system. Paste real output. Stop for approval.
```

### S4 — CPG frontend integration
```
Sprint S4 (phase P3). DECISION FIRST: Joern vs tree-sitter for Python reachability
(give me the tradeoff, recommend one, wait for my pick if unsure). Then get the
chosen frontend producing a raw CPG for fixtures/pyyaml_gold/vulnerable_target.py.
No normalization yet — just raw extraction working and inspectable. Paste what it
produced. Stop for approval.
```

### S5 — normalize CPG → canonical nodes
```
Sprint S5 (phase P3). Write pending Doc 08. Replace the ast toy in
collectors/cpg_adapter.py with real normalization of the S4 CPG into canonical
CpgMethod/CpgCall/CpgModule/CpgFile, cpg_type preserved, uid synthesized
(sha1 formula), scan_id + provenance on every node, dispatch→provenance on
RESOLVES_TO, plus CONTAINS_CALL/RESOLVES_TO edges. Both vulnerable + patched
fixtures must land schema-valid and keep the AST oracle polarity. Make
G-FIXTURE-POLARITY hold in-graph. Paste real output. Stop for approval.
```

### S6 — entry-point discovery + exposure
```
Sprint S6 (phase P3). Discover EntryPoint(s) instead of hand-feeding
["handle_request"]: emit EntryPoint + ENTERS_AT + exposure for the exposed HTTP
handler. Reachability polarity (vulnerable FIRES, patched SILENT) must still hold
through the discovered entry. Paste real output. Stop for approval.
```

### S7 — dependency collector + the bridge
```
Sprint S7 (phase P4). Write pending Doc 09. Parse fixtures/pyyaml_gold/sbom.json
(CycloneDX 1.6) -> Dependency(pkg:pypi/pyyaml@5.3.1, scope=required,
provenance=declared). Build the EXPORTS_MODULE bridge pyyaml -> CpgModule(yaml):
provenance=declared if package metadata states the module else inferred. Make
G-GRAPH-BRIDGE pass (bridge resolves). Paste real output. Stop for approval.
```

### S8 — the flagship verdict (MILESTONE) ⭐
```
Sprint S8 (phase P5). The minimal verdict query over sentry-fabric: read
sentry-system (exposed entry -> reachable yaml.load) and sentry-reference (pyyaml
-> CVE-2020-14343), join across the composite, write ONE Finding
(reachable_vulnerable_dependency, confidence per weakest edge, reference_snapshot_id)
into sentry-system AS verdict_role. Run on BOTH fixtures: vulnerable FIRES (Finding
written, pinned), patched SILENT. narrator_role write still rejected. Make
G-GRAPH-REACH + G-GRAPH-PIN + G-RBAC-WALL pass. THIS IS THE DATA-PLANE SUCCESS
CRITERION. Paste real output. Stop for approval.
```

### S9–S11 — harden the verdict (false-negative protections)
```
Sprint S9 (P5): make the verdict join via MATCHES_PURL (S2) primary, MATCHES_CPE
fallback; reach polarity holds. Stop for approval.

Sprint S10 (P5): add the provisional query form — the verdict also admits
inferred/dynamic-dispatch edges, capping confidence=provisional. Prove a dynamic
path strict missed now fires provisional. Stop for approval.

Sprint S11 (P5): fail-closed on the graph. When reachability is undecidable
(unresolved RESOLVES_TO into the sink module / traversal bound), write
Finding(finding_type='indeterminate_reachability', confidence='indeterminate',
indeterminate_reason=...), NEVER silence. Prove with
fixtures/pyyaml_gold/indeterminate_target.py. Make INV-FAIL-CLOSED hold in-graph.
Stop for approval.
```

---

## After S8 is green: the swarm phase (P6 breadth)

Only here does parallelism pay off — the collectors are independent. Run each in
its **own git worktree**, owning a disjoint slice, each producing a green
both-polarity gate + a branch you merge **serially**:

- S12 — secret collector (Secret nodes, both-polarity secret fixture)
- S13 — config/IaC collector (ConfigItem)
- S14 — taint REACHES/FLOWS_TO (§9 extension; sanitized stays silent, tainted fires)
- S15 — cross-service CALLS_REMOTE (§9 extension; boundary traversed or fail-closed)

Human approval remains the serialization point — merge one green gate at a time.

---

## The hard rules (never relaxed)

- The Wall: collectors write facts, deterministic Cypher decides, the LLM only
  narrates. The LLM never writes a verdict (DB-enforced).
- Both polarities: known-bad must FIRE, known-safe must stay SILENT. Positive-only
  proves nothing.
- Paste real gate output from this session. Never claim a pass you did not observe.
- Never edit a gate, fixture, or contract to make progress look better. Change the
  code; re-run the identical gate.
- Tier-0 (schema/Docs 1–3) changes only via the Doc 1 §9 extension procedure.
