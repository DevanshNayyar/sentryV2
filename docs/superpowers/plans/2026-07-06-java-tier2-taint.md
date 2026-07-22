# Java Tier-2 Taint Detection Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a source→sink taint capability to Sentry v2 so `sentry scan` detects Java SQLi/LDAP/path-traversal/open-redirect/command-injection/XSS — vuln FIRES, safe SILENT — proven narrow-first on SQLi then extended to five more classes.

**Architecture:** A new `FLOWS_TO` CpgCall→CpgCall edge is a CALL→CALL collapse of Joern's `REACHING_DEF` data-dependence graph (intermediate identifiers/literals/`<operator>.*` calls bypassed), carrying the argument index it enters. A new `reachable_tainted_sink` verdict FIRES iff a taint source flows (FLOWS_TO*) into a sink's *dangerous* argument index AND the sink is reachable from an exposed entry. All facts below the Wall; verdict is a deterministic graph read above it.

**Tech Stack:** Python 3, Joern (`javasrc2cpg`, `--repr=all` GraphSON), pytest, Neo4j Cypher (verdict forms), the existing `collectors/framework.py` emit path and `dispatch/driver.py` scan pipeline.

## Global Constraints

- **Schema source of truth:** `schema/schema.json`; write only what it declares. Adding `FLOWS_TO` follows Doc 1 §9 (identity/provenance/invariant + `schema_version` bump + cite spec §4). Owner already approved this edge (2026-07-06).
- **The Wall (§0):** collectors write facts; deterministic reads produce verdicts; no prose verdict. `FLOWS_TO` is a normalized relabel of `REACHING_DEF`, never interpretation.
- **Provenance (Doc 2 §2.5 analogue):** `FLOWS_TO` = `proven` if both endpoints share an enclosing method (intraprocedural, direct DDG projection); `inferred` if stitched across methods via `RESOLVES_TO`.
- **Both-polarity (§1.4):** every unit ships a known-bad fixture that FIRES and a known-safe fixture that stays SILENT; each discriminator falsified (sabotage → gate RED).
- **Protected paths:** `tests/`, `fixtures/`, `gate_registry.yaml`, `schema/` are human-owned. Gate registration is a human act (§2). A builder that edits them must STOP for the owner.
- **Gate runner:** `.venv/bin/python -m pytest …` (the venv has PyYAML etc.; bare `python3` gives false collection errors).
- **Danger discriminator is arg-position-sensitive** (spike-proven): taint reaching a sink's *injection* arg (SQLi query string = arg 1; arg 0 is the receiver) is dangerous; reaching a safe arg (bound-params array = arg 2) is not.
- **Fixtures never read the target's answer key** (VulnerableApp `ExpectedIssue`) — captures are synthetic tiny sources.
- **Arg-index convention (Joern javasrc):** instance-call arg 0 = receiver; real arguments are 1-based.

---

## File Structure

- `schema/schema.json` — add `FLOWS_TO` relationship + `INV-FLOWS-TO` invariant + version bump. **[Task 1]**
- `collectors/joern_adapter.py` — keep `REACHING_DEF`; `collapse_flows()` → `FLOWS_TO` envelope edges; `normalize()` emits `FLOWS_TO`. **[Task 2]**
- `fixtures/docling_cpg/prune_graphson.py` — keep `REACHING_DEF` edges + `IDENTIFIER`/`LITERAL` nodes + `ARGUMENT` edges so the collapse survives pruning. **[Task 2]**
- `verdict/reachable_tainted_sink.py` — new verdict: pure `decide(...)` + `COMPOSITE_READ_STRICT/_PROVISIONAL`. **[Task 3]**
- `verdict/registry.py` — register `reachable_tainted_sink`. **[Task 3]**
- `dispatch/taint_catalog.py` — new: per-class source/sink/dangerous-arg/sanitizer signatures + `is_tainted_sink(...)`. **[Task 4, extended Task 5]**
- `dispatch/driver.py` — `_flow_records`, `_taint_source_records`, `_taint_sink_records`, `_run_reachable_tainted_sink`, `_VERDICT_BINDINGS` entry. **[Task 4, wired Task 6]**
- `fixtures/java_tier2_gold/` — tiny vuln+safe Java sources per class + `capture.sh` + pruned graphsons. **[Tasks 4–5]**
- `tests/test_taint_*.py` + `gate_registry.yaml` entries — the gates. **[all tasks; human-registered]**

---

## Task 1: Schema edge `FLOWS_TO` (§9 extension)

**Files:**
- Modify: `schema/schema.json` (relationships, validation_invariants, `$schema_meta.schema_version` + change_log)
- Test: `tests/test_schema_flows_to.py` (new)

**Interfaces:**
- Produces: schema relationship `FLOWS_TO {from: CpgCall, to: CpgCall, required: scan_id+provenance, optional: arg_index, provenance_allowed: [proven, inferred], database: system}`; invariant `INV-FLOWS-TO`.

- [ ] **Step 1: Write the failing test** — `tests/test_schema_flows_to.py`:

```python
import json
from pathlib import Path

SCHEMA = json.loads((Path(__file__).resolve().parents[1] / "schema" / "schema.json").read_text())

def test_flows_to_declared():
    rel = SCHEMA["relationships"]["FLOWS_TO"]
    assert rel["from"] == "CpgCall" and rel["to"] == "CpgCall"
    assert rel["database"] == "system"
    assert set(rel["required_properties"]) == {"scan_id", "provenance"}
    assert rel["provenance_allowed"] == ["proven", "inferred"]
    assert rel["crosses_wall"] is False

def test_flows_to_invariant_present():
    names = [inv.get("id") or inv.get("name") for inv in SCHEMA["validation_invariants"]]
    assert "INV-FLOWS-TO" in names

def test_schema_version_bumped():
    assert SCHEMA["$schema_meta"]["schema_version"] == "2.0.0-draft.6"
```

- [ ] **Step 2: Run to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_schema_flows_to.py -v`
Expected: FAIL (`KeyError: 'FLOWS_TO'`).

- [ ] **Step 3: Add `FLOWS_TO` to `schema/schema.json`** — in `relationships`, after `RESOLVES_TO`:

```json
"FLOWS_TO": {
  "database": "system",
  "from": "CpgCall",
  "to": "CpgCall",
  "description": "Data-dependence flow: the value produced by the source call reaches argument `arg_index` of the target call. A CALL->CALL collapse of Joern's REACHING_DEF DDG (identifier/literal/operator-call nodes bypassed). Backbone of taint; the v4 traversal-condition seam (Doc 18).",
  "required_properties": { "scan_id": "STRING", "provenance": "STRING (proven|inferred per Doc 2 §2.5 analogue)" },
  "optional_properties": { "arg_index": "INTEGER" },
  "provenance_allowed": ["proven", "inferred"],
  "required_for_flagship": false,
  "crosses_wall": false
}
```
In `validation_invariants` add:
```json
{ "id": "INV-FLOWS-TO", "applies_to": "FLOWS_TO", "rule": "every FLOWS_TO carries scan_id == the scan and provenance in {proven, inferred}; both endpoints are CpgCall in the same scan_id" }
```
Bump `$schema_meta.schema_version` to `"2.0.0-draft.6"` and prepend a `change_log` entry citing "Doc 1 §9 extension; authorizes docs/superpowers/specs/2026-07-06-java-tier2-taint-design.md §4 (FLOWS_TO taint edge)".

- [ ] **Step 4: Run to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_schema_flows_to.py -v` → PASS. Then `.venv/bin/python -m pytest tests/ -m "not neo4j" -q` → 278 prior + 3 new pass, 0 regressions.

- [ ] **Step 5: Commit**

```bash
git add schema/schema.json tests/test_schema_flows_to.py
git commit -m "taint.schema-edge: add FLOWS_TO relationship (§9) + INV-FLOWS-TO; gate G-TAINT-SCHEMA"
```
**HUMAN GATE:** register `G-TAINT-SCHEMA` (→ `tests/test_schema_flows_to.py`) in `gate_registry.yaml` (owner act).

---

## Task 2: Adapter — collapse REACHING_DEF → FLOWS_TO

