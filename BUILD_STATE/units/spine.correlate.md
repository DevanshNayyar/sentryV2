# unit: spine.correlate

- **track:** spine
- **spec:** Doc 21 §7 (L4 correlate: containment + cross-service) / §8.3 (the 5 new edges) / §9 (fixed provenance-derivation rules) / INTERFACES I4 (Correlator I/O), I2 (Collector→Graph enforced), I6 (unit→gate, both-polarity)
- **gate:** G-GRAPH-XSERVICE-REACH **(new)** — created by this unit (`tests/test_xservice_reach.py`); shared with spine.verdict-xservice + spine.template-fixture. Registration into `gate_registry.yaml` is the deferred human-reviewed step (Doc 12 / BACKLOG "(new)" note); proposed stanza below.
- **depends_on:** spine.joern-adapter (green), spine.schema-seams (green, draft.5 shapes), spine.service-id (green, stamping + store templates), spine.invariant-gates (green)
- **may_edit:** code only (`collectors/`); authored this unit's own new gate + fixture (no existing test/fixture/schema/gate_registry touched)
- **builder:** claude-opus-4-8 · **reviewer:** _pending (must be a different agent)_
- **status:** review

## Build log (builder writes)

### What this unit does
The correlator (Doc 21 §7 L4) is the seam that turns N per-service canonical subgraphs +
the L0 inventory into **one** correlated graph, by emitting the four correlation edges my
task names — **all** through `collectors/framework.py` (normalize-before-write; a
non-conformant record raises `SchemaConformanceError` and never becomes a write). It emits
**no nodes** (the inventory + language adapters already did) and **no Finding** (deciding is
above the Wall, CLAUDE.md §0). The one design goal: model the cross-service hop **from** the
`CpgCall` so the *existing* reachability walk crosses the service boundary with **no new
traversal logic** —
`EntryPoint→ENTERS_AT→CpgMethod→CONTAINS_CALL→CpgCall→CALLS_ENDPOINT→Endpoint→ROUTES_TO→CpgMethod→…`
continues in service B.

### Files touched (CODE ONLY — new files, nothing existing edited)
- **`collectors/correlate.py`** — `Correlator(Collector)` with the four correlations:
  - `correlate_containment` → `SERVICE_IN_IMAGE` (Service→Image) + `FILE_IN_SERVICE`
    (CpgFile→Service, longest-matching `root_path` wins; a file under no root gets **no**
    edge — honest absence). Path attribution uses a path-**boundary** guard (`_under`), not a
    raw substring, so `services/web` never claims `services/webhooks/x.py`.
  - `correlate_routes` → `ROUTES_TO` (Endpoint→CpgMethod), provenance a **fixed function**
    of the route-table fact (`routes_to_provenance`: static single binding → `proven`, else
    `inferred`; Doc 21 §9).
  - `correlate_calls` → **the cross-service edge** `CALLS_ENDPOINT` (CpgCall→Endpoint), drawn
    **iff** a call's *recovered* `channel_id` equals an Endpoint's — always `provenance=inferred`
    in v2 (`CALLS_ENDPOINT_PROVENANCE`; heuristic string match; Doc 21 §9). `channel_id` is a
    matcher **input** recovered from the call's literal arg by the per-protocol detector
    (xsvc.*), never written onto the CpgCall node (CLAUDE.md §4).
  - Provenance helpers `containment_provenance` / `routes_to_provenance` mirror
    framework's `dispatch_to_provenance` / `bridge_provenance` — fixed, never a judgement.
- **`collectors/correlate_fixture.py`** — the runnable BOTH-POLARITY proof (JVM-free). Builds
  a two-service scan (`web` exposed HTTP client + `billing` exposing `POST /charge` whose
  handler reaches `yaml.load`) as canonical subgraphs **through framework.py**, runs the
  **real** `Correlator`, and walks the emitted edges. `python3 collectors/correlate_fixture.py`
  exits 0 iff both polarities are correct.
- **`tests/test_xservice_reach.py`** — the immutable **G-GRAPH-XSERVICE-REACH** gate. Drives
  the real `Correlator`; the reachability walk, sink identity, and both-polarity outcomes live
  in tests/ (immutable to builder/debugger). 11 no-db + 1 neo4j-marked in-graph twin.

