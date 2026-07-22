# Doc 17 — Master Build Plan

| Field | Value |
|---|---|
| **Document** | 17 — Master Build Plan |
| **Tier** | 5 — Orchestration |
| **Status** | DRAFT FOR REVIEW |
| **Conforms upward to** | `SENTRY_V2_DESIGN.md` (§12 methodology), `CLAUDE.md` (Doc 16 §1) |
| **Sequences** | the data-plane code build (Docs 1–16); control/interaction/v3/v4 are Doc 20 |
| **Companion file** | `build_plan.yaml` (machine-readable phases + per-phase gate selectors) |
| **Verified** | build-plan↔registry consistency gate green; all phase selectors resolve to real tests (§6) |
| **Repo path** | `docs/process/17_MASTER_BUILD_PLAN.md` |

> **How Claude Code must use this document.** This is the single entry point for the build. Work the phases in order. Each phase is fully blocking: never start the next before the current one's gate is green AND the human has approved. For phase Pn you run `loop.sh` (Doc 13) pointed at Pn's gate selector; the loop iterates until the gate passes or the budget guard stops it. You do not skip a phase, reorder phases, or weaken a phase's gate to advance. `build_plan.yaml` is the machine form of everything below.

---

## 1. The prime directive

Build in phase order. Each phase has a fixed gate (Doc 12) and a both-polarity fixture obligation (Doc 11). A phase is done only when its gate runs green and a human approves (CLAUDE.md §1.1–1.2). Phases are fully blocking — no phase N+1 before N is approved, no scope creep across a boundary. This is the same anti-hallucination discipline applied at the scale of the whole build: the loop proves each unit, the master plan proves each phase, and nothing advances on "looks done."

## 2. The sequencing principle: prove narrow first

The phases are ordered to reach **the flagship both-polarity proof on a real graph (Phase 5) as early as possible**, then broaden. Everything before Phase 5 exists to make that one end-to-end proof possible: the right side of the join (Phase 1 reference snapshot), the write layer (Phase 2), the code region (Phase 3 CPG), and the bridge (Phase 4). Only after the flagship fires on the vulnerable graph and stays silent on the patched graph does breadth begin (Phase 6). Breadth never precedes the narrow proof — a wide system that hasn't proven one case end-to-end has proven nothing.

## 3. The phases

| Phase | Name | Docs | Depends on | Gate (registry ids) |
|---|---|---|---|---|
| **P0** | Environment + contracts well-formed | 01,02,03,11,12,13,16 | — | G-SCHEMA-WELLFORMED, G-INVARIANT-COVERAGE, G-RBAC-WALL |
| **P1** | Reference knowledge graph — gold snapshot | 05* | P0 | G-GRAPH-PROVENANCE, G-GRAPH-PARTITION |
| **P2** | System graph store + collector framework | 04*, 07* | P0 | G-GRAPH-PROVENANCE, G-GRAPH-PARTITION |
| **P3** | CPG adapter normalization (the big one) | 08* | P2 | G-GRAPH-PROVENANCE, G-GRAPH-PARTITION, G-FIXTURE-POLARITY |
| **P4** | Dependency collector + the bridge | 09* | P2 | G-GRAPH-BRIDGE |
| **P5** | **FLAGSHIP** — reachable-vulnerable-dependency, both polarities on the graph | 01,11,12 + minimal verdict query | P1,P3,P4 | G-GRAPH-REACH, G-GRAPH-BRIDGE, G-GRAPH-PIN, G-RBAC-WALL |
| **P6** | Breadth — secret + config collectors, more fixtures | 10*, 14*, 15* | P5 | G-SCHEMA-WELLFORMED, G-FIXTURE-POLARITY, G-GRAPH-PROVENANCE |

`*` = doc not yet written; the phase that needs it is blocked until it exists. P0, P3, P4, P5 are runnable against what is already built (schema, infra, fixtures, oracle, gate).

### Per-phase detail (summary; full spec in `build_plan.yaml`)