**Files:**
- Modify: `collectors/joern_adapter.py` (`_MAPPED_EDGES`/node keep for collapse input; add `collapse_flows`; `project_graphson` emits FLOWS_TO envelope edges; `normalize` emits `FLOWS_TO`)
- Modify: `fixtures/docling_cpg/prune_graphson.py` (keep `REACHING_DEF`, `ARGUMENT` edges + `IDENTIFIER`/`LITERAL` nodes)
- Test: `tests/test_taint_adapter_flows.py` (new; uses committed fixture from Task 4's capture OR the SQLi capture)

**Interfaces:**
- Consumes: raw Joern GraphSON (with `REACHING_DEF`, `ARGUMENT`, `ARGUMENT_INDEX`).
- Produces: `collapse_flows(graphson_inner) -> list[dict{src_uid?, out, in, arg_index}]` at the envelope level (keyed by Joern node id, resolved to CpgCall uids in `normalize`); `FLOWS_TO` edges in the normalized batch with `provenance` + optional `arg_index`.

**Verified algorithm (spike 2026-07-06, real Joern output):** a *real call* is a `CALL` whose `METHOD_FULL_NAME` does NOT start with `<operator>`. Transparent nodes (traverse through): `IDENTIFIER`, `LITERAL`, and `<operator>.*` calls (assignment/addition/fieldAccess/arrayInitializer). For each real call `S`, BFS over `REACHING_DEF`; when reaching a node whose enclosing real-call ancestor (climb `ARGUMENT` parents) is a real call `T != S`, emit `FLOWS_TO(S -> T, arg_index=index of the child directly under T)` and stop that branch. This produced VULN: `Map.get -> JdbcTemplate.query @ arg 1`; SAFE (parameterized): flow enters only arg 2 — exactly the both-polarity discriminator.

- [ ] **Step 1: Write the failing test** — `tests/test_taint_adapter_flows.py`:

```python
import json
from pathlib import Path
from collectors.joern_adapter import project_graphson

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "java_tier2_gold"

def _flows(envelope):
    return [e for e in envelope["edges"] if e["label"] == "FLOWS_TO"]

def test_vuln_has_flow_into_query_arg1():
    gs = json.loads((FIX / "sqli_vulnerable.graphson.json").read_text())
    env = project_graphson(gs)
    # a FLOWS_TO edge lands on the JdbcTemplate.query call at arg_index 1
    assert any(e.get("arg_index") == 1 for e in _flows(env)), "no taint flow into query arg 1"

def test_safe_has_no_flow_into_query_arg1():
    gs = json.loads((FIX / "sqli_safe.graphson.json").read_text())
    env = project_graphson(gs)
    # parameterized: taint reaches arg 2 (bound params), never arg 1
    flows = _flows(env)
    # identify the query call node id via its projected CpgCall
    query_ids = [n["id"] for n in env["nodes"]
                 if n["label"] == "CALL" and "JdbcTemplate.query" in (n["props"].get("METHOD_FULL_NAME") or "")]
    assert query_ids
    assert not any(e["in"] in query_ids and e.get("arg_index") == 1 for e in flows)
```

*(This test depends on the Task 4 fixtures; if executing strictly in order, capture `sqli_vulnerable`/`sqli_safe` first via Task 4 Step A, or point the test at the SQLi capture used in the spike.)*

- [ ] **Step 2: Run to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_taint_adapter_flows.py -v`
Expected: FAIL (no `FLOWS_TO` edges in envelope).

- [ ] **Step 3a: Extend `prune_graphson.py`** — keep the DDG. Add to `_MAPPED_NODE_LABELS` used by prune: `IDENTIFIER`, `LITERAL` (the collapse traverses them). Add to the edge keep-set: `REACHING_DEF` (any endpoints) and `ARGUMENT` (any endpoints). Keep `<operator>.*` CALL nodes (already kept as CALL). Preserve node props `METHOD_FULL_NAME` (CALL), `ARGUMENT_INDEX` (all), `CODE`.

- [ ] **Step 3b: Add `collapse_flows` to `collectors/joern_adapter.py`:**

```python
def _deepint(x):
    while isinstance(x, dict) and "@value" in x:
        x = x["@value"]
    return x if isinstance(x, int) else None

def _is_real_call(vertex_label, method_full_name):
    return vertex_label == "CALL" and not (method_full_name or "").startswith("<operator>")

def collapse_flows(inner_graph):
    """Collapse Joern REACHING_DEF onto real-call -> real-call FLOWS_TO edges carrying the
    argument index at which the flow enters the target. Verified against real javasrc output
    (spec §4 spike). `inner_graph` is the raw {vertices, edges} (post-@value-unwrap)."""
    verts = {}
    for v in inner_graph["vertices"]:
        verts[_unwrap(v["id"])] = v
    def mfn(v):
        return _prop(v, "METHOD_FULL_NAME")
    rd = {}
    arg_parent, arg_index = {}, {}
    for e in inner_graph["edges"]:
        if e["label"] == "REACHING_DEF":
            rd.setdefault(_unwrap(e["outV"]), []).append(_unwrap(e["inV"]))
        elif e["label"] == "ARGUMENT":
            ch = _unwrap(e["inV"])
            arg_parent[ch] = _unwrap(e["outV"])
            arg_index[ch] = _deepint(_prop(verts[ch], "ARGUMENT_INDEX")) if ch in verts else None
    def enclosing_real_arg(n):
        cur = n
        while cur in arg_parent:
            pa = arg_parent[cur]
            pv = verts.get(pa)
            if pv is not None and _is_real_call(pv["label"], mfn(pv)):
                return pa, arg_index.get(cur)
            cur = pa
        return None, None
    real_calls = [vid for vid, v in verts.items() if _is_real_call(v["label"], mfn(v))]
    flows = set()
    for s in real_calls:
        seen = {s}
        stack = list(rd.get(s, []))
        while stack:
            n = stack.pop()
            if n in seen:
                continue
            seen.add(n)
            rc, idx = enclosing_real_arg(n)
            if rc is not None and rc != s:
                flows.add((s, rc, idx))
                continue
            for m in rd.get(n, []):
                if m not in seen:
                    stack.append(m)
    return [{"label": "FLOWS_TO", "out": a, "in": b, "arg_index": i} for (a, b, i) in flows]
```
In `project_graphson`, after building `edges`, extend the envelope: `edges.extend(collapse_flows(g))` (where `g` is the inner graph already computed). The envelope now carries `FLOWS_TO` edges keyed by Joern node id.

- [ ] **Step 3c: `normalize` emits `FLOWS_TO`** — in the edge loop of `JoernCpgAdapter.normalize`, add:

```python
elif e["label"] == "FLOWS_TO":
    src = id_to_call_uid.get(e["out"])
    dst = id_to_call_uid.get(e["in"])
    if src is not None and dst is not None:
        props = {"provenance": "proven"}  # intraprocedural direct DDG projection
        if isinstance(e.get("arg_index"), int):
            props["arg_index"] = e["arg_index"]
        self.emit_edge("FLOWS_TO", "CpgCall", {"uid": src},
                       "CpgCall", {"uid": dst}, props)
```
*(Interprocedural `inferred` stitch via `RESOLVES_TO` is added in Task 5 when a breadth fixture needs cross-method flow; SQLi is single-method.)*

- [ ] **Step 4: Run to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_taint_adapter_flows.py -v` → PASS (after Task 4 fixtures exist). Full: `.venv/bin/python -m pytest tests/ -m "not neo4j" -q` → 0 regressions.

- [ ] **Step 5: Commit**

```bash
git add collectors/joern_adapter.py fixtures/docling_cpg/prune_graphson.py tests/test_taint_adapter_flows.py
git commit -m "taint.adapter-flows: collapse REACHING_DEF -> FLOWS_TO (arg-index); gate G-TAINT-ADAPTER"
```
**HUMAN GATE:** register `G-TAINT-ADAPTER`. **Falsify:** make `collapse_flows` treat `<operator>.*` as endpoints → VULN loses arg-1 flow → test RED (proves the transparency rule is load-bearing).

---

## Task 3: Verdict `reachable_tainted_sink`

**Files:**
- Create: `verdict/reachable_tainted_sink.py`
- Modify: `verdict/registry.py` (add entry)
- Test: `tests/test_taint_verdict.py` (new; synthetic graph, no Joern/DB)

**Interfaces:**
- Produces: `decide(flows, sources, sinks, reachable_methods) -> TaintVerdictResult(fired, finding_type, verdict_query_version, confidence, provenance, tainted_sinks, reasons)`.
  - `flows`: list of `{src, dst, arg_index}` (CpgCall uid → uid).
  - `sources`: set of source-call uids (a call the catalog judged a taint source).
  - `sinks`: list of `{uid, fqn, enclosing_method, dangerous_arg}` (catalog-judged sink calls).
  - `reachable_methods`: set of reachable method full-names (existing `_reachable_methods`).
- Module exposes `COMPOSITE_READ_STRICT`, `COMPOSITE_READ_PROVISIONAL`, `FINDING_TYPE = "reachable_tainted_sink"`, `VERDICT_QUERY_VERSION = "reachable_tainted_sink/v1"`.

- [ ] **Step 1: Write the failing test** — `tests/test_taint_verdict.py`:

```python
from reachable_tainted_sink import decide

# Graph: source S (Map.get) --FLOWS_TO arg1--> SINK (query, dangerous_arg=1), in reachable method m.
SRC = "uidS"; SINK = "uidQ"
SINKS = [{"uid": SINK, "fqn": "org.springframework.jdbc.core.JdbcTemplate.query",
          "enclosing_method": "m", "dangerous_arg": 1}]

def test_fires_when_taint_reaches_dangerous_arg_and_reachable():
    flows = [{"src": SRC, "dst": SINK, "arg_index": 1}]
    r = decide(flows, {SRC}, SINKS, {"m"})
    assert r.fired and r.tainted_sinks

def test_silent_when_taint_reaches_safe_arg():
    flows = [{"src": SRC, "dst": SINK, "arg_index": 2}]  # bound params
    r = decide(flows, {SRC}, SINKS, {"m"})
    assert not r.fired

def test_silent_when_unreachable():
    flows = [{"src": SRC, "dst": SINK, "arg_index": 1}]
    r = decide(flows, {SRC}, SINKS, set())  # m not reachable
    assert not r.fired

def test_silent_when_no_source():
    flows = [{"src": SRC, "dst": SINK, "arg_index": 1}]
    r = decide(flows, set(), SINKS, {"m"})  # SRC not a taint source
    assert not r.fired

def test_transitive_flow_through_intermediate_call():
    MID = "uidM"
    flows = [{"src": SRC, "dst": MID, "arg_index": 1}, {"src": MID, "dst": SINK, "arg_index": 1}]
    r = decide(flows, {SRC}, SINKS, {"m"})
    assert r.fired
```

- [ ] **Step 2: Run to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_taint_verdict.py -v`
Expected: FAIL (`ModuleNotFoundError: reachable_tainted_sink`).

- [ ] **Step 3: Implement `verdict/reachable_tainted_sink.py`:**

```python
"""verdict/reachable_tainted_sink — a TAINTED SINK reachable from an exposed entry.

THE WALL (§0). The adapter records FLOWS_TO facts (a CALL->CALL collapse of Joern's DDG);
this module never records a fact. FIRE/SILENT is a deterministic read: a taint SOURCE reaches
a SINK's DANGEROUS argument index via FLOWS_TO*, AND the sink's method is reachable. The danger
axis is arg-position-sensitive (SQLi query string vs bound-params slot), never a symbol match.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional

FINDING_TYPE = "reachable_tainted_sink"
VERDICT_QUERY_VERSION = "reachable_tainted_sink/v1"

COMPOSITE_READ_PROVISIONAL = """
USE `sentry-fabric`.live
MATCH (e:EntryPoint {scan_id: $scan_id, exposure: 'exposed'})
      -[:ENTERS_AT]->(:CpgMethod {scan_id: $scan_id})
      (()-[:CONTAINS_CALL]->(:CpgCall {scan_id: $scan_id})
         -[:RESOLVES_TO]->(:CpgMethod {scan_id: $scan_id}))*
      -[:CONTAINS_CALL]->(sink:CpgCall {scan_id: $scan_id})
WHERE sink.uid IN $dangerous_tainted_sink_uids
RETURN sink.uid AS sink_uid, sink.code AS sink_code
"""
COMPOSITE_READ_STRICT = """
USE `sentry-fabric`.live
MATCH rp = (e:EntryPoint {scan_id: $scan_id, exposure: 'exposed'})
      -[:ENTERS_AT]->(:CpgMethod {scan_id: $scan_id})
      (()-[:CONTAINS_CALL]->(:CpgCall {scan_id: $scan_id})
         -[:RESOLVES_TO]->(:CpgMethod {scan_id: $scan_id}))*
      -[:CONTAINS_CALL]->(sink:CpgCall {scan_id: $scan_id})
WHERE sink.uid IN $dangerous_tainted_sink_uids
  AND all(r IN relationships(rp) WHERE r.provenance = 'proven')
RETURN sink.uid AS sink_uid, sink.code AS sink_code
"""
# NOTE: $dangerous_tainted_sink_uids is the sink set the taint sub-read selects — a sink whose
# dangerous_arg is FLOWS_TO*-reachable from a source. The graph form computes that set with a
# FLOWS_TO* variable-length match on the taint spine; decide() below is its no-db shadow.

@dataclass(frozen=True)
class TaintVerdictResult:
    fired: bool
    finding_type: str = FINDING_TYPE
    verdict_query_version: str = VERDICT_QUERY_VERSION
    confidence: Optional[str] = None
    provenance: Optional[str] = None
    tainted_sinks: tuple = field(default_factory=tuple)
    reasons: tuple = field(default_factory=tuple)

def _sources_reaching(flows, sources, dst, dangerous_arg):
    """True iff a taint source reaches `dst` via FLOWS_TO*, ENTERING dst at dangerous_arg.
    Walk FLOWS_TO backward from dst; the final hop into dst must carry arg_index==dangerous_arg."""
    # forward adjacency
    fwd = {}
    for f in flows:
        fwd.setdefault(f["src"], []).append((f["dst"], f.get("arg_index")))
    # nodes that can reach dst AT the dangerous arg: BFS forward from each source, tracking entry arg
    for src in sources:
        seen = {src}
        stack = [src]
        while stack:
            n = stack.pop()
            for (b, idx) in fwd.get(n, []):
                if b == dst and idx == dangerous_arg:
                    return True
                if b not in seen:
                    seen.add(b)
                    stack.append(b)
    return False

def decide(flows, sources, sinks, reachable_methods) -> TaintVerdictResult:
    reachable = set(reachable_methods or ())
    src_set = set(sources or ())
    fired = []
    for s in sinks or []:
        if s.get("enclosing_method") not in reachable:
            continue
        if _sources_reaching(flows or [], src_set, s["uid"], s.get("dangerous_arg")):
            fired.append((s.get("fqn"), s.get("enclosing_method")))
    reasons = (f"flows={len(flows or [])}", f"sources={len(src_set)}",
               f"sinks={len(sinks or [])}", f"tainted_reachable={len(fired)}")
    if not fired:
        return TaintVerdictResult(fired=False, reasons=reasons)
    return TaintVerdictResult(fired=True, confidence="provisional", provenance="inferred",
                              tainted_sinks=tuple(fired), reasons=reasons)
```
Add to `verdict/registry.py` `REGISTRY`:
```python
"reachable_tainted_sink": {
    "version": "reachable_tainted_sink/v1",
    "strict_query_id": "reachable_tainted_sink/v1#strict",
    "provisional_query_id": "reachable_tainted_sink/v1#provisional",
    "snapshot_pin_policy": "pinned-reference-snapshot",
    "module": "reachable_tainted_sink",
    "asserts": (
        "A taint SOURCE reaches a SINK's dangerous argument index via FLOWS_TO* (the "
        "CALL->CALL collapse of the DDG) AND the sink's method is reachable from an exposed "
        "EntryPoint; taint into a safe argument (bound params) or an unreachable sink stays "
        "SILENT. Strict: fully-proven reach+flow path. Provisional: admits inferred edges."),
},
```

- [ ] **Step 4: Run to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_taint_verdict.py -v` → 5 PASS. `.venv/bin/python -c "import verdict.registry"` no error (import-time validation). Full no-DB suite: 0 regressions.

- [ ] **Step 5: Commit**

```bash
git add verdict/reachable_tainted_sink.py verdict/registry.py tests/test_taint_verdict.py
git commit -m "taint.verdict: reachable_tainted_sink decide()+forms, registry entry; gate G-TAINT-VERDICT"
```
**HUMAN GATE:** register `G-TAINT-VERDICT`. **Falsify:** drop the `arg_index == dangerous_arg` check → safe-arg polarity RED; drop the reachability check → unreachable polarity RED (both conjuncts load-bearing).

---

## Task 4: SQLi reference class — catalog + driver binding + e2e gate

**Files:**
- Create: `dispatch/taint_catalog.py`
- Modify: `dispatch/driver.py` (`_flow_records`, `_taint_source_records`, `_taint_sink_records`, `_run_reachable_tainted_sink`)
- Create fixtures: `fixtures/java_tier2_gold/{sqli_vulnerable,sqli_safe}/*.java`, `capture.sh`, pruned `*.graphson.json`
- Test: `tests/test_taint_sqli_e2e.py` (new)

**Interfaces:**
- Consumes: driver graph handle; `collapse_flows` output already normalized to `FLOWS_TO` edges.
- Produces: `taint_catalog.SOURCES` (set of source FQN patterns), `taint_catalog.SINKS` (`{fqn: TaintSinkSpec(dangerous_arg, sanitizer_fqns)}`), `taint_catalog.is_source(call_record)`, `taint_catalog.sink_spec(call_record)`. Reuses Tier-1 `_fqn_candidates`.
- Driver: `_run_reachable_tainted_sink(scan_id, graph)` → `reachable_tainted_sink.decide(...)`.

- [ ] **Step A: Capture & commit fixtures.** Create `fixtures/java_tier2_gold/sqli_vulnerable/Vuln.java` (string-concat query) and `sqli_safe/Safe.java` (parameterized `new Object[]{id}`), a `capture.sh` mirroring `fixtures/java_tier1_gold/capture.sh` (joern-parse `--language javasrc` → `joern-export --repr=all --format=graphson` → the extended `prune_graphson.py`). Run it; commit the pruned graphsons.

```bash
bash fixtures/java_tier2_gold/capture.sh   # requires Joern; heavy, run once
git add fixtures/java_tier2_gold
```

- [ ] **Step 1: Write the failing e2e test** — `tests/test_taint_sqli_e2e.py` (mirror `tests/test_java_tier1_e2e.py`, drive the real `findings_for_captured_cpg` path):

```python
from pathlib import Path
import pytest
from dispatch import driver

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "java_tier2_gold"

def _fire(name):
    gp = FIX / name
    if not gp.exists():
        pytest.fail(f"missing fixture {name}; run fixtures/java_tier2_gold/capture.sh")
    findings = driver.findings_for_captured_cpg(str(gp), sbom=None)
    return any(f.finding_type == "reachable_tainted_sink" for f in findings)

def test_sqli_vulnerable_fires():
    assert _fire("sqli_vulnerable.graphson.json") is True

def test_sqli_safe_silent():
    assert _fire("sqli_safe.graphson.json") is False
```

- [ ] **Step 2: Run to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_taint_sqli_e2e.py -v`
Expected: FAIL (verdict not bound in the driver; no findings).

- [ ] **Step 3a: Create `dispatch/taint_catalog.py`:**

```python
"""dispatch/taint_catalog — the arg-sensitive TAINT catalog (the Wall's danger predicate for
Tier-2). Mirrors dispatch/sink_catalog: it judges which calls are taint SOURCES and which are
SINKS (with the dangerous argument index), by FQN candidate-set (Tier-1 Unit 0). No verdict here."""
from __future__ import annotations
from dataclasses import dataclass, field

@dataclass(frozen=True)
class TaintSinkSpec:
    dangerous_arg: int
    sanitizer_fqns: frozenset = field(default_factory=frozenset)

# HTTP-parameter taint sources (attacker-controlled).
SOURCES = frozenset({
    "java.util.Map.get",
    "javax.servlet.http.HttpServletRequest.getParameter",
})

# fqn -> spec. dangerous_arg: the injection argument index (Joern instance-call: 0 = receiver).
SINKS = {
    "org.springframework.jdbc.core.JdbcTemplate.query": TaintSinkSpec(dangerous_arg=1),
}

def _candidates(call_record):
    # reuse the Tier-1 candidate set: regex-callee OR method_full_name split at ':'
    return set(call_record.get("fqns") or ([call_record["fqn"]] if call_record.get("fqn") else []))

def is_source(call_record) -> bool:
    return bool(_candidates(call_record) & SOURCES)

def sink_spec(call_record):
    for fqn in _candidates(call_record):
        if fqn in SINKS:
            return SINKS[fqn]
    return None
```

- [ ] **Step 3b: Add driver extractors + binding to `dispatch/driver.py`:**

```python
def _flow_records(graph) -> list:
    """FLOWS_TO edges as {src, dst, arg_index} over CpgCall uids."""
    out = []
    for e in graph.edges if hasattr(graph, "edges") else _iter_edges(graph):
        if _e(e, "rtype", "type") != "FLOWS_TO":
            continue
        props = _edge_dict(e)
        out.append({"src": props.get("out_uid") or props.get("from_uid"),
                    "dst": props.get("in_uid") or props.get("to_uid"),
                    "arg_index": props.get("arg_index")})
    return out

def _taint_source_records(graph) -> set:
    return {r["uid"] for r in _sink_records(graph) if taint_catalog.is_source(r)}

def _taint_sink_records(graph) -> list:
    out = []
    for r in _sink_records(graph):
        spec = taint_catalog.sink_spec(r)
        if spec is not None:
            out.append({"uid": r["uid"], "fqn": r["fqn"],
                        "enclosing_method": r["enclosing_method"],
                        "dangerous_arg": spec.dangerous_arg})
    return out

def _run_reachable_tainted_sink(scan_id, graph):
    return reachable_tainted_sink.decide(
        _flow_records(graph), _taint_source_records(graph),
        _taint_sink_records(graph), _reachable_methods(graph))
```
Add `import reachable_tainted_sink` at top and `"reachable_tainted_sink": _run_reachable_tainted_sink` to `_VERDICT_BINDINGS`. Ensure `_sink_records` exposes each call's `uid` (add `"uid": r["uid"]` to the dict it builds if not already present) — needed to key sources/sinks. **Note:** `_flow_records` must resolve endpoint uids; if the graph edge stores endpoint identity differently, adapt to the same accessor `_reach_edges` uses (verify against `_edge_dict`).

- [ ] **Step 4: Run to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_taint_sqli_e2e.py -v` → 2 PASS (vuln FIRES, safe SILENT). If RED: check `_flow_records` endpoint-uid accessor and that `_sink_records` carries `uid`; fix code, re-run the identical test. Full no-DB suite: 0 regressions; `driver.check_invariants` clean on both fixtures.

- [ ] **Step 5: Commit**

```bash
git add dispatch/taint_catalog.py dispatch/driver.py tests/test_taint_sqli_e2e.py
git commit -m "taint.catalog-sqli: SQLi source/sink catalog + driver binding; gate G-TAINT-SQLI-E2E"
```
**HUMAN GATE:** register `G-TAINT-SQLI-E2E`. **Falsify:** set `dangerous_arg=2` → safe FIRES / vuln SILENT (both polarities flip) — proves arg-sensitivity is load-bearing.

---

## Task 5: Breadth — five more vuln classes

**Files:**
- Modify: `dispatch/taint_catalog.py` (add `SOURCES`/`SINKS` entries)
- Modify: `collectors/joern_adapter.py` (add interprocedural `inferred` FLOWS_TO stitch via RESOLVES_TO, if a class needs cross-method flow)
- Create fixtures: `fixtures/java_tier2_gold/{ldap,path,redirect,cmdi,xss}_{vulnerable,safe}/`
- Test: `tests/test_taint_breadth_e2e.py` (parametrized, mirrors Task 4)

**Interfaces:** each class is a `SINKS` entry `{fqn: TaintSinkSpec(dangerous_arg, sanitizer_fqns)}` + a source in `SOURCES`. No verdict/engine change (that is the point of the shared capability).

Catalog additions (confirmed FQNs from `BUILD_STATE/JAVA_TRACK_RESUME.md`; dangerous_arg per API shape — verify each against its own capture):

| Class | Sink FQN | dangerous_arg | Safe discriminator |
|-------|----------|---------------|--------------------|
| cmd-injection | `java.lang.Runtime.exec` | 1 | arg is a constant / allow-listed command |
| path-traversal | `java.nio.file.Paths.get` | 1 | value passed through `Path.normalize` + base-dir check (sanitizer_fqns) |
| open-redirect | `javax.servlet.http.HttpServletResponse.sendRedirect` | 1 | value is a constant / relative-only |
| LDAP | `javax.naming.directory.DirContext.search` | 1 | value escaped via `javax.naming.ldap` filter encode (sanitizer_fqns) |
| XSS | `javax.servlet.jsp.JspWriter.print` / `java.io.PrintWriter.print` | 1 | value HTML-escaped (sanitizer_fqns) |

- [ ] **Step 1:** For EACH class, write tiny vuln + safe Java sources (source→sink, safe adds parameterization/sanitizer/constant), add to `capture.sh`, run capture, commit fixtures. Add the parametrized e2e test asserting vuln FIRES / safe SILENT (same shape as Task 4 Step 1, one `(class, vuln, safe)` tuple each).

- [ ] **Step 2:** Run `.venv/bin/python -m pytest tests/test_taint_breadth_e2e.py -v` → all FAIL (catalog entries absent).

- [ ] **Step 3:** Add the `SINKS`/`SOURCES` entries above. Where a safe fixture uses a sanitizer, extend `decide`/catalog so a source→sink flow that passes through a `sanitizer_fqns` call is treated as broken (add sanitizer nodes as a set the taint walk must not cross — a new `sanitizers` argument to `decide`, defaulting empty; update Task 3 tests to cover it). Where a class needs cross-method flow (source in a controller, sink in a service), add the interprocedural `inferred` stitch in the adapter (map a flow into a `METHOD_PARAMETER_IN` to the callee's parameter via `RESOLVES_TO`).

- [ ] **Step 4:** Re-run until each class is vuln-FIRE / safe-SILENT. Full no-DB suite: 0 regressions.

- [ ] **Step 5:** Commit per class or as one breadth commit:
```bash
git add dispatch/taint_catalog.py collectors/joern_adapter.py fixtures/java_tier2_gold tests/test_taint_breadth_e2e.py
git commit -m "taint.breadth: LDAP/path/redirect/cmdi/XSS catalog + fixtures; gates G-TAINT-{LDAP,PATH,REDIRECT,CMDI,XSS}-E2E"
```
**HUMAN GATE:** register the five `G-TAINT-*-E2E` gates. **Falsify each:** swap the class's `dangerous_arg` or remove its sanitizer handling → its safe/vuln polarity flips RED.

---

## Task 6: Integration — wire into the front door + live proof

**Files:**
- Modify: `dispatch/driver.py` / `dispatch/router.py` if the front-door verdict set is explicitly listed (confirm `run_verdicts` already iterates `registry.REGISTRY` + `_VERDICT_BINDINGS` — it does, so Task 4's binding auto-wires; this task PROVES the whole chain).
- Test: `tests/test_taint_integration.py` (new)

**Interfaces:** the owner requirement — "make sure all units are able to integrate." `run_verdicts` already drives every registered verdict with a binding; this task asserts the SQLi + breadth taint findings appear through the *same* production path a live scan uses, and `check_invariants` (incl. INV-FLOWS-TO) is clean.

- [ ] **Step 1: Write the failing integration test** — `tests/test_taint_integration.py`:

```python
from pathlib import Path
import pytest
from dispatch import driver

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "java_tier2_gold"

def test_front_door_drives_taint_verdict():
    """run_verdicts (the front door's verdict hub) surfaces the taint finding end-to-end."""
    gp = FIX / "sqli_vulnerable.graphson.json"
    if not gp.exists():
        pytest.fail("run fixtures/java_tier2_gold/capture.sh")
    findings = driver.findings_for_captured_cpg(str(gp), sbom=None)
    taint = [f for f in findings if f.finding_type == "reachable_tainted_sink"]
    assert taint, "front door did not drive reachable_tainted_sink"
    # co-exists with Tier-1: a Tier-1 fixture still fires its own verdict (no regression)

def test_flows_to_invariant_clean():
    gp = FIX / "sqli_vulnerable.graphson.json"
    graph = driver._graph_for_captured_cpg(str(gp))  # or the internal builder findings_for_captured_cpg uses
    violations = driver.check_invariants(graph, graph_scan_id(graph))
    assert violations == []
```
*(Adapt `_graph_for_captured_cpg`/`graph_scan_id` to the actual helper `findings_for_captured_cpg` uses to build the graph; if not separately exposed, assert `check_invariants` inside a thin wrapper.)*

- [ ] **Step 2:** Run → FAIL if the invariant checker doesn't yet know `FLOWS_TO` (it should pass through generically; if `check_invariants` rejects the unknown edge, that is the RED to fix).

- [ ] **Step 3:** Ensure `check_invariants` accepts `FLOWS_TO` (schema-conformant edge) and enforces INV-FLOWS-TO (both endpoints CpgCall, provenance ∈ {proven, inferred}, scan_id matches). Add the minimal invariant check if the generic one doesn't cover the edge.

- [ ] **Step 4:** Run `.venv/bin/python -m pytest tests/test_taint_integration.py -v` → PASS. Then the **live proof** (documented, not a CI gate — needs Joern + the target):

```bash
export SENTRY_ACCEPT_REPO=./VulnerableApp-master
PYTHONPATH=.:collectors:oracle:verdict .venv/bin/python -c "from dispatch import driver; r=driver.scan('./VulnerableApp-master', workdir='/tmp'); print(len(r.findings), 'findings', sum(f.finding_type=='reachable_tainted_sink' for f in r.findings), 'taint'); print(driver.check_invariants(r.graph, r.scan_id) if hasattr(r,'graph') else 'n/a')"
```
Expected: taint findings > 0 (SQLi at minimum), `check_invariants` clean. Paste output into the unit record.

- [ ] **Step 5: Commit**

```bash
git add dispatch/driver.py tests/test_taint_integration.py
git commit -m "taint.wire: integration gate G-TAINT-INTEGRATION; front door drives taint verdict end-to-end"
```
**HUMAN GATE:** register `G-TAINT-INTEGRATION`. Update `CLAUDE.md §10` + `BUILD_STATE/JAVA_TRACK_RESUME.md`: Tier 2 BUILT; update `build_plan.yaml` / MEMORY.

---

## Self-Review

**Spec coverage:** §2 capability → Tasks 1–3; §4 FLOWS_TO edge → Task 1 (+ arg_index refinement); §5 data flow → Task 2 (adapter) + Task 3 (verdict); §6 units 0–5 → Tasks 1–6 (1:1); §7 fixtures → Task 4 Step A + Task 5; §8 discipline → HUMAN GATE + Falsify per task; integration requirement → Task 6. No gaps.

**Placeholder scan:** No TBD/TODO. Two adaptation notes are explicit (`_flow_records` endpoint-uid accessor must match `_edge_dict`; `_graph_for_captured_cpg` helper name) — flagged because the exact driver internal is verify-at-build, not inventable; the surrounding code is complete.

**Type consistency:** `decide(flows, sources, sinks, reachable_methods)` signature identical across Task 3 definition, tests, and Task 4 `_run_reachable_tainted_sink` call. `TaintSinkSpec.dangerous_arg` int used consistently. `FLOWS_TO` props `{scan_id, provenance, arg_index?}` identical in Task 1 schema, Task 2 emit, Task 3/4 consumption. `finding_type == "reachable_tainted_sink"` identical in module, registry, tests.

**Scope:** one capability, one plan; breadth (Task 5) reuses the engine unchanged. Coherent for a single execution.