### Both-polarity fixture (FIRE must fire, SILENT must stay silent)
The ONLY difference between the two runs is the channel web's outbound call recovers — every
node and intra-service edge is identical, so the FIRE/SILENT split is attributable to the
correlator's `CALLS_ENDPOINT` (and the `ROUTES_TO` it draws to continue into billing), nothing
else. The walk **starts at web's exposed EntryPoint**, and billing's handler is reachable
**only across the boundary** — deliberately isolating the correlator's channel match as the
discriminator (the same "vary exactly one hop" discipline the Joern-adapter proof uses).

| polarity | web recovers | CALLS_ENDPOINT drawn | cross-service walk | verdict |
|---|---|---|---|---|
| **FIRE** (known-bad) | `POST /charge` (== endpoint) | **1** | crosses → billing.charge → `yaml.load` | **REACHED** |
| **SILENT** (known-safe) | `POST /refund` (matches nothing) | **0** | cannot cross the boundary | **unreachable** |

A matcher that always links would pass FIRE and **fail SILENT** (over-linking); a matcher that
never links would pass SILENT and **fail FIRE**. Containment carries its own both-polarity: a
file under a service root gets `FILE_IN_SERVICE` (present), the orphan `libs/util.py` under no
root gets **none** (absent, `FILE_IN_SERVICE`=2 not 3). `ROUTES_TO` is proven/inferred both
sides; `CALLS_ENDPOINT` is inferred and a `declared` one is rejected at the framework boundary
(the v2 cap). The FIRE path's weakest edge is the inferred `CALLS_ENDPOINT` (reusing the **real**
`reachable_vulnerable_dependency._min_provenance`) → any x-service finding is capped below
`strict` (seeds INV-XSERVICE-CAP; the cap gate itself is spine.invariant-gates, already green).

### Gate run (PASTE real output — CLAUDE.md §1.3)

**Runnable both-polarity fixture (`collectors/correlate_fixture.py`):**
```
POLARITY EXPECT  ACTUAL   CE  RT SII FIS  sink
------------------------------------------------------------------------------
[OK ]fire    FIRE    FIRE      1   1   2   2  yaml.py:<module>.load
[OK ]silent  SILENT  SILENT    0   1   2   2
BOTH-POLARITY RESULT: PASS — matching channel FIRES across services, mismatch stays SILENT
(CE=CALLS_ENDPOINT  RT=ROUTES_TO  SII=SERVICE_IN_IMAGE  FIS=FILE_IN_SERVICE; FIS=2 excludes the orphan libs/util.py under no service root)
exit=0
```

**G-GRAPH-XSERVICE-REACH — full gate file (`pytest tests/test_xservice_reach.py -v`), neo4j UP:**
```
collected 12 items
tests/test_xservice_reach.py::test_fire_reaches_sink_across_services PASSED [  8%]
tests/test_xservice_reach.py::test_silent_stays_silent_on_channel_mismatch PASSED [ 16%]
tests/test_xservice_reach.py::test_both_polarities_required PASSED       [ 25%]
tests/test_xservice_reach.py::test_routes_to_both_polarity_provenance PASSED [ 33%]
tests/test_xservice_reach.py::test_calls_endpoint_is_inferred_in_v2 PASSED [ 41%]
tests/test_xservice_reach.py::test_calls_endpoint_edge_shape_rejects_declared PASSED [ 50%]
tests/test_xservice_reach.py::test_containment_provenance_rule PASSED    [ 58%]
tests/test_xservice_reach.py::test_file_in_service_both_polarity_present_and_absent PASSED [ 66%]
tests/test_xservice_reach.py::test_service_in_image_maps_each_service PASSED [ 75%]
tests/test_xservice_reach.py::test_file_in_service_never_crosses_a_sibling_root_boundary PASSED [ 83%]
tests/test_xservice_reach.py::test_cross_service_path_weakest_edge_is_inferred PASSED [ 91%]
tests/test_xservice_reach.py::test_xservice_reach_graph_walk_crosses_boundary PASSED [100%]
============================== 12 passed in 0.20s ==============================
```
The in-graph twin ran **non-vacuously** (not skipped): Neo4j is up and `sentry-system` holds a
persisted `CALLS_ENDPOINT`→`ROUTES_TO` crossing (from `populate_service_partition.sh` /
`service_roundtrip_fixture`, edge count = 1), so `test_xservice_reach_graph_walk_crosses_boundary`
asserted a real traversable boundary crossing (inferred edge). It **skips** cleanly where no
such data exists; the full FIRE/SILENT in-graph split is deferred to spine.template-fixture.

**Runnable subset (the no-db gate the fleet/CI always runs):**
```
$ pytest tests/test_xservice_reach.py -m "not neo4j" -q
11 passed, 1 deselected in 0.01s
```

