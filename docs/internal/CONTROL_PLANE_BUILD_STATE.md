# Control Plane Build State (Doc 20 Stage 1)

Peer to `SENTRY_V2_BUILD_STATE.md` (the data plane, P0–P6, COMPLETE) — this file tracks
the **control plane** track only. It is tracked the same lightweight way the spine track
was before the fleet existed: stage table + START HERE block, updated to `approved` only
by the human. `build_plan.yaml` is deliberately untouched (it is locked `plan_complete`
with a tested invariant that the control plane is sequenced separately — Doc 20, not a
P7).

## START HERE

- **Branch:** `control-plane-stage1` (worktree at `.worktrees/control-plane-stage1`,
  off `origin/main` @ `5a5dcc3`; deliberately NOT off `breadth-gate-authoring` — the
  breadth fleet runs shared-isolation there and the flagship files are byte-identical
  on both branches).
- **Current slice:** Stage 1a — verdict registry + strict/provisional forms of the
  flagship. **Built, gates green, RED→GREEN falsified — awaiting human review/approval.**
- **Run the gates:**
  `../../.venv/bin/python -m pytest tests/test_verdict_registry.py tests/test_verdict_strict_provisional.py -v`
  (or from the main tree's venv by absolute path; the full no-db suite is
  `-m "not neo4j"`).

## Stage table

| Slice | Deliverable | Gate(s) | Status |
|---|---|---|---|
| **1a** | `verdict/registry.py` (the verdict registry, Doc 20 §2) + `COMPOSITE_READ_STRICT` / `COMPOSITE_READ_PROVISIONAL` + `decide(form=)` hard-SILENT strict semantics (Doc 2 §3.1–3.2 LOCKED) | `G-VERDICT-REGISTRY`, `G-VERDICT-STRICT-PROVISIONAL` (both no-db) | **built — awaiting approval** |
| 1b | Collector-selection policy (the live LLM-picks-a-collector loop, Doc 20 §2) | to be authored gate-first | pending |
| 1c | Severity from reference CVSS; strict/provisional graph-level gate (needs Neo4j; extend G-GRAPH-REACH with a strict-form polarity) | to be authored gate-first | pending |

## Decisions made in slice 1a (for the reviewer)

1. **Confidence rule (contract reconciliation).** Doc 2 §3.1 ("every path edge proven
   *(and the joins are proven/declared)*") is implemented literally. The schema
   verdict_confidence prose ("every edge on the evidence path proven"), read over the
   whole chain, would make `strict` structurally unfireable (`IS_INSTANCE_OF` is
   `declared` by the fixed reference-spine rule, Doc 2 §2.5) — a strict form that can
   never fire fails §1.4. Old `decide()` used the whole-chain reading, so it could
   never emit `strict` (dead branch); the gold label (`provisional`/`inferred`) is
   unchanged under either reading and the committed G-GRAPH-REACH assertion still
   holds. Flagged, not silently routed around.
2. **MATCHES_CPE provenance is per-record.** `decide()` reads `cpe_prov` from the
   matched record when present (Doc 2 §2.5 / schema draft.3: authoritative declared
   cpe23 → `proven`), defaulting to the module's heuristic `inferred`. Today's Cypher
   never produces a `cpe_prov`, so production behavior is unchanged.
3. **Registry is Python** (`verdict/registry.py`), per the approved slice plan: it must
   resolve form ids to the live query objects and validate loudly at import. Exportable
   to YAML later if gate-registry symmetry is wanted.
4. **Strength-ordered checks** (`_at_least`), never literal enum membership, per Doc 18
   seam C (v3 adds `runtime` provenance). The strict Cypher necessarily names
   `['proven','declared']` literally; extending the enum there is a version bump
   (`verdict_query_version`) by design.
5. **Out of scope, unchanged:** `xservice_reachable_vulnerable_dependency` (breadth
   branch; structurally capped provisional — INV-XSERVICE-CAP), the fail-closed
   `indeterminate` verdict at graph level (oracle covers it; graph verdict emitting
   `indeterminate_reachability` is future control-plane work), `build_plan.yaml`.
