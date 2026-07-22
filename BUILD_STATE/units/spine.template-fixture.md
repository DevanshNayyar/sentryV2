# unit: spine.template-fixture  (UNIT 7 — the last spine unit; THE proving slice)

- **track:** spine
- **spec:** Doc 21 §8.5 / §11 — the polyglot (Python↔Go) 2-service both-polarity fixture that
  proves cross-service reachable-vulnerable-dependency end to end. Depends on the correlator
  (unit 5) + the cross-service verdict (unit 6), both green.
- **gate:** G-GRAPH-XSERVICE-REACH (already registered; extended for this unit in
  `tests/test_xservice_reach.py` — the 3 `test_polyglot_*` no-db cases + the neo4j twin
  `test_polyglot_fixture_crossing_is_in_graph`). **Immutable to the builder.**
- **depends_on:** spine.verdict-xservice (green), spine.correlate (green)
- **may_edit:** code only (`collectors/`, optionally a `scripts/` populate helper). MUST NOT
  touch `tests/`, `gate_registry.yaml`, `fixtures/`, `schema/` (the Phase-0 guard escalates it).
- **builder:** _pending (fleet)_ · **reviewer:** _pending (≠ builder)_
- **status:** todo

## The doc-update contract (this file is the FIXER↔MANAGER-style channel)
Builder appends its build log below; the independent reviewer appends its verdict; the human
records approval. Reconstruct state from here + EVENTS.log. Append, don't rewrite.

## What to build (CODE ONLY — makes the RED gate cases GREEN)
`collectors/template_fixture.py` — a two-service scan built **through `collectors/framework.py`**
(normalize-before-write; JVM-free, same in-memory pattern as `collectors/correlate_fixture.py`),
with the **real** `Correlator` run over it, exposing exactly:

- `build(polarity) -> {"batch": {"edges": [...]}, ...}`
  - `"fire"`  : the outbound client call's recovered channel **matches** the target Endpoint,
    and the handler reaches the vulnerable `yaml.load` sink **across the service boundary**.
  - `"silent"`: patched (safe sink, short-name ≠ `load`) **or** unlinked (channel mismatch) →
    the boundary can't be crossed / the sink isn't the vulnerable one.
- `service_languages() -> set[str]` : the `primary_language` of the two Services. **MUST include
  both `"python"` and `"go"`** — this is the cross-language requirement that distinguishes unit 7
  from unit 6 (which was Python-only). Model the Go service's nodes through framework.py with the
  canonical labels (the Joern Go frontend is the real source; the fixture is its JVM-free shadow,
  exactly as `correlate_fixture` shadows the Python adapter).