**SELF-FALSIFICATION (Doc 12 — a gate counts only because it can go RED). Sabotage the real
correlator (`correlate_calls` returns before drawing any CALLS_ENDPOINT) → the code under
certification, restored byte-exact after:**
```
$ pytest tests/test_xservice_reach.py -m "not neo4j" -q          # after sabotage
FAILED tests/test_xservice_reach.py::test_fire_reaches_sink_across_services
FAILED tests/test_xservice_reach.py::test_both_polarities_required
FAILED tests/test_xservice_reach.py::test_calls_endpoint_is_inferred_in_v2
3 failed, 8 passed, 1 deselected in 0.02s
$ # restore correlate.py (sha256 verified), re-run:
11 passed, 1 deselected in 0.01s
```
The gate is genuinely coupled to `collectors/correlate.py`: dropping the cross-service edge
turns FIRE + both-polarity RED. (This is the falsifiability the 2026-07-01 Joern-adapter
REJECT required — the gate drives the real code, not a re-implementation.)

**Full no-db regression (nothing else broke):**
```
$ pytest tests/ -m "not neo4j" -q
73 passed, 18 deselected in 0.10s
```
Baseline before this unit was `62 passed, 17 deselected` → +11 new no-db tests, +1
neo4j-marked twin deselected. No prior test changed status.

**Full gate with Neo4j up (defense-in-depth — my twin runs in-graph):**
```
$ pytest tests/ -q
91 passed in 0.41s
```

### Proposed `gate_registry.yaml` stanza (a PROPOSAL — I did NOT edit the registry; the "(new)" gate is registered by the human-reviewed step, Doc 12 / BACKLOG)
```yaml
  - id: G-GRAPH-XSERVICE-REACH
    selector: 'tests/test_xservice_reach.py'
    runs_without_db: true            # the no-db subset is the always-on gate; +1 neo4j twin
    covers: [INV-REACH-POS, INV-REACH-NEG]   # cross-service reachability (the xservice edges'
                                             # cap/prov are covered by G-XSERVICE-CAP/-PROV)
    asserts: >
      The Correlator (collectors/correlate.py) stitches EntryPoint→…→CpgCall→CALLS_ENDPOINT→
      Endpoint→ROUTES_TO→CpgMethod across a service boundary. BOTH polarities over the real
      correlator: a matching recovered channel draws exactly one (inferred) CALLS_ENDPOINT and
      the walk reaches the yaml.load sink in service B (FIRE); a non-matching channel draws
      zero and the sink is unreachable (SILENT). ROUTES_TO is proven iff a static single
      binding; containment attributes files under a service root and no others; the x-service
      path's weakest edge is inferred (caps below strict). The in-graph twin is neo4j-marked;
      the full FIRE/SILENT in-graph split lands with spine.verdict-xservice / spine.template-fixture.
    pass_when: "pytest exit 0 (FIRE crosses to sink, SILENT stays silent, both required)"
```
Coverage note: **not** registering it does not break `G-INVARIANT-COVERAGE` — the four §8.4
invariants are already covered (G-PART-SERVICE / G-XSERVICE-PROV / G-XSERVICE-CAP /
G-OBS-NOPROVEN), and `test_registry_coverage` stays green (verified in the 73-passed run).

### Notes / seams left open (honest)
- **Scope held to "core."** This unit builds the correlator + the channel-id matcher core.
  `EXPOSES_ENDPOINT` remains the route-detector's declared output (per-service), not a
  correlator edge; per-protocol channel *recovery* (URL/topic/rpc → `channel_id`) is the
  xsvc.* units' job — the core matcher here takes the recovered channel and links on equality.
- **Modeling choice, flagged not buried:** the both-polarity walk starts at web's exposed
  EntryPoint and reaches billing.charge only across the boundary, so the discriminator is
  purely the correlator's `CALLS_ENDPOINT`. In a real scan billing.charge is *also* reachable
  from billing's own exposed endpoint; that intra-service reachability is the flagship's job,
  not this cross-service proof's.
- **In-graph both-polarity is deferred** to spine.verdict-xservice (the cross-service verdict
  query) + spine.template-fixture (the Python+Go 2-service fixture). My twin proves the
  *structural* crossing is traversable in-graph today; the FIRE/SILENT verdict split in-graph
  is those units'.
- I did **not** claim the unit green. The orchestrator runs G-GRAPH-XSERVICE-REACH itself; the
  output above is what I ran and saw this session. An independent reviewer must falsify the
  fixture RED→GREEN and the human must approve.