- **P0 — Environment + contracts.** No new code. Bring up `infra/`, confirm the Doc 3 §10 smoke: four databases online (three standard + the composite), constraints and seven roles present, `narrator_role` write rejected, NODE KEY idempotency, a composite `CALL{USE …}` query runs. Gate: the structural gates plus the RBAC wall.
- **P1 — Reference gold snapshot.** Load the minimal immutable snapshot covering the gold chain: `CVE-2020-14343 →HAS_WEAKNESS→ CWE-502`, `→AFFECTS→ Cpe(pyyaml)`, `→HAS_SCORE→ Cvss`, from NVD API 2.0 / MITRE, pinned with `snapshot_id` + `extraction_model_version`. The right side of the join.
- **P2 — System store + collector framework.** The write/read layer over `sentry-system`: partition-by-`scan_id`, idempotent MERGE-on-NODE-KEY, provenance set at write time, the collector base class enforcing normalize-before-write and `uid` synthesis. Every collector is built on this.
- **P3 — CPG adapter.** Wrap a CPG frontend; normalize **both** fixtures to canonical `CpgMethod/CpgCall/CpgModule/CpgFile/EntryPoint` with `cpg_type` preserved, `dispatch→provenance` on `RESOLVES_TO`, `scan_id`+`uid` everywhere, the exposed `EntryPoint` for `handle_request`, and the `CONTAINS_CALL/ENTERS_AT/RESOLVES_TO` edges. Produces the code region the reachability traversal walks.
- **P4 — Dependency collector + bridge.** Parse the CycloneDX SBOM → `Dependency(pyyaml@5.3.1, scope=required)`; build the `EXPORTS_MODULE` bridge `pyyaml → yaml` (`declared` if metadata states the module, else `inferred`). Without it, Phase 5 returns zero rows.
- **P5 — Flagship (milestone).** The minimal verdict query over `sentry-fabric`: read the reachable `yaml.load` from `sentry-system` and the `pyyaml → CVE-2020-14343` chain from `sentry-reference`, join across the composite, write a `Finding(reachable_vulnerable_dependency)` pinned to the snapshot — as `verdict_role`, not `narrator_role`. Run on **both** fixtures.
- **P6 — Breadth.** Secret + config collectors; new both-polarity fixtures for more CWEs/languages; Tier 3 fenced corpus to scale. Begins only after P5.

## 4. The flagship milestone (P5) is the definition of data-plane success

Phase 5 is the milestone the whole data plane exists to reach. It is met when, **on a real populated graph**:

1. the vulnerable graph **FIRES** — a `reachable_vulnerable_dependency` Finding is written, pinned to the reference snapshot, confidence set by the weakest provenance on the path;
2. the patched graph stays **SILENT** — no Finding;
3. the Finding is written by `verdict_role` (the deterministic query), and a `narrator_role` write is still rejected (the Wall holds end-to-end).

That conjunction — vulnerable dependency AND vulnerable function reachable from an exposed entry point — proven both ways on a real graph, is the thing that distinguishes Sentry from a present-but-unreachable SCA scanner. Until P5 is green, no breadth work begins.

## 5. Running a phase

For phase Pn, point the loop at its gate:

```bash
./loop/loop.sh "<Pn name>" "<Pn graph selector>" 25 5.00
# e.g. P5:
./loop/loop.sh "Flagship reachable-vulnerable-dependency" \
  'tests/test_graph_invariants.py -k "reach or bridge or pin or rbac"' 25 5.00
```

The no-database selector for a phase runs in CI on every change; the graph selector runs with `infra/` up. The loop stops on green (await approval — it does **not** auto-advance to the next phase) or on the `--max-turns`/`--max-budget-usd` guard with the failure in `FAILURES.md`.

## 6. Verified this session

The plan is consistent with the gate and the registry — checked by execution, not assertion:

- **`test_build_plan_consistency.py`** asserts every gate a phase names exists in `gate_registry.yaml`, the phase dependencies form an acyclic DAG with dependencies preceding dependents, and there is exactly one flagship milestone (P5). Green.
- All phase **gate selectors resolve to real tests** (`pytest --collect-only`): 21 tests collected, including the `-k` targets each phase points at.
- Full suite at this point: **17 passed, 8 skipped** (the 8 graph gates skip cleanly without `infra/`).

A build plan that names a gate which doesn't exist, or sequences a cycle, is itself a defect — and now it fails its own gate, the same way every other artifact does.

## 7. What this plan deliberately excludes

The **control plane** beyond the minimal P5 verdict query (the full verdict-query library, the collector-selection policy when evidence is missing), the **interaction plane** (narrator, chat, human review/triage UI), and **v3/v4** are not sequenced here. They are downstream of a proven data plane and are sequenced in **Doc 20** (Build Sequence & Downstream Dependency Map). The v3/v4 forward seams that v2 must not foreclose are **Doc 18**. This document's job ends where the data plane is proven end-to-end (P5) and broadened (P6).

## 8. Crosswalk

| This document | Design | Other docs |
|---|---|---|
| Phased, fully-blocking build | §12.1 | CLAUDE.md §1, Doc 13 |
| Prove narrow first | §12.x | Doc 11 |
| Per-phase gate selectors | §12.2 | Doc 12, `gate_registry.yaml` |
| Flagship = data-plane success | §1.2, §8.2 | Doc 1 flagship_path, Doc 11 |
| Environment smoke (P0) | §12.1 | Doc 3 §10 |
| Post-data-plane sequencing | — | Doc 20, Doc 18 |

---

*End Doc 17. The build now has its order. The next orchestration documents map what comes after the data plane (Doc 20) and pin the v3/v4 seams v2 must keep open (Doc 18) — so the narrow, proven core is built without foreclosing the system it grows into.*
