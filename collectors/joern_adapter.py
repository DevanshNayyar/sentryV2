"""
Doc 8 / Doc 21 L2-L3 — Joern-backed CPG adapter (supersedes the Python-`ast`
adapter as the production depth engine).

The `ast` adapter (collectors/cpg_adapter.py) proved the Wall on ONE language by
hand-reading Python source. This adapter drives **Joern** — the open-source polyglot
CPG engine (Doc 21 §5, "primary depth engine") — and NORMALIZES its Code Property
Graph to the canonical Sentry 7-label subset BEFORE any fact reaches storage
(Doc 1 L2, INTERFACES I3). Because every Joern frontend (pysrc2cpg / gosrc2cpg /
javasrc2cpg / …) emits the SAME CPG vocabulary, this one normalizer is the seam that
makes ONE verdict query read facts from ANY language (Doc 21 §1 broad-first).

Three responsibilities, cleanly separated so the load-bearing part needs no JVM:

  1. drive_joern(src)      — I/O: shell `joern-parse` + `joern-export --format=graphson`
                             and return the raw TinkerPop GraphSON. (JVM-dependent.)
  2. project_graphson(gs)  — reduce GraphSON to a compact, version-stable export
                             envelope {nodes:[…], edges:[…]} of ONLY the labels this
                             adapter maps. This envelope is the adapter INPUT contract
                             (INTERFACES I3) and is what the both-polarity fixture
                             (collectors/joern_adapter_fixture.py) exercises WITHOUT a JVM.
  3. JoernCpgAdapter.normalize(export, entry_funcs) — the deterministic relabel to the
                             canonical schema, emitted through collectors/framework.py
                             (normalize-before-write; a non-conformant record raises
                             SchemaConformanceError and never becomes a write).

The relabel is DETERMINISTIC and preserves the original Joern node type in `cpg_type`
(Doc 4). It is NEVER interpretation: in particular the CALL's `DISPATCH_TYPE` is
carried through verbatim and drives RESOLVES_TO provenance by the fixed Doc 2 §2.5
rule (STATIC_DISPATCH→proven, DYNAMIC_DISPATCH→inferred). Joern marks ordinary Python
call sites DYNAMIC (Python's dynamic semantics), so a Python `yaml.load` RESOLVES_TO
edge is honestly `inferred` here — weaker than the `ast` adapter's heuristic `proven`,
and correctly caps the finding at `provisional`. Faithfulness beats optimism.

Joern → canonical mapping (the whole contract in one place):

    Joern node/edge (cpg_type kept)         canonical shape
    ─────────────────────────────────────   ─────────────────────────────────
    FILE (real source; NAME != N/A)          CpgFile
    METHOD                                   CpgMethod  (is_external from IS_EXTERNAL)
    CALL (DISPATCH_TYPE, METHOD_FULL_NAME)   CpgCall
    IMPORT (IMPORTED_AS)                      CpgModule  (import as seen in code)
    METHOD_PARAMETER_IN                       CpgParameter
    METHOD_RETURN                             CpgReturn
    METHOD -CONTAINS-> CALL                   CpgMethod -CONTAINS_CALL-> CpgCall
    CALL   -CALL->     METHOD (resolved)      CpgCall  -RESOLVES_TO->  CpgMethod
    METHOD -SOURCE_FILE-> FILE                CpgMethod -DEFINED_IN->  CpgFile
    (declared entry-point function)           EntryPoint -ENTERS_AT-> CpgMethod

EntryPoints are NOT a Joern node — they are declared by the entry-point/route
identification step (Doc 21 route_detectors). `normalize` takes the declared entry
function short-names and binds each to its resolved CpgMethod, exactly as the `ast`
adapter did, so the reachability walk has a start.
"""
from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path

from framework import Collector, synthesize_uid, dispatch_to_provenance

