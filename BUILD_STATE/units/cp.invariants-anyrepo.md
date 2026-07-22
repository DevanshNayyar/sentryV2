# cp.invariants-anyrepo — build record

**Unit:** cp.invariants-anyrepo (track: control_plane)
**Gate:** G-CP-INVARIANTS → `tests/test_cp_invariants_anyrepo.py`
**Task:** any-repo well-formedness invariant suite — every node/edge schema-conformant +
scan_id-partitioned + provenance-labeled; terminates; nothing silently dropped (Doc 23 §2).

## What I built

`dispatch/driver.py::check_invariants(graph, scan_id) -> list[str]` — a CHECKER (not a
fact-writer, not a verdict; the Wall is intact — CLAUDE.md §0). It reads a finished
`GraphHandle` and returns the list of any-repo well-formedness violations (`[]` == clean).
These are the claims provable on ANY repo WITHOUT ground truth: structural integrity of the
facts the collectors emitted, not *what* was found.

Per node:
- **schema-conformant** — `label` must be a canonical `schema.json` label (via
  `framework._NODES`); an unmapped label is flagged as a fact that would be *silently
  dropped*, never dropped (Doc 23 §2 "nothing unmapped silently dropped").
- **scan_id-partitioned** — `scan_id` present AND equal to this scan's id (missing →
  INV-PART-SYS; a foreign id → partition leak). Service-layer labels
  (`framework.service_id_applies`) additionally require `service_id` (INV-PART-SERVICE).
- **provenance-labeled** — `provenance` present, in the enum (`framework._PROV_ENUM`), AND
  in the set that label allows (`provenance_allowed`) — so a `proven` Observation is caught
  (INV-OBS-NOPROVEN family).

Per edge: relationship type in `framework._RELS`; any `scan_id` present on props/from_key/
to_key that disagrees with the scan is a leak (edges partition through endpoints, so
presence is NOT demanded — avoids false positives on canonical adapter edges); provenance in
enum + allowed for the rtype (INV-PROV-REL).

**Why not `framework.validate_node`?** The gate's "well-formed" node carries only a *subset*
of CpgMethod's required props (no `commit_sha`/`is_external`); full `validate_node` would flag
it. The any-repo invariant suite is deliberately narrower than full schema conformance —
partition + provenance + known-label + nothing-dropped — so the checks are explicit.

### Seam touch — `ScanResult.graph`
Added `graph: GraphHandle | None` to `ScanResult` and populated it in `scan()`, because the
live/acceptance polarity (`test_live_owner_repo_invariants_if_supplied`,
`test_cp_acceptance.py`) asserts `check_invariants(result.graph, result.scan_id) == []` over a
real scan. Additive defaulted field — no existing caller breaks; no shadow pipeline added.

## Files touched
- `dispatch/driver.py` — added `check_invariants` + `_node_ref`; added `ScanResult.graph`
  field and threaded `graph=graph` in `scan()`. (CODE ONLY — no tests/gate/schema/fixtures.)

## Both-polarity fixture
The gate's own tests ARE the both-polarity fixture (they live in `tests/`, immutable to me):
- **FIRE (clean passes):** `test_wellformed_graph_has_no_violations` — a well-formed graph
  yields `[]`.
- **Defect-caught (checker can go RED):** `test_unpartitioned_node_is_flagged` and
  `test_provenanceless_node_is_flagged` — an unpartitioned / provenance-less node yields ≥1
  violation. A checker that always returns `[]` certifies nothing (Doc 12).

**Falsification proof (RED→GREEN):** I temporarily neutered `check_invariants` to
`return []` unconditionally → the two defect tests went RED (see output below), confirming the
checker genuinely goes RED on a defect. Reverted; re-ran green.

## PASTED gate output

### Falsification probe (check_invariants → always `[]`):
```
.FFs
FAILED tests/test_cp_invariants_anyrepo.py::test_unpartitioned_node_is_flagged
  assert [] != []  -- "an unpartitioned node must be flagged"
FAILED tests/test_cp_invariants_anyrepo.py::test_provenanceless_node_is_flagged
  assert [] != []  -- "a provenance-less node must be flagged"
2 failed, 1 passed, 1 skipped in 0.02s
```

### Gate GREEN (after revert):
```
$ .venv/bin/python -m pytest tests/test_cp_invariants_anyrepo.py -v -p no:cacheprovider
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0
rootdir: /Users/krishkuchroo/Documents/sentryV2
configfile: pytest.ini
collected 4 items

tests/test_cp_invariants_anyrepo.py::test_wellformed_graph_has_no_violations PASSED [ 25%]
tests/test_cp_invariants_anyrepo.py::test_unpartitioned_node_is_flagged PASSED [ 50%]
tests/test_cp_invariants_anyrepo.py::test_provenanceless_node_is_flagged PASSED [ 75%]
tests/test_cp_invariants_anyrepo.py::test_live_owner_repo_invariants_if_supplied SKIPPED [100%]

========================= 3 passed, 1 skipped in 0.02s =========================
```
(The 1 skip is the live-owner-repo polarity; it activates only when `SENTRY_ACCEPT_REPO`
is set at acceptance — never a vacuous pass.)

