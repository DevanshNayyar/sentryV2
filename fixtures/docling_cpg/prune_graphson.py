#!/usr/bin/env python3
"""Prune a raw Joern GraphSON export to ONLY the node/edge labels the CPG adapter maps
(collectors/joern_adapter.py _MAPPED_NODE_LABELS / _MAPPED_EDGES), preserving raw GraphSON
shape so project_graphson consumes it unchanged.

Why: `joern-export --repr=all` of a real module is ~200 MB (it dumps AST+CFG+PDG+dominators).
The adapter projects away all but a handful of labels, so pruning to those keeps the REAL CPG
of the yaml.load sink + its reachability (CONTAINS/CALL edges) + the Loader-arg discriminator
(CALL.CODE) while shrinking the fixture ~100x. GENERIC: it uses the adapter's own mapped-label
sets — no per-repo, per-file, or per-sink logic. Usage: prune_graphson.py <raw.json> <out.json>
"""
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(_ROOT), str(_ROOT / "collectors")]  # repo root + collectors/ (sibling imports)
from joern_adapter import (  # noqa: E402
    _MAPPED_EDGES, _MAPPED_NODE_LABELS, _PARAMSRC_NODE_LABELS, _TAINT_EDGE_LABELS,
    _TAINT_NODE_LABELS)


def prune(raw: dict) -> dict:
    g = raw["@value"] if "@type" in raw else raw
    # Keep the canonical-mapped nodes PLUS the Tier-2 taint sub-graph nodes (IDENTIFIER/LITERAL)
    # the FLOWS_TO collapse walks through (spec 2026-07-06 §4) PLUS the ANNOTATION nodes the
    # param-source seed reads off an annotated handler parameter (spec 2026-07-07 §3).
    keep_nodes = _MAPPED_NODE_LABELS | _TAINT_NODE_LABELS | _PARAMSRC_NODE_LABELS
    verts = [v for v in g.get("vertices", []) if v.get("label") in keep_nodes]
    kept_ids = {v["id"]["@value"] if isinstance(v.get("id"), dict) and "@value" in v["id"]
                else v.get("id") for v in verts}

    def _endpoint(e, key):
        val = e.get(key)
        return val["@value"] if isinstance(val, dict) and "@value" in val else val

    edges = []
    for e in g.get("edges", []):
        label = e.get("label")
        if _MAPPED_EDGES.get(label) == (e.get("outVLabel"), e.get("inVLabel")):
            edges.append(e)
        elif label in _TAINT_EDGE_LABELS and \
                _endpoint(e, "outV") in kept_ids and _endpoint(e, "inV") in kept_ids:
            # REACHING_DEF / ARGUMENT edges whose endpoints both survive — the DDG the collapse needs.
            edges.append(e)
        elif label == "AST" and (e.get("outVLabel"), e.get("inVLabel")) == ("METHOD", "METHOD_PARAMETER_IN"):
            # The callee-parameter linkage the interprocedural stitch needs (spec §11): keep only
            # AST edges from a METHOD to its METHOD_PARAMETER_IN (not the whole AST — stays small).
            edges.append(e)
        elif label == "AST" and (e.get("outVLabel"), e.get("inVLabel")) == ("METHOD_PARAMETER_IN", "ANNOTATION"):
            # The param->annotation linkage the param-source seed needs (spec 2026-07-07 §3): keep
            # only AST edges from a METHOD_PARAMETER_IN to its ANNOTATION child (stays small).
            edges.append(e)
    inner = {"vertices": verts, "edges": edges}
    return {"@type": raw["@type"], "@value": inner} if "@type" in raw else inner


if __name__ == "__main__":
    raw = json.loads(Path(sys.argv[1]).read_text())
    out = prune(raw)
    Path(sys.argv[2]).write_text(json.dumps(out))
    g = out["@value"] if "@type" in out else out
    print(f"pruned -> {len(g['vertices'])} vertices, {len(g['edges'])} edges")