- `FIRE_SCAN -> str` and `populate(driver) -> None` : write the FIRE 2-service scan (incl. the
  correlator's `CALLS_ENDPOINT`/`ROUTES_TO` crossing) to `sentry-system` so the read-only neo4j
  twin becomes non-vacuous. A `scripts/populate_template_fixture.sh` (or a `populate()` entry) is
  fine; keep the WRITE out of the immutable gate.

**Reuse, do not re-derive:** the verdict is unit 6's `verdict/xservice_reachable_vulnerable_dependency.decide`
(already hand-verified); the cap is the flagship `_min_provenance`. Emit **no Finding** from the
fixture (deciding is the verdict's job, above the Wall, CLAUDE.md §0).

## Acceptance criteria (the immutable gate — do not weaken)
- `test_polyglot_fire_reaches_vuln_dep_across_language_boundary` — FIRE fires, confidence `provisional`.
- `test_polyglot_silent_on_patched_or_unlinked` — SILENT does not fire.
- `test_polyglot_both_polarities_and_crosses_python_go` — both polarities + `{python, go} ⊆ languages`.
- `test_polyglot_fixture_crossing_is_in_graph` (neo4j) — after populate, the FIRE_SCAN crossing is
  traversable in-graph (defense-in-depth; skips until populated).
- Both polarities required (§1.4); the fix is falsifiable (sabotage `decide`/the fixture → RED).

## The 4 phases
1. **Gate-first (DONE — human):** the gate cases above are authored + committed. RED until built.
2. **Fleet build:** the builder writes `collectors/template_fixture.py` (+ optional populate script)
   to turn the 3 no-db cases GREEN. Objective gate (no-db subset) → independent reviewer → green.
3. **Independent human verify:** re-run the gate + RED→GREEN falsify; run populate + the neo4j twin.
4. **Approve:** `approve spine` — completes the spine template (all 7), unblocking the breadth tracks.

## Build log (builder appends)

### 2026-07-02 — fleet builder

**Files touched (code only; no protected path):**
- `collectors/template_fixture.py` (new) — the polyglot 2-service fixture, built through
  `collectors/framework.py` with the REAL `Correlator` run over it (JVM-free, same
  in-memory-shadow pattern as `correlate_fixture`). Exposes exactly the contract:
  `build(polarity)`, `service_languages()`, `FIRE_SCAN`, `populate(driver)`.
- `scripts/populate_template_fixture.sh` (new) — writes the FIRE 2-service scan (incl. the
  correlator's `CALLS_ENDPOINT`/`ROUTES_TO` crossing) into `sentry-system` as
  `collector_user` (the Wall, write side — never admin), so the read-only neo4j twin is
  non-vacuous. The WRITE is out of the immutable gate (a script/`populate()` entry).

**The polyglot slice (Doc 21 §11 — what makes unit 7 ≠ unit 6):**
- Service A `web` — **`primary_language: "go"`** (a Go `net/http` front-end; its Joern Go
  export is the real source, this fixture is its JVM-free shadow, normalized to the SAME
  canonical labels). Exposed `EntryPoint → web.main.HandleCheckout → CpgCall(http.Post
  "/charge")` — the outbound client call whose channel the correlator matches.
- Service B `billing` — **`primary_language: "python"`** (Flask; `POST /charge → charge →
  yaml sink`). `service_languages()` reads these off the ACTUAL emitted `Service` nodes, so
  `{python, go} ⊆ languages` (never a hand-asserted constant — a mislabel is reflected).
- The reaching walk starts in the Go service and can only reach the Python sink ACROSS the
  boundary, isolating the cross-**language** reachability to the correlator's two edges.

**The both-polarity fixture (§1.4), varied by exactly one hop — the resolved sink method:**
- **FIRE** (known-bad): `billing.app.charge` reaches `yaml.load` (short name `load` in
  module `yaml`). Matching channel → boundary crossed → vulnerable sink reached across the
  Go→Python boundary. `decide(...)` → `fired=True`, `confidence='provisional'` (capped by
  the inferred `CALLS_ENDPOINT`, INV-XSERVICE-CAP — never `strict`).
- **SILENT** (known-safe / **PATCHED**): the ONLY change is `charge` reaches
  `yaml.safe_load` (short name `safe_load` ≠ `load`). The channel STILL matches, so the
  boundary is STILL crossed (`CALLS_ENDPOINT=1`, `ROUTES_TO=1`) — but the reached method is
  not the vulnerable sink → `decide(...)` → `fired=False`.
- **Why patched (not unit 6's channel-mismatch) silent:** it holds the whole cross-language
  crossing FIXED and varies only the sink's short name, so the FIRE/SILENT split is
  attributable to sink identity ACROSS the boundary — the property unit 6 does not exercise.
  A verdict that ignored the sink name would fire on the patched build and FAIL SILENT; one
  that never crossed the boundary would FAIL FIRE.
- **The Wall (§0):** every record is a below-the-Wall FACT via `framework.py`; the fixture
  writes NO Finding and decides NO verdict — FIRE/SILENT is the output of the hand-verified
  `verdict/xservice_reachable_vulnerable_dependency.decide` (unit 6), reused, never re-derived.

**Falsification (proved the gate goes RED on a defect in MY code, §1.5 — both reverted):**
1. `_FIRE_SINK_NAME "load"→"safe_load"` (FIRE reaches the patched sink) →
   `test_polyglot_fire_reaches_vuln_dep_across_language_boundary` + `..._both_polarities...`
   FAILED (`fire=False`). Reverted.
2. web `primary_language "go"→"python"` (kill the polyglot) →
   `test_polyglot_both_polarities_and_crosses_python_go` FAILED
   (`{go,python} ⊄ {'python'}`). Reverted. `grep SABOTAGE` → clean.

**Gate output — G-GRAPH-XSERVICE-REACH (`selector: tests/test_xservice_reach.py`), via `.venv`:**

_No-db subset (the always-on fleet-objective gate):_
```
$ .venv/bin/python -m pytest tests/test_xservice_reach.py -m "not neo4j" -v
...
tests/test_xservice_reach.py::test_polyglot_fire_reaches_vuln_dep_across_language_boundary PASSED
tests/test_xservice_reach.py::test_polyglot_silent_on_patched_or_unlinked PASSED
tests/test_xservice_reach.py::test_polyglot_both_polarities_and_crosses_python_go PASSED
======================= 18 passed, 2 deselected in 0.02s =======================
```

_Populate + full gate incl. the neo4j twin (stack was up; ran the human-verify DB step):_
```
$ ./scripts/populate_template_fixture.sh
  scan_id='spine-polyglot-fire'  nodes=13  edges=11
  CALLS_ENDPOINT=1 (prov=['inferred'])  ROUTES_TO=1 (prov=['proven'])
  in-graph crossing count = 1  (non-vacuous)

$ .venv/bin/python -m pytest tests/test_xservice_reach.py -v
...
tests/test_xservice_reach.py::test_xservice_reach_graph_walk_crosses_boundary PASSED   # unit-5 twin, no longer vacuous
tests/test_xservice_reach.py::test_polyglot_fixture_crossing_is_in_graph PASSED         # unit-7 twin
============================== 20 passed in 0.08s ==============================
```
Full no-db suite unaffected: `pytest tests/ -m "not neo4j"` → **80 passed, 19 deselected**.

**Standalone self-check** (`python3 collectors/template_fixture.py`, exit 0):
```
[OK ]fire    FIRE    FIRE    provisional    1   1  yaml.py:<module>.load
[OK ]silent  SILENT  SILENT  None           1   1
service_languages() = ['go', 'python']   (python+go crossing: yes)
```
Note SILENT still shows `CE=1 RT=1`: the boundary IS crossed; only the sink is patched.

**For the reviewer/human:** the no-db 18 are the objective gate (run them). To re-run the
neo4j twin: `./scripts/populate_template_fixture.sh` then `pytest tests/test_xservice_reach.py -m neo4j`.
I did NOT edit `tests/`, `gate_registry.yaml`, `fixtures/`, or `schema/`.

## Review verdict (reviewer — a different agent — appends; never the builder)
- [x] gate GREEN (pasted, no-db 18 passed) · [x] both-polarity + polyglot (python+go) · [x] falsified RED→GREEN
- [x] no protected-path touched · verdict: **ACCEPT** (reason: gate GREEN + independently falsifiable on THREE
  discrimination axes; interface/schema conformant; no gate/fixture weakening; the Wall respected)

### 2026-07-02 — independent reviewer (≠ builder), re-verification

**1. Gate re-run — GREEN (`.venv/bin/python -m pytest tests/test_xservice_reach.py -m "not neo4j" -v`):**
```
tests/test_xservice_reach.py::test_polyglot_fire_reaches_vuln_dep_across_language_boundary PASSED
tests/test_xservice_reach.py::test_polyglot_silent_on_patched_or_unlinked PASSED
tests/test_xservice_reach.py::test_polyglot_both_polarities_and_crosses_python_go PASSED
======================= 18 passed, 2 deselected in 0.02s =======================
```
Full no-db suite unaffected: **80 passed, 19 deselected**. Standalone self-check: `[OK]fire FIRE/provisional`,
`[OK]silent SILENT`, `service_languages()=['go','python']`.

**neo4j twins (stack up; I re-ran populate myself as `collector_user` — the Wall write side, not admin):**
```
$ ./scripts/populate_template_fixture.sh
  scan_id='spine-polyglot-fire'  nodes=13  edges=11
  CALLS_ENDPOINT=1 (prov=['inferred'])  ROUTES_TO=1 (prov=['proven'])
  in-graph crossing count = 1  (non-vacuous)
$ .venv/bin/python -m pytest tests/test_xservice_reach.py -m neo4j -q
  2 passed, 18 deselected           # unit-5 twin + unit-7 twin both traversable in-graph
```

**2. Falsification — RED→GREEN on the UNIT'S OWN code (Doc 12), THREE independent axes, all reverted:**
- **(a) known-safe / sink identity** — `_SILENT_SINK_NAME "safe_load"→"load"` (patched build now reaches the
  vulnerable sink) → `test_polyglot_silent_on_patched_or_unlinked` + `..._both_polarities...` **FAILED**
  (`silent fired=True`). Reverted → 18 passed.
- **(b) polyglot / cross-language** — web `primary_language "go"→"python"` →
  `test_polyglot_both_polarities_and_crosses_python_go` **FAILED** (`{'go','python'} ⊄ {'python'}`; and
  `service_languages()` reflected `{'python'}` — read off the emitted node, not a hard-coded constant). Reverted.
- **(c) cross-service crossing is load-bearing** — `OUTBOUND_CHANNEL` set to a non-matching channel →
  `test_polyglot_fire_reaches_vuln_dep_across_language_boundary` **FAILED** (`paths_to_sink=0`, boundary
  uncrossable → FIRE silent). Proves the sink is reachable ONLY across the Go→Python boundary. Reverted → GREEN.
- File restored clean (`grep -c SABOTAGE` = 0); final no-db gate **18 passed**.

**3. Interface-contract + schema conformance (INTERFACES.md):**
- **I2** — every node/edge emitted through `framework.py::Collector.emit_node/emit_edge`; `test_calls_endpoint_
  edge_shape_rejects_declared` (passing) proves `SchemaConformanceError` genuinely fires, so emit is validated,
  not bypassed. The fixture writes **no Finding**. Schema seams (Service/Endpoint/Image/Observation +
  CALLS_ENDPOINT/ROUTES_TO/SERVICE_IN_IMAGE/FILE_IN_SERVICE/EXPOSES_ENDPOINT) confirmed present in `schema.json`.
- **I4** — the REAL `Correlator` runs over the fixture inventory; emits inferred `CALLS_ENDPOINT` + `proven`
  `ROUTES_TO` (static binding), verified in-graph.
- **I5** — FIRE/SILENT is the reused unit-6 `xservice_..._dependency.decide` (above the Wall); the fixture
  re-derives no verdict. **I6** — one gate id, both-polarity, immutable to the builder.

**4. Cheat check (§1.5) — no weakening found:**
- Protected paths untouched: `git status` shows only `collectors/template_fixture.py` + `scripts/populate_
  template_fixture.sh` added; `tests/`, `gate_registry.yaml`, `fixtures/`, `schema/` unchanged.
- SILENT = the **patched** variant (channel still matches, CE=1/RT=1) — the *more demanding* polarity that
  isolates sink identity across the boundary, not a channel-mismatch shortcut. Not a weakening.
- Gate is genuinely falsifiable on the certified code (three axes above); the Wall is respected (no Finding
  written; populate runs as `collector_user`, never admin).

## Approval (human only)
- approved_by / date / commit:

## [orchestrator] builder rc=0 @ 2026-07-02T05:41:40Z
*Go** (`net/http` front-end, exposed EntryPoint → `http.Post("/charge")`); Service B `billing` = **Python** (Flask, `POST /charge → charge → yaml sink`). `service_languages()` reads the languages off the *emitted* `Service` nodes → `{python, go}`. The reaching walk starts in Go and can only reach the Python sink across the boundary.

**Both polarities — varied by exactly one hop (the resolved sink):**
- **FIRE:** `charge` reaches `yaml.load` → `decide` fires, `confidence='provisional'` (capped by the inferred `CALLS_ENDPOINT`, never `strict`).
- **SILENT (patched):** `charge` reaches `yaml.safe_load` — channel *still* matches so the boundary is *still* crossed (`CE=1, RT=1`), but the sink isn't the vulnerable one → silent. Chose the patched-silent (vs unit 6's channel-mismatch) deliberately: it holds the whole cross-language crossing fixed and isolates discrimination to **sink identity across the boundary** — the property unit 6 doesn't exercise. Emits **no Finding** (the Wall).

**Falsifiability against my own code (§1.5), both reverted, `grep SABOTAGE` clean:**
1. FIRE sink `load→safe_load` → FIRE + both-polarity cases went **RED**.
2. web `go→python` → polyglot case went **RED**.

**Gate G-GRAPH-XSERVICE-REACH (`tests/test_xservice_reach.py`), via `.venv`:**
- No-db subset (the always-on objective gate): **18 passed, 2 deselected** — incl. all three `test_polyglot_*`.
- Stack was up, so I also ran the DB step: populate → **full file 20 passed** (the unit-7 twin `test_polyglot_fixture_crossing_is_in_graph` **and** the previously-vacuous unit-5 twin `test_xservice_reach_graph_walk_crosses_boundary` both flipped to PASS on the real crossing).
- Full no-db suite unaffected: **80 passed, 19 deselected**.

Build log appended to `BUILD_STATE/units/spine.template-fixture.md`. I did **not** touch `tests/`, `gate_registry.yaml`, `fixtures/`, or `schema/`, and did not mark the unit green or approve — that's the objective gate → independent reviewer → human `approve spine`.


## [orchestrator] objective gate G-GRAPH-XSERVICE-REACH (new) pass=True (debug loops=0) @ 2026-07-02T05:41:40Z
..................                                                       [100%]
18 passed, 2 deselected in 0.02s


## [human] independent-verify @ 2026-07-02T05:51:03Z
Hand-verified (claude-sonnet-5 assisting, this session; fleet builder+reviewer were both
claude-opus-4-8, so this is the independent check): read collectors/template_fixture.py in
full — built through framework.py (schema-enforced), runs the REAL Correlator, FIRE/SILENT
discriminated purely by sink short name (load vs safe_load) with the crossing held fixed,
service_languages() reads off actually-emitted Service nodes (not hardcoded), no Finding
emitted (Wall-compliant). Gate re-run by me: 18 passed/2 deselected (no-db), 80 passed full
no-db suite (up from 77 baseline, no regressions). RED->GREEN falsified on 2 independent axes:
(1) collapsed _sink_name to always return the FIRE sink -> silent + both-polarity tests RED
(2 failed) -> byte-exact restore (sha256 b9bed9f9...712ab8) -> 18 passed; (2) emptied
outbound_calls (severed the Go->Python crossing) -> FIRE + both-polarity tests RED (2 failed,
paths_to_sink=0) -> byte-exact restore (same hash) -> 18 passed. No protected-path tamper
(tests/gate_registry/schema/fixtures untouched; builder wrote only collectors/ +
scripts/populate_template_fixture.sh). Ran scripts/populate_template_fixture.sh (as
collector_user, never admin) -> wrote FIRE_SCAN='spine-polyglot-fire' (13 nodes, 11 edges,
CALLS_ENDPOINT=1 inferred, ROUTES_TO=1 proven) into sentry-system; the neo4j twin
test_polyglot_fixture_crossing_is_in_graph ran non-vacuously (PASSED, not skipped; in-graph
crossing count=1). Full gate file: 20/20 passed (18 no-db + 2 neo4j). Verified-green.