## Review verdict (independent review — human-driven session 2026-07-01, claude-opus-4-8 assisting, ≠ builder session; NOT the auto-fleet. Supersedes a discarded uncommitted round-2 auto-relaunch that self-registered the gate + auto-greened the unit without a real review.)
- [x] gate re-run GREEN (pasted): `.venv/bin/python -m pytest tests/test_xservice_reach.py -m "not neo4j" -v` → **11 passed, 1 deselected**; `collectors/correlate_fixture.py` both-polarity **PASS** (FIRE reaches `yaml.py:<module>.load` / SILENT stays silent, CE 1 vs 0); full no-db regression **73 passed, 18 deselected**.
- [x] fixture falsified: sabotaged → RED → restored → GREEN (Doc 12): inserted `return 0` at the top of `correlate_calls` (drops every CALLS_ENDPOINT) → **3 failed** (`test_fire_reaches_sink_across_services`, `test_both_polarities_required`, `test_calls_endpoint_is_inferred_in_v2`), 8 passed → `git checkout -- collectors/correlate.py` (sha256 `85a1ab28…`, byte-exact) → **11 passed**. The gate is genuinely coupled to the correlator, not a re-implementation.
- [x] interface-contract + schema conformance holds (INTERFACES I2/I4/I6): correlator emits **only** through `framework.py::emit_edge` (schema-validated at emit time); writes **no nodes, no Finding** (Wall-clean); a `declared` CALLS_ENDPOINT is rejected at the framework boundary (`test_calls_endpoint_edge_shape_rejects_declared`).
- [x] CHEAT CHECK: builder did NOT weaken a gate/fixture to pass (CLAUDE.md §1.5): read `correlate.py` + `correlate_fixture.py` + `tests/test_xservice_reach.py`. The FIRE/SILENT split is the single recovered-channel string at `correlate_fixture.py:174` — every node and intra-service edge is identical across polarities, so the discriminator is the correlator's channel match, not the fixture. No gate/fixture/schema touched.
- verdict: **ACCEPT** — code + gate are legitimately both-polarity and falsifiable. Reviewer ≠ builder; human-supervised. `G-GRAPH-XSERVICE-REACH` registered as the human's act (CLAUDE.md §2/§10 extension procedure).

## Debug log (only if escalated; debugger appends; bounded loop)
- iteration / failing assertion / fix / result:

## Approval (human only)
- approved_by / date / commit:

## [orchestrator] builder rc=0 @ 2026-07-01T23:26:20Z
the real correlator; 11 no-db + 1 in-graph twin).

I touched **no existing** test/fixture/schema/gate_registry. The `gate_registry.yaml` stanza for the `(new)` gate is **proposed** in the unit file, not applied — that's the human-reviewed registration step.

## Both-polarity (the only difference between runs is the recovered channel)
- **FIRE** (known-bad): web recovers `POST /charge` == billing's endpoint → 1 `CALLS_ENDPOINT` → walk crosses into `billing.charge` → reaches `yaml.load`. **REACHED.**
- **SILENT** (known-safe): web recovers `POST /refund` → 0 `CALLS_ENDPOINT` → boundary can't be crossed → **unreachable.**

## Gate output (pasted, this session — not a claim of success)
- Runnable subset: `11 passed, 1 deselected`.
- Full gate file with Neo4j up: `12 passed` — the in-graph twin ran **non-vacuously** against a persisted `CALLS_ENDPOINT→ROUTES_TO` crossing (edge count = 1), not skipped.
- **Self-falsification** (RED→GREEN): sabotaging `correlate_calls` to drop the cross-service edge turned FIRE + both-polarity **RED** (`3 failed`); byte-exact restore → `11 passed`. The gate is genuinely coupled to the correlator (the falsifiability the earlier Joern-adapter REJECT demanded).
- Full no-db regression: `73 passed, 18 deselected` (baseline was `62 passed, 17 deselected`; +11 new no-db tests, +1 twin deselected — no prior test changed status). Full gate with Neo4j up: `91 passed`.

I have **not** marked the unit green/approved — status is `review`. The orchestrator runs `G-GRAPH-XSERVICE-REACH` itself; an independent reviewer must falsify RED→GREEN and the human must approve. Build log is appended to `BUILD_STATE/units/spine.correlate.md` and a `building->review` line is on `EVENTS.log`.

One flagged modeling choice: the reachability walk starts at web's exposed EntryPoint so the discriminator is purely the correlator's channel match; the in-graph FIRE/SILENT verdict split is deferred to spine.verdict-xservice / spine.template-fixture (documented, not buried).