# Joern node labels this adapter maps (everything else in the CPG — BLOCK, IDENTIFIER,
# LITERAL, TYPE, TYPE_DECL, … — is intentionally not projected: it is not part of the
# canonical 7-label reachability subset).
_MAPPED_NODE_LABELS = {
    "FILE", "METHOD", "CALL", "IMPORT", "METHOD_PARAMETER_IN", "METHOD_RETURN",
}
# Joern edge labels this adapter maps, with the endpoint-label filter that selects the
# structural edge we mean (CONTAINS also connects METHOD to BLOCK/LOCAL/…; we take only
# METHOD→CALL). Kept as (out_label, in_label) constraints.
_MAPPED_EDGES = {
    "CONTAINS": ("METHOD", "CALL"),
    "CALL": ("CALL", "METHOD"),
    "SOURCE_FILE": ("METHOD", "FILE"),
}
# Tier-2 taint (spec 2026-07-06 §4): the data-dependence sub-graph the FLOWS_TO collapse walks.
# These nodes/edges are NOT projected to canonical nodes — they are the raw material the
# collapse consumes (in project_graphson) to synthesize CpgCall->CpgCall FLOWS_TO edges. The
# prune script (fixtures/docling_cpg/prune_graphson.py) keeps them so the collapse survives
# pruning and the captured-CPG gates replay it with no JVM.
_TAINT_NODE_LABELS = {"IDENTIFIER", "LITERAL"}          # transparent hops between real calls
_TAINT_EDGE_LABELS = {"REACHING_DEF", "ARGUMENT"}       # DDG flow + argument-index structure
# Param-source taint (spec 2026-07-07 §3): a handler parameter annotated with a source annotation
# (@RequestParam / @PathVariable / …) is a taint SOURCE even though no source *call* exists. The
# prune keeps the ANNOTATION nodes + the METHOD_PARAMETER_IN --AST--> ANNOTATION edge so
# collapse_flows can read the annotation off the parameter and seed a taint chain there. Like the
# _TAINT_* sets, these are NOT projected to canonical nodes — they are raw material the collapse
# consumes before the annotation/identifier nodes are dropped.
_PARAMSRC_NODE_LABELS = {"ANNOTATION"}
# Property projection per node label (Joern property name -> kept). Only what the
# canonical mapping consumes, so the compact export stays small and legible.
_NODE_PROPS = {
    "FILE": ["NAME"],
    "METHOD": ["FULL_NAME", "NAME", "IS_EXTERNAL", "FILENAME", "LINE_NUMBER"],
    "CALL": ["METHOD_FULL_NAME", "DISPATCH_TYPE", "NAME", "CODE", "LINE_NUMBER", "COLUMN_NUMBER"],
    "IMPORT": ["IMPORTED_AS", "IMPORTED_ENTITY", "CODE", "LINE_NUMBER"],
    "METHOD_PARAMETER_IN": ["NAME", "INDEX", "LINE_NUMBER", "CODE"],
    "METHOD_RETURN": ["LINE_NUMBER", "CODE"],
}
_EMPTY_PATHS = frozenset({"", "<empty>", "N/A", "<unknown>"})


# ─────────────────────────────── 2. project_graphson ────────────────────────────────
def _unwrap(x):
    """Strip TinkerPop GraphSON type tags: {"@type":..,"@value":v} -> v, recursively,
    and map g:List/g:Set values to plain Python lists."""
    if isinstance(x, dict) and "@value" in x:
        return _unwrap(x["@value"])
    if isinstance(x, list):
        return [_unwrap(i) for i in x]
    return x


def _prop(vertex: dict, key: str, default=None):
    """One value for a GraphSON vertex property. A property is a `g:VertexProperty`
    dict {"@type":"g:VertexProperty","@value": g:List[..], "id":..} (or a list of them
    for multi-cardinality); unwrap the type tags and flatten to a scalar (or a list if
    truly multi-valued)."""
    entry = vertex.get("properties", {}).get(key)
    if entry is None:
        return default
    entries = entry if isinstance(entry, list) else [entry]
    vals: list = []
    for e in entries:
        v = _unwrap(e)                      # g:VertexProperty -> g:List -> [scalar, ...]
        vals.extend(v) if isinstance(v, list) else vals.append(v)
    if not vals:
        return default
    return vals[0] if len(vals) == 1 else vals