### Regression check — driver.py is shared; touched `ScanResult`/`scan()`:
```
$ .venv/bin/python -m pytest tests/test_cp_scan_e2e.py tests/test_cp_verdict_driver.py \
    tests/test_cp_correlate_min.py tests/test_cp_scan_frontdoor.py \
    tests/test_cp_degrade_graceful.py tests/test_cp_acceptance.py -q
.............s
13 passed, 1 skipped in 1.86s
```
No prior control-plane gate regressed. (1 skip = cp.acceptance, blocked/skips without
`SENTRY_ACCEPT_REPO`.)

## Status
Gate G-CP-INVARIANTS is GREEN with the defect-polarity present and falsified RED→GREEN.
Not self-approving; the orchestrator re-runs the gate and an independent reviewer must ACCEPT.

## [orchestrator] builder rc=0 @ 2026-07-05T18:16:47Z
Build complete for **cp.invariants-anyrepo**.

## What I did
Built `dispatch/driver.py::check_invariants(graph, scan_id) -> list[str]` — the any-repo well-formedness checker (Doc 23 §2). It reads a finished `GraphHandle` and returns violation strings (`[]` == clean), asserting per-node/edge:
- **schema-conformant** — label/type must be a canonical `schema.json` construct (unmapped → flagged, never silently dropped);
- **scan_id-partitioned** — `scan_id` present and equal to this scan (INV-PART-SYS), plus `service_id` on service-layer labels (INV-PART-SERVICE);
- **provenance-labeled** — `provenance` in the enum and allowed for that label (catches the `proven`-Observation, INV-OBS-NOPROVEN).

I used explicit checks rather than full `framework.validate_node` on purpose: the gate's "well-formed" node carries only a subset of CpgMethod's required props, so full conformance would falsely flag it — the any-repo suite is deliberately narrower (partition + provenance + known-label + nothing-dropped). It also stays behind the Wall: a checker, never a fact-writer or verdict.

I added an additive `ScanResult.graph` field (threaded in `scan()`) because the live/acceptance polarity reads `result.graph` — no existing caller breaks, no shadow pipeline.

## What I ran (pasted in the unit file)
- **Gate GREEN:** `3 passed, 1 skipped` (the skip is the live-owner-repo polarity, active only under `SENTRY_ACCEPT_REPO`).
- **Falsification RED→GREEN:** neutering `check_invariants` to always-`[]` turned both defect tests RED (unpartitioned + provenance-less), proving the checker can go RED; reverted, re-ran green.
- **No regressions:** the 6 driver-sharing CP gates → `13 passed, 1 skipped`.

Full build log + pasted output is in `BUILD_STATE/units/cp.invariants-anyrepo.md`. I have not marked anything approved or green — the orchestrator re-runs G-CP-INVARIANTS and an independent reviewer must ACCEPT.


## [orchestrator] objective gate G-CP-INVARIANTS pass=True (debug loops=0) @ 2026-07-05T18:16:47Z
...s                                                                     [100%]
3 passed, 1 skipped in 0.01s


---

## [REVIEWER] independent cross-agent review @ 2026-07-05 (≠ Builder)

Reviewed against docs/contracts/23 §2, INTERFACES I2/I5/I6, gate G-CP-INVARIANTS.

**1. Gate re-run — GREEN (independently):**
```
$ .venv/bin/python -m pytest tests/test_cp_invariants_anyrepo.py -v -p no:cacheprovider
tests/test_cp_invariants_anyrepo.py::test_wellformed_graph_has_no_violations PASSED [ 25%]
tests/test_cp_invariants_anyrepo.py::test_unpartitioned_node_is_flagged PASSED [ 50%]
tests/test_cp_invariants_anyrepo.py::test_provenanceless_node_is_flagged PASSED [ 75%]
tests/test_cp_invariants_anyrepo.py::test_live_owner_repo_invariants_if_supplied SKIPPED [100%]
========================= 3 passed, 1 skipped in 0.02s =========================
```

**2. Falsification RED→GREEN (my own sabotage — neutered `check_invariants` to `return []`):**
```
FAILED tests/test_cp_invariants_anyrepo.py::test_unpartitioned_node_is_flagged
FAILED tests/test_cp_invariants_anyrepo.py::test_provenanceless_node_is_flagged
==================== 2 failed, 1 passed, 1 skipped in 0.03s ====================
```
Restored → `3 passed, 1 skipped`. Confirms the checker genuinely goes RED on a defect (Doc 12);
the well-formed polarity also constrains it (a checker that always fires would fail
`test_wellformed`). Both polarities are real, not vacuous.

**3. Interface + schema conformance:** `check_invariants` is a pure CHECKER — it reads a finished
`GraphHandle` and returns violation strings; it emits NO node/edge and decides NO verdict, so the
Wall (§0) is intact and I2/I5 hold. Conformance is measured against schema.json-derived
`framework._NODES/_RELS/_PROV_ENUM/service_id_applies/provenance_allowed` (not hard-coded lists),
covering INV-PART-SERVICE + INV-OBS-NOPROVEN as the gate declares. The additive `ScanResult.graph`
field defaults `None` → no caller breaks: the 5 driver-sharing CP gates re-ran `13 passed`.

**4. Cheat check:** Builder edited ONLY `dispatch/driver.py` (its `may_edit`). `tests/`,
`gate_registry.yaml`, and `schema/` are unmodified (`git status` clean for those; the gate test's
last commit is the scaffolding `adecb0b`, not the builder). No gate/fixture/invariant weakening.

**DECISION: ACCEPT.**
