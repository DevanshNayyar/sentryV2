# JS Request-Source Taint Seeding — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make request-derived field-access chains (`req.body.x`, `req.query.y`) seed taint so the already-wired `reachable_tainted_sink` verdict fires on real Express input (closes the NodeGoat 0-findings gap).

**Architecture:** A request-source is an `<operator>.fieldAccess` CALL whose base-chain root `IDENTIFIER` is a request object (`req`/`request`). `collapse_flows` collects those nodes and adds them to the seed list of the **existing** param-source `REACHING_DEF` walk, which already emits `FLOWS_TO` self-flows that `reachable_tainted_sink` consumes. No new verdict, no schema change, no prune change.

**Tech Stack:** Python 3.14 (`.venv`), Joern `jssrc` frontend (`~/joern/joern-cli`), pytest. Gate runs via `driver.findings_for_captured_cpg` (no DB, no JVM at gate-time).

## Global Constraints

- **Behind the Wall (§0):** adapter-seed + inert catalog data + fixtures + gate only. No verdict logic change, no `schema/` change, no `prune_graphson.py` change.
- **Builders may not edit `tests/` or `gate_registry.yaml` (§10).** Task 1 (fixtures + gate authoring) and gate **registration** are **owner/§2 acts**; Task 2 (the seed) is the builder act. Marked per task below.
- **Gate-first (§1):** the gate is authored RED and must fail *for the right reason* (vuln SILENT because unseeded) before any implementation.
- **Prove narrow first (§9):** JavaScript/Express only. Name-match only (`{"req","request"}`); no positional handler detection.
- **Provenance** of the seeded self-flow = `inferred`; Finding confidence expected `provisional`.
- **Run gates through the venv (§10):** `.venv/bin/python -m pytest …`. A bare `python3` may lack deps.
- **Restore falsification sabotage with `Edit`, never `git checkout`** (untracked files aren't restored; tracked edits are discarded). Nuke `__pycache__` before trusting a RED/GREEN: `find . -name __pycache__ -type d -exec rm -rf {} +`.
- **SPIKE-verified facts** (do not re-derive): seeding the outer `fieldAccess` node reaches the sink; seeding the `req` *parameter* does not; the pruned fixture already retains `CALL`/`IDENTIFIER`/`REACHING_DEF`/`ARGUMENT`.

---

## File Structure

| File | Responsibility |
|---|---|
| `fixtures/javascript_request_source_gold/vulnerable/app.js` | tiny Express handler: `req.body.cmd` + `req.query.region` → `child_process.exec` (FIRES) |
| `fixtures/javascript_request_source_gold/safe/app.js` | `req.body.cmd` read but sink gets a constant (SILENT, no-reach) |
| `fixtures/javascript_request_source_gold/capture.sh` | jssrc capture → pruned graphson (mirrors `javascript_taint_gold/capture.sh`) |
| `fixtures/javascript_request_source_gold/{vulnerable,safe}.graphson.json` | committed pruned CPG exports (the gate inputs) |
| `tests/test_js_request_source_e2e.py` | both-polarity gate `G-TAINT-JS-REQSRC-E2E` |
| `dispatch/catalog_data/param_sources.py` | add `REQUEST_PARAM_NAMES` (inert data) |
| `collectors/joern_adapter.py` | `collapse_flows`: collect request-rooted fieldAccess seeds; feed the existing walk |

---

## Task 1 (OWNER / §2): Capture fixtures + author the RED gate

**Files:**
- Create: `fixtures/javascript_request_source_gold/vulnerable/app.js`
- Create: `fixtures/javascript_request_source_gold/safe/app.js`
- Create: `fixtures/javascript_request_source_gold/capture.sh`
- Create (generated): `fixtures/javascript_request_source_gold/{vulnerable,safe}.graphson.json`
- Test: `tests/test_js_request_source_e2e.py`

**Interfaces:**
- Consumes: `driver.findings_for_captured_cpg(graphson_path) -> list[Finding]` (existing); each `Finding` has `.finding_type: str`.
- Produces: committed graphson fixtures + the gate the builder must turn GREEN in Task 2.

- [ ] **Step 1: Create the vulnerable fixture** (local-variable form — the exact shape SPIKE-verified)

`fixtures/javascript_request_source_gold/vulnerable/app.js`:
```javascript
const child_process = require('child_process');
const express = require('express');
const app = express();
app.post('/run', (req, res) => {
  const cmd = req.body.cmd;
  child_process.exec(cmd);
  const region = req.query.region;
  child_process.exec(region);
  res.send('ok');
});
```

- [ ] **Step 2: Create the safe fixture** (no-reach negative)

`fixtures/javascript_request_source_gold/safe/app.js`:
```javascript
const child_process = require('child_process');
const express = require('express');
const app = express();
app.post('/run', (req, res) => {
  const cmd = req.body.cmd;   // read but never reaches the sink
  res.send('ok');
  child_process.exec('ls -la');   // constant argument — not tainted
});
```

- [ ] **Step 3: Create the capture script** (mirrors `javascript_taint_gold/capture.sh`)

`fixtures/javascript_request_source_gold/capture.sh`:
```bash
#!/usr/bin/env bash
# Capture tiny both-polarity JS request-source CPG exports for G-TAINT-JS-REQSRC-E2E (--language jssrc).
set -euo pipefail
JP="${JOERN_PARSE:-$HOME/joern/joern-cli/joern-parse}"
JE="${JOERN_EXPORT:-$HOME/joern/joern-cli/joern-export}"
HERE="$(cd "$(dirname "$0")" && pwd)"
PRUNE="$HERE/../docling_cpg/prune_graphson.py"
JVM="-J-XX:+UseG1GC"; WORK="$(mktemp -d)"
capture() { local n="$1" s="$HERE/$1" c="$WORK/$1.bin" e="$WORK/exp_$1"
  rm -rf "$e"; "$JP" $JVM "$s" --language jssrc --output "$c" >/dev/null
  "$JE" $JVM --repr=all --format=graphson --out "$e" "$c" >/dev/null
  python3 "$PRUNE" "$e/export.json" "$HERE/$n.graphson.json"; echo "wrote $HERE/$n.graphson.json"; }
for d in vulnerable safe; do capture "$d"; done
echo "javascript_request_source_gold capture complete."
```

- [ ] **Step 4: Run the capture** (produces the committed graphson; ~2-4 min, JVM)

Run: `chmod +x fixtures/javascript_request_source_gold/capture.sh && fixtures/javascript_request_source_gold/capture.sh`
Expected: `wrote …/vulnerable.graphson.json`, `wrote …/safe.graphson.json`, `… capture complete.` Both `.graphson.json` files now exist and are non-empty.

- [ ] **Step 5: Write the both-polarity gate**

`tests/test_js_request_source_e2e.py`:
```python
"""G-TAINT-JS-REQSRC-E2E — request-derived fieldAccess sources (req.body.x / req.query.y) seed
taint into reachable_tainted_sink. Both polarity over committed jssrc CPG exports (no DB, no JVM)."""
from pathlib import Path

from dispatch import driver

_GOLD = Path(__file__).resolve().parents[1] / "fixtures" / "javascript_request_source_gold"


def _finding_types(name: str) -> set:
    graphson = _GOLD / f"{name}.graphson.json"
    return {f.finding_type for f in driver.findings_for_captured_cpg(str(graphson))}


def test_request_source_reaches_sink_fires():
    # req.body.cmd / req.query.region flow into child_process.exec -> reachable_tainted_sink FIRES
    assert "reachable_tainted_sink" in _finding_types("vulnerable")


def test_request_source_no_reach_silent():
    # req.body.cmd is read but never reaches the sink (exec gets a constant) -> SILENT
    assert "reachable_tainted_sink" not in _finding_types("safe")
```

- [ ] **Step 6: Run the gate — verify it is RED for the RIGHT reason**

Run: `find . -name __pycache__ -type d -exec rm -rf {} + ; .venv/bin/python -m pytest tests/test_js_request_source_e2e.py -v`
Expected: `test_request_source_reaches_sink_fires` **FAILS** (`reachable_tainted_sink` absent — the fieldAccess source is not seeded yet); `test_request_source_no_reach_silent` **PASSES**. A RED "fires" test with a PASSING "silent" test is the correct pre-build state.

- [ ] **Step 7: (OWNER §2) Register the gate + commit**

Register `G-TAINT-JS-REQSRC-E2E` in `gate_registry.yaml` (owner act — the builder never edits it). Then:
```bash
git add fixtures/javascript_request_source_gold tests/test_js_request_source_e2e.py
git commit -m "test: RED both-polarity gate G-TAINT-JS-REQSRC-E2E (req.body/req.query source unseeded -> vuln SILENT)"
```

---

## Task 2 (BUILDER): Seed request-rooted fieldAccess sources → gate GREEN

**Files:**
- Modify: `dispatch/catalog_data/param_sources.py` (add `REQUEST_PARAM_NAMES`)
- Modify: `collectors/joern_adapter.py` — `collapse_flows` (~lines 165-273)

**Interfaces:**
- Consumes: `REQUEST_PARAM_NAMES: frozenset[str]`; the existing `collapse_flows` locals `verts`, `rd`, `arg_parent`, `arg_index`, `enclosing_real_arg`, `stitch_target`, `source_params`, `param_flows`, and helpers `_prop`, `_unwrap`, `_deepint`.
- Produces: additional `FLOWS_TO` self-flows (`out==in`, `provenance="inferred"`) for request-sourced sinks — no new edge shape, so `reachable_tainted_sink` is unchanged.

- [ ] **Step 1: Add the request-source catalog data**

In `dispatch/catalog_data/param_sources.py`, append:
```python
# Request-object parameter/identifier names (spec 2026-07-10): a fieldAccess chain rooted at one of
# these (req.body.x, req.query.y) is a taint SOURCE in a JS/Express handler. Framework-scoped data,
# extended per-language as new frontends are proven (Flask/Koa/Rails — see the design §9).
REQUEST_PARAM_NAMES = frozenset({"req", "request"})
```

- [ ] **Step 2: Track fieldAccess base operands in `collapse_flows`**

In `collectors/joern_adapter.py`, in `collapse_flows`, add one dict beside the existing initialisers (near `arg_index: dict = {}`):
```python
    arg_children: dict = {}       # parent call node -> {ARGUMENT_INDEX -> child node} (base-operand lookup)
```
Then extend the `ARGUMENT` branch of the edge loop so it also records the child under its parent by index. Replace:
```python
        elif lbl == "ARGUMENT":
            ch = _unwrap(e["inV"])
            arg_parent[ch] = _unwrap(e["outV"])
            if ch in verts:
                arg_index[ch] = _deepint(_prop(verts[ch], "ARGUMENT_INDEX"))
```
with:
```python
        elif lbl == "ARGUMENT":
            ch = _unwrap(e["inV"])
            parent = _unwrap(e["outV"])
            arg_parent[ch] = parent
            if ch in verts:
                idx = _deepint(_prop(verts[ch], "ARGUMENT_INDEX"))
                arg_index[ch] = idx
                arg_children.setdefault(parent, {})[idx] = ch
```

- [ ] **Step 3: Import the catalog + collect request-source fieldAccess nodes**

Extend the late import in the param-source block. Replace:
```python
    from dispatch.catalog_data.param_sources import (  # late: keep the adapter cycle-free
        SOURCE_ANNOTATIONS, SOURCE_ANNOTATION_NAMES)
```
with:
```python
    from dispatch.catalog_data.param_sources import (  # late: keep the adapter cycle-free
        SOURCE_ANNOTATIONS, SOURCE_ANNOTATION_NAMES, REQUEST_PARAM_NAMES)
```
Then, immediately after the existing `source_params = [...]` line, add the fieldAccess-source collection:
```python
    # Request-source seeds (spec 2026-07-10): a request-derived fieldAccess chain (req.body.x /
    # req.query.y) is a taint source. Identify an <operator>.fieldAccess CALL whose base-chain root
    # IDENTIFIER name is a request object (REQUEST_PARAM_NAMES); seed the walk FROM that fieldAccess
    # node — the EXPRESSION, not the parameter (verified: seeding the param dead-ends at the nested
    # base). Reuses the SAME REACHING_DEF walk + self-flow anchor as the annotated-param seed below;
    # seeding inner/dead-end fieldAccess nodes is harmless (they reach no sink -> emit nothing).
    def _base_root_name(fa):
        cur, guard = fa, 0
        while guard < 32:
            guard += 1
            v = verts.get(cur)
            if v is None:
                return None
            if v["label"] == "IDENTIFIER":
                return _prop(v, "NAME")
            if v["label"] == "CALL" and _prop(v, "METHOD_FULL_NAME") == "<operator>.fieldAccess":
                cur = arg_children.get(cur, {}).get(1)   # base operand (ARGUMENT_INDEX 1)
                if cur is None:
                    return None
                continue
            return None
        return None
    request_source_fas = [
        vid for vid, v in verts.items()
        if v["label"] == "CALL" and _prop(v, "METHOD_FULL_NAME") == "<operator>.fieldAccess"
        and _base_root_name(vid) in REQUEST_PARAM_NAMES
    ]
```

- [ ] **Step 4: Feed the request-source nodes into the existing seed walk**

Replace the param-source seed-loop header:
```python
    for p in source_params:
```
with:
```python
    for p in source_params + request_source_fas:
```
(No other change — the loop's `param_flows.add((rc, idx))` + the self-flow emission below already produce the `FLOWS_TO` the verdict reads.)

- [ ] **Step 5: Run the gate — verify GREEN**

Run: `find . -name __pycache__ -type d -exec rm -rf {} + ; .venv/bin/python -m pytest tests/test_js_request_source_e2e.py -v`
Expected: **both** tests PASS. `reachable_tainted_sink` now fires on the vulnerable fixture (`req.body.cmd` + `req.query.region`) and stays absent on the safe fixture.

- [ ] **Step 6: Falsify #1 — the seed is load-bearing** (prove RED-on-defect, §1.4)

Temporarily edit `dispatch/catalog_data/param_sources.py` → `REQUEST_PARAM_NAMES = frozenset()`.
Run: `find . -name __pycache__ -type d -exec rm -rf {} + ; .venv/bin/python -m pytest tests/test_js_request_source_e2e.py::test_request_source_reaches_sink_fires -v`
Expected: **FAILS** (no request source seeded → SILENT). Then **restore** via `Edit` (back to `frozenset({"req", "request"})`), rerun, confirm PASS.

- [ ] **Step 7: Falsify #2 — the negative is a real no-reach** (prove the safe fixture isn't vacuous)

Temporarily edit `fixtures/javascript_request_source_gold/safe/app.js` so the sink receives the tainted local: change `child_process.exec('ls -la');` to `child_process.exec(cmd);`. Re-capture just that fixture: `fixtures/javascript_request_source_gold/capture.sh` (or re-run for `safe`).
Run: `.venv/bin/python -m pytest tests/test_js_request_source_e2e.py::test_request_source_no_reach_silent -v`
Expected: **FAILS** (now reaches the sink → fires). Then **restore** `safe/app.js` via `Edit` and re-capture; confirm PASS. (Restore the committed `safe.graphson.json` too — re-run capture.)

- [ ] **Step 8: Commit**

```bash
git add dispatch/catalog_data/param_sources.py collectors/joern_adapter.py
git commit -m "feat(taint): seed request-rooted fieldAccess sources (req.body/req.query) into collapse_flows -> G-TAINT-JS-REQSRC-E2E GREEN"
```

---

## Task 3: Regression guard + live NodeGoat value proof

**Files:** none modified unless a regression forces a fix (then `collectors/joern_adapter.py` or `dispatch/catalog_data/param_sources.py`).

**Interfaces:**
- Consumes: the full no-DB gate suite; a local `OWASP/NodeGoat` checkout.
- Produces: evidence the change is non-regressing and delivers net-new recall.

- [ ] **Step 1: Run the full no-DB suite (regression guard)**

Run: `find . -name __pycache__ -type d -exec rm -rf {} + ; .venv/bin/python -m pytest tests/ -m "not neo4j" -q`
Expected: all prior tests still pass (~342 passed, +2 new). **If a previously-SILENT fixture now FIRES** because it has a var/param named `req`/`request`, that is the name-match over-trigger the design flags (§6) — resolve by tightening `_base_root_name` to also require the root identifier to resolve to a `METHOD_PARAMETER_IN` (the deferred stricter anchor), not by weakening the gate.

- [ ] **Step 2: Live NodeGoat value proof** (not a gate — no oracle)

Ensure a local checkout exists (e.g. `~/src/NodeGoat`). Run:
```bash
SENTRY_PERSIST=0 SENTRY_REFRESH_CANON=0 SENTRY_FABRIC_VERDICT=0 \
  .venv/bin/python ./sentry scan ~/src/NodeGoat
```
Expected: **net-new `reachable_tainted_sink` findings** on `req.body.*` / `req.query.*` patterns that were 0 before this change. Record the count in the task notes. This demonstrates the recall the fixture gate cannot (Doc 23 §2 — never gates on an arbitrary repo).

- [ ] **Step 3: Record outcome**

Note the live finding count and any regression resolution in `BUILD_STATE/` (or the branch's task record). No code commit unless Step 1 required a fix.

---

## Self-Review

**Spec coverage:**
- §2 goal (seed request fieldAccess → `reachable_tainted_sink`) → Task 2. ✓
- §4.1 source identification (fieldAccess whose base root ∈ `REQUEST_PARAM_NAMES`) → Task 2 Step 3 (`_base_root_name`). ✓
- §4.2 seeding via the existing param-source self-flow walk → Task 2 Step 4. ✓
- §4.3 catalog data → Task 2 Step 1. ✓
- §4.4 provenance `inferred` → inherited from the existing param self-flow emission (`provenance="inferred"`); confidence confirmed by the live/gate output. ✓
- §5 both-polarity gate + falsification → Task 1 (RED) + Task 2 Steps 5-7. ✓
- §6 regression guard → Task 3 Step 1. ✓
- §7 live NodeGoat → Task 3 Step 2. ✓
- §8 files touched → matches the File Structure table. ✓
- §10 owner/§2 vs builder split (gate + registration owner; seed builder) → Task 1 vs Task 2 headers. ✓

**Placeholder scan:** none — every code and command step is concrete.

**Type consistency:** `_base_root_name`, `arg_children`, `REQUEST_PARAM_NAMES`, `request_source_fas`, `source_params + request_source_fas`, and `driver.findings_for_captured_cpg(...).finding_type` are consistent across Tasks 1-2. ✓

**Note on ordering:** Task 1 is an OWNER/§2 act (fixtures + gate + registration); Task 2 is the BUILDER act. A fleet builder executing this plan performs only Task 2; Task 1 and gate registration are performed by the owner (per §10 protected-path rule).