def _deepint(x):
    """Pull a plain int out of a (possibly nested) GraphSON g:Int32 wrapper; else None."""
    while isinstance(x, dict) and "@value" in x:
        x = x["@value"]
    return x if isinstance(x, int) else None


def _is_real_call(label: str, method_full_name) -> bool:
    """A *real* call is a CALL whose METHOD_FULL_NAME is not a Joern <operator>.* synthetic
    (assignment / addition / fieldAccess / arrayInitializer …). Only real calls are taint
    sources/sinks; operator calls are transparent pass-through hops in the flow collapse."""
    return label == "CALL" and not str(method_full_name or "").startswith("<operator>")


def collapse_flows(inner_graph: dict) -> list:
    """Collapse Joern's REACHING_DEF data-dependence graph onto real-call -> real-call
    FLOWS_TO edges, each carrying the argument index at which the flow enters the target and
    its provenance (spec 2026-07-06 §4 + §11; verified against real javasrc output). Transparent
    nodes (IDENTIFIER, LITERAL, <operator>.* calls) are walked through; a flow is recorded when
    it reaches a node whose enclosing real-call ancestor (via ARGUMENT edges) is a real call
    other than the source.

    INTERPROCEDURAL STITCH (§11): the raw DDG stops at a call boundary, so when a flow reaches
    argument index i of a real call C that resolves (CALL->METHOD) to a first-party callee M
    present with parameters, the walk CONTINUES from M's METHOD_PARAMETER_IN at index i. Any flow
    whose path crossed >=1 such boundary is `inferred`; a wholly intraprocedural flow is `proven`
    (Doc 2 §2.5 analogue). Returns envelope edges keyed by Joern node id:
    [{label:'FLOWS_TO', out, in, arg_index, provenance}]. Pure over the raw {vertices, edges}."""
    verts = {_unwrap(v["id"]): v for v in inner_graph.get("vertices", [])}
    rd: dict = {}                 # REACHING_DEF adjacency (data flows out -> in)
    arg_parent: dict = {}         # arg node -> its parent call node
    arg_index: dict = {}          # arg node -> its ARGUMENT_INDEX under that parent
    arg_children: dict = {}       # parent call node -> {ARGUMENT_INDEX -> child node} (base-operand lookup)
    callee: dict = {}             # call node -> resolved callee METHOD node (CALL->METHOD edge)
    mparams: dict = {}            # METHOD node -> {param index -> METHOD_PARAMETER_IN node}
    param_annotations: dict = {}  # METHOD_PARAMETER_IN node -> {annotation FULL_NAME/NAME strings}
    for e in inner_graph.get("edges", []):
        lbl = e["label"]
        if lbl == "REACHING_DEF":
            rd.setdefault(_unwrap(e["outV"]), []).append(_unwrap(e["inV"]))
        elif lbl == "ARGUMENT":
            ch = _unwrap(e["inV"])
            parent = _unwrap(e["outV"])
            arg_parent[ch] = parent
            if ch in verts:
                idx = _deepint(_prop(verts[ch], "ARGUMENT_INDEX"))
                arg_index[ch] = idx
                arg_children.setdefault(parent, {})[idx] = ch
        elif lbl == "CALL":
            o, i = _unwrap(e["outV"]), _unwrap(e["inV"])
            if verts.get(o, {}).get("label") == "CALL" and verts.get(i, {}).get("label") == "METHOD":
                callee[o] = i
        elif lbl == "AST":
            o, i = _unwrap(e["outV"]), _unwrap(e["inV"])
            olbl = verts.get(o, {}).get("label")
            ilbl = verts.get(i, {}).get("label")
            if olbl == "METHOD" and ilbl == "METHOD_PARAMETER_IN":
                mparams.setdefault(o, {})[_deepint(_prop(verts[i], "INDEX"))] = i
            elif olbl == "METHOD_PARAMETER_IN" and ilbl == "ANNOTATION":
                # A parameter's annotation (spec 2026-07-07 §3): record its FULL_NAME and short NAME
                # so the param-source seed below can test membership against the source-annotation
                # catalog. Both keys are kept because a frontend may leave the FQN short.
                names = param_annotations.setdefault(o, set())
                for key in (_prop(verts[i], "FULL_NAME"), _prop(verts[i], "NAME")):
                    if isinstance(key, str) and key:
                        names.add(key)

    def enclosing_real_arg(n):
        """Climb ARGUMENT parents from n until the parent is a real call; return
        (real_call_id, arg_index of the child directly under it) or (None, None)."""
        cur = n
        while cur in arg_parent:
            pa = arg_parent[cur]
            pv = verts.get(pa)
            if pv is not None and _is_real_call(pv["label"], _prop(pv, "METHOD_FULL_NAME")):
                return pa, arg_index.get(cur)
            cur = pa
        return None, None

    def stitch_target(call_node, idx):
        """The callee parameter node a flow into arg `idx` of `call_node` continues to, or None
        (unresolved / not first-party / no such parameter)."""
        m = callee.get(call_node)
        return mparams.get(m, {}).get(idx) if m is not None else None

    real_calls = [vid for vid, v in verts.items()
                  if _is_real_call(v["label"], _prop(v, "METHOD_FULL_NAME"))]
    # (src, dst, arg_index) -> crossed_boundary bool (a proven path beats an inferred one).
    best: dict = {}
    for s in real_calls:
        seen = {(s, False)}
        stack = [(m, False) for m in rd.get(s, [])]
        while stack:
            n, crossed = stack.pop()
            if (n, crossed) in seen:
                continue
            seen.add((n, crossed))
            rc, idx = enclosing_real_arg(n)
            if rc is not None and rc != s:
                key = (s, rc, idx)
                best[key] = best.get(key, True) and crossed   # proven (False) wins over inferred
                tgt = stitch_target(rc, idx)                  # continue across the boundary
                if tgt is not None:
                    stack.append((tgt, True))
                continue
            for m in rd.get(n, []):
                if (m, crossed) not in seen:
                    stack.append((m, crossed))

    # ── Param-source seeds (spec 2026-07-07) ──────────────────────────────────────────────────
    # A handler parameter carrying a catalogued SOURCE annotation (@RequestParam …) is a taint
    # source, but a parameter is not a CALL and FLOWS_TO is CpgCall->CpgCall (schema-locked). So a
    # reached sink is marked by a SELF-FLOW (rc -> rc at the entered arg): a FLOWS_TO whose src==dst
    # means "this call's argument is tainted by a source parameter" — the source is ANCHORED ON the
    # sink CALL (spec §5), and the driver reads such a self-flow's node as a taint source. It runs
    # the SAME REACHING_DEF collapse + interproc stitch as a call-source; only the seed differs.
    # Provenance is always `inferred` (an annotation-convention source, not a proven DDG endpoint).
    # Membership is a deterministic frozenset test over inert catalog data — the Wall holds.
    from dispatch.catalog_data.param_sources import (  # late: keep the adapter cycle-free
        SOURCE_ANNOTATIONS, SOURCE_ANNOTATION_NAMES, REQUEST_PARAM_NAMES)
    _annot_match = SOURCE_ANNOTATIONS | SOURCE_ANNOTATION_NAMES
    source_params = [p for p, names in param_annotations.items() if names & _annot_match]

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

    param_flows: set = set()      # (reached real call, entered arg index) — one self-flow each
    for p in source_params + request_source_fas:
        pseen: set = set()
        stack = [(m, False) for m in rd.get(p, [])]
        while stack:
            n, crossed = stack.pop()
            if (n, crossed) in pseen:
                continue
            pseen.add((n, crossed))
            rc, idx = enclosing_real_arg(n)
            if rc is not None:
                param_flows.add((rc, idx))
                tgt = stitch_target(rc, idx)          # continue across the callee boundary (§11)
                if tgt is not None:
                    stack.append((tgt, True))
                continue
            for m in rd.get(n, []):
                if (m, crossed) not in pseen:
                    stack.append((m, crossed))

    flows = [{"label": "FLOWS_TO", "out": a, "in": b, "arg_index": i,
              "provenance": "inferred" if crossed else "proven"}
             for (a, b, i), crossed in best.items()]
    flows += [{"label": "FLOWS_TO", "out": rc, "in": rc, "arg_index": idx,
               "provenance": "inferred"}
              for (rc, idx) in param_flows]
    return flows


def project_graphson(graphson: dict) -> dict:
    """Reduce a raw Joern GraphSON graph to the compact, stable adapter-input envelope
    {"nodes": [{label,id,props{}}], "edges": [{label,out,in,out_label,in_label}]},
    keeping only the labels this adapter normalizes. This is the deterministic seam
    between 'whatever Joern emitted' and 'what we normalize' — the same envelope a
    captured fixture carries, so the normalizer is provable with no JVM.

    Also synthesizes the Tier-2 FLOWS_TO taint edges by collapsing the raw REACHING_DEF DDG
    (spec 2026-07-06 §4) onto real-call -> real-call pairs before the raw identifier/operator
    nodes are dropped."""
    g = graphson["@value"] if "@type" in graphson else graphson
    nodes = []
    for v in g.get("vertices", []):
        label = v["label"]
        if label not in _MAPPED_NODE_LABELS:
            continue
        props = {k: _prop(v, k) for k in _NODE_PROPS[label]}
        nodes.append({"label": label, "id": _unwrap(v["id"]), "props": props})
    edges = []
    for e in g.get("edges", []):
        label = e["label"]
        want = _MAPPED_EDGES.get(label)
        if want is None or (e.get("outVLabel"), e.get("inVLabel")) != want:
            continue
        edges.append({
            "label": label,
            "out": _unwrap(e["outV"]), "in": _unwrap(e["inV"]),
            "out_label": e.get("outVLabel"), "in_label": e.get("inVLabel"),
        })
    edges.extend(collapse_flows(g))       # Tier-2 FLOWS_TO taint edges (CpgCall->CpgCall)
    return {"nodes": nodes, "edges": edges}


# ─────────────────────────────── 3. JoernCpgAdapter ─────────────────────────────────
def _clean(value):
    """Map Joern's placeholder strings (<empty>, N/A, …) and non-scalars to None, so
    optional fields are omitted rather than carrying a sentinel."""
    if value is None or not isinstance(value, str):
        return None
    return None if value in _EMPTY_PATHS else value


class JoernCpgAdapter(Collector):
    """Normalize a Joern CPG export (compact envelope from `project_graphson`) to the
    canonical schema. A `Collector` subclass: every fact goes through emit_node /
    emit_edge, which validate against schema.json before the record joins the batch.

    Language-aware (INTERFACES I3): the adapter is constructed WITH the source language
    of the export it normalizes, and stamps it onto the CpgModule nodes it emits. Every
    Joern frontend (pysrc2cpg / gosrc2cpg / javasrc2cpg / …) shares one CPG vocabulary,
    so this single normalizer serves every language — but the module facts must carry
    which language they came from (a Go `os/exec` import is not a Python `os` import).
    The relabel logic is otherwise identical across languages; `language` defaults to
    'python' so the original Python spine caller is byte-for-byte unchanged."""

    def __init__(self, scan_id: str, commit_sha: str, service_id: str | None = None,
                 *, language: str = "python") -> None:
        super().__init__(scan_id, commit_sha, service_id)
        self.language = language

    def normalize(self, export: dict, entry_funcs: list[str]) -> dict:
        nodes = export["nodes"]
        edges = export["edges"]

        # id -> canonical identity, so Joern edges can be translated to canonical edges.
        id_to_method_fullname: dict[int, str] = {}
        id_to_call_uid: dict[int, str] = {}
        id_to_file_uid: dict[int, str] = {}
        id_to_dispatch: dict[int, str] = {}
        method_by_name: dict[str, list[str]] = {}   # short NAME -> [full_name] (entry binding)

        # ---- FILE -> CpgFile ----
        for n in (n for n in nodes if n["label"] == "FILE"):
            path = _clean(n["props"].get("NAME"))
            if path is None:                       # synthetic N/A file — not a source file
                continue
            uid = synthesize_uid(self.scan_id, "FILE", path, 0, 0, path)
            self.emit_node("CpgFile", {
                "uid": uid, "cpg_type": "FILE", "file_path": path, "provenance": "proven"})
            id_to_file_uid[n["id"]] = uid

        # ---- METHOD -> CpgMethod ----
        for n in (n for n in nodes if n["label"] == "METHOD"):
            full = n["props"].get("FULL_NAME")
            if full is None:
                continue
            name = n["props"].get("NAME") or full.rsplit(".", 1)[-1]
            props = {
                "full_name": full, "name": name, "cpg_type": "METHOD",
                "is_external": bool(n["props"].get("IS_EXTERNAL")),
                "provenance": "proven"}
            fp = _clean(n["props"].get("FILENAME"))
            if fp is not None:
                props["file_path"] = fp
            line = n["props"].get("LINE_NUMBER")
            if isinstance(line, int):
                props["line"] = line
            self.emit_node("CpgMethod", props)
            id_to_method_fullname[n["id"]] = full
            method_by_name.setdefault(name, []).append(full)

        # ---- IMPORT -> CpgModule (the importable module as seen in code) ----
        for n in (n for n in nodes if n["label"] == "IMPORT"):
            import_name = _clean(n["props"].get("IMPORTED_AS")) or _clean(n["props"].get("IMPORTED_ENTITY"))
            if import_name is None:
                continue
            # CpgModule provenance is 'declared' — the module is asserted by the import
            # statement in the code (consistent with the ast adapter; NOT a Doc 2 §2.5
            # fixed rule — an explicit CpgModule-provenance rule is still owed, see the
            # note carried from the ast adapter / P3 review).
            # `language` is the source language this adapter was constructed for (Doc 21
            # broad-first / INTERFACES I3): threaded through, NEVER a hardcoded 'python'.
            self.emit_node("CpgModule", {
                "import_name": import_name, "cpg_type": "IMPORT",
                "language": self.language, "provenance": "declared"})

        # ---- CALL -> CpgCall ----
        for n in (n for n in nodes if n["label"] == "CALL"):
            props_in = n["props"]
            code = props_in.get("CODE") or props_in.get("NAME") or ""
            fp = _clean(props_in.get("FILENAME")) or "<unknown>"
            line = props_in.get("LINE_NUMBER") if isinstance(props_in.get("LINE_NUMBER"), int) else 0
            col = props_in.get("COLUMN_NUMBER") if isinstance(props_in.get("COLUMN_NUMBER"), int) else 0
            dispatch = props_in.get("DISPATCH_TYPE") or "DYNAMIC_DISPATCH"
            uid = synthesize_uid(self.scan_id, "CALL", fp, line, col, code)
            emit = {
                "uid": uid, "cpg_type": "CALL",
                "method_full_name": props_in.get("METHOD_FULL_NAME") or "<unknownFullName>",
                "dispatch": dispatch,
                "provenance": dispatch_to_provenance(dispatch),
                "line": line, "column": col, "code": code}
            self.emit_node("CpgCall", emit)
            id_to_call_uid[n["id"]] = uid
            id_to_dispatch[n["id"]] = dispatch

        # ---- METHOD_PARAMETER_IN -> CpgParameter ----
        for n in (n for n in nodes if n["label"] == "METHOD_PARAMETER_IN"):
            name = n["props"].get("NAME")
            if name is None:
                continue
            line = n["props"].get("LINE_NUMBER") if isinstance(n["props"].get("LINE_NUMBER"), int) else 0
            uid = synthesize_uid(self.scan_id, "METHOD_PARAMETER_IN", "<param>", line, 0, name)
            p = {"uid": uid, "cpg_type": "METHOD_PARAMETER_IN", "name": name, "provenance": "proven"}
            idx = n["props"].get("INDEX")
            if isinstance(idx, int):
                p["index"] = idx
            self.emit_node("CpgParameter", p)

        # ---- METHOD_RETURN -> CpgReturn ----
        for n in (n for n in nodes if n["label"] == "METHOD_RETURN"):
            line = n["props"].get("LINE_NUMBER") if isinstance(n["props"].get("LINE_NUMBER"), int) else 0
            uid = synthesize_uid(self.scan_id, "METHOD_RETURN", "<return>", line, 0, str(n["id"]))
            self.emit_node("CpgReturn", {"uid": uid, "cpg_type": "METHOD_RETURN", "provenance": "proven"})

        # ---- edges ----
        for e in edges:
            if e["label"] == "CONTAINS":                       # METHOD -CONTAINS-> CALL
                m = id_to_method_fullname.get(e["out"])
                c = id_to_call_uid.get(e["in"])
                if m is not None and c is not None:
                    self.emit_edge("CONTAINS_CALL", "CpgMethod", {"full_name": m},
                                   "CpgCall", {"uid": c}, {"provenance": "proven"})
            elif e["label"] == "CALL":                         # CALL -CALL-> METHOD (resolved callee)
                c = id_to_call_uid.get(e["out"])
                m = id_to_method_fullname.get(e["in"])
                if c is not None and m is not None:
                    # Forward-compat (Doc 18 seam A): RESOLVES_TO is the property-bearing
                    # edge a v4 runtime trace must satisfy. v2 emits only provenance,
                    # driven by the CALL's dispatch (Doc 2 §2.5), condition unset.
                    dispatch = id_to_dispatch.get(e["out"], "DYNAMIC_DISPATCH")
                    self.emit_edge("RESOLVES_TO", "CpgCall", {"uid": c},
                                   "CpgMethod", {"full_name": m},
                                   {"provenance": dispatch_to_provenance(dispatch)})
            elif e["label"] == "SOURCE_FILE":                  # METHOD -SOURCE_FILE-> FILE
                m = id_to_method_fullname.get(e["out"])
                f = id_to_file_uid.get(e["in"])
                if m is not None and f is not None:
                    self.emit_edge("DEFINED_IN", "CpgMethod", {"full_name": m},
                                   "CpgFile", {"uid": f}, {"provenance": "proven"})
            elif e["label"] == "FLOWS_TO":                     # CpgCall -FLOWS_TO-> CpgCall (taint)
                # Tier-2 taint (spec 2026-07-06 §4/§11): a CALL->CALL collapse of REACHING_DEF.
                # provenance is decided by the collapse (Doc 2 §2.5 analogue): 'proven' for a wholly
                # intraprocedural DDG projection, 'inferred' for a cross-method stitched flow.
                src = id_to_call_uid.get(e["out"])
                dst = id_to_call_uid.get(e["in"])
                if src is not None and dst is not None:
                    prov = e.get("provenance") if e.get("provenance") in ("proven", "inferred") else "proven"
                    props = {"provenance": prov}
                    if isinstance(e.get("arg_index"), int):
                        props["arg_index"] = e["arg_index"]
                    self.emit_edge("FLOWS_TO", "CpgCall", {"uid": src},
                                   "CpgCall", {"uid": dst}, props)

        # ---- EntryPoints (declared) + ENTERS_AT ----
        for ep in entry_funcs:
            candidates = method_by_name.get(ep)
            if not candidates:                                 # entry function not found in CPG
                continue
            full = candidates[0]
            uid = synthesize_uid(self.scan_id, "ENTRYPOINT", full, 0, 0, ep)
            self.emit_node("EntryPoint", {
                "uid": uid, "kind": "http", "method_full_name": full,
                "exposure": "exposed", "provenance": "declared"})
            self.emit_edge("ENTERS_AT", "EntryPoint", {"uid": uid},
                           "CpgMethod", {"full_name": full}, {"provenance": "declared"})

        return self.batch()


# ─────────────────────────────── 1. drive_joern (I/O) ───────────────────────────────
def _joern_home() -> Path:
    """Locate the Joern CLI distribution. JOERN_HOME wins; else ~/joern/joern-cli."""
    env = os.environ.get("JOERN_HOME")
    if env:
        return Path(env)
    return Path.home() / "joern" / "joern-cli"


def _ensure_greadlink(env: dict) -> dict:
    """Joern's frontend wrappers call `greadlink -f` (GNU coreutils). macOS ships
    BSD `readlink` (which supports -f on modern macOS) but not `greadlink`. If greadlink
    is missing, prepend a tiny shim dir that maps greadlink -> readlink, so drive_joern
    works on a stock Mac without `brew install coreutils`. No-op where greadlink exists
    (Linux, or macOS with coreutils)."""
    if shutil.which("greadlink", path=env.get("PATH")):
        return env
    shim_dir = Path(tempfile.gettempdir()) / "sentry_joern_shim"
    shim_dir.mkdir(exist_ok=True)
    shim = shim_dir / "greadlink"
    if not shim.exists():
        shim.write_text('#!/bin/sh\nexec readlink "$@"\n')
        shim.chmod(shim.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
    env = dict(env)
    env["PATH"] = f"{shim_dir}:{env.get('PATH', '')}"
    return env


def drive_joern(src_path: str | Path, language: str = "pythonsrc", workdir: str | Path | None = None) -> dict:
    """Drive Joern end-to-end and return the compact export envelope for `src_path`:
    joern-parse (build the CPG with default overlays = call resolution + dispatch) ->
    joern-export --format=graphson -> project_graphson. Raises RuntimeError with the
    frontend's stderr on failure — it degrades HONESTLY (never a silent empty graph).
    JVM-dependent; the pure normalizer above does not need it."""
    jc = _joern_home()
    parse = jc / "bin" / "joern-parse"
    export = jc / "bin" / "joern-export"
    if not parse.exists() or not export.exists():
        raise RuntimeError(f"Joern CLI not found under {jc} (set JOERN_HOME); cannot drive Joern")

    src_path = Path(src_path).resolve()
    tmp = Path(workdir) if workdir else Path(tempfile.mkdtemp(prefix="sentry_joern_"))
    cpg_bin = tmp / "cpg.bin"
    export_dir = tmp / "export"
    if export_dir.exists():
        shutil.rmtree(export_dir)

    env = _ensure_greadlink(dict(os.environ))
    env.setdefault("JAVA_HOME", os.environ.get("JAVA_HOME", ""))
    jvm = ["-J-XX:+UseG1GC", f"-Dlog4j.configurationFile={jc / 'conf' / 'log4j2.xml'}"]

    r = subprocess.run(
        [str(parse), *jvm, str(src_path), "--language", language, "--output", str(cpg_bin)],
        capture_output=True, text=True, env=env)
    if r.returncode != 0 or not cpg_bin.exists():
        raise RuntimeError(f"joern-parse failed (rc={r.returncode}):\n{r.stdout}\n{r.stderr}")

    r = subprocess.run(
        [str(export), "-J-XX:+UseG1GC", "--repr=all", "--format=graphson",
         "--out", str(export_dir), str(cpg_bin)],
        capture_output=True, text=True, env=env)
    export_json = export_dir / "export.json"
    if r.returncode != 0 or not export_json.exists():
        raise RuntimeError(f"joern-export failed (rc={r.returncode}):\n{r.stdout}\n{r.stderr}")

    return project_graphson(json.loads(export_json.read_text()))
