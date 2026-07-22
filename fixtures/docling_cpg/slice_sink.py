#!/usr/bin/env python3
"""Slice a pruned Joern GraphSON to the neighborhood of dangerous-sink CALLs, preserving raw
GraphSON shape. Keeps: each sink CALL, its containing METHOD, that method's other CALLs, one
hop of CALLER methods (so reachability-from-an-entry survives), and the FILE — dropping the
rest of a big module. Result is ~KB (pyyaml_gold scale) yet is REAL captured code.

GENERIC: the sink seed below is ordinary dangerous-callee knowledge (the same class the sink
catalog encodes), NOT per-repo/per-file logic — it lives in capture tooling (fixtures/), never
in dispatch/ or verdict/, so the no-per-repo-hand-code gate is untouched. The Loader-arg
discriminator rides in each kept CALL's CODE, so FullLoader (fire) vs SafeLoader (silent) is
preserved by the SAME slice for both tags. Usage: slice_sink.py <pruned.json> <out.json> [hops]
"""
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(_ROOT), str(_ROOT / "collectors")]
from joern_adapter import _prop, _unwrap  # noqa: E402  (read raw graphson props/ids)

SINK_TOKENS = ("yaml.load", "yaml.unsafe_load", "pickle.load", "pickle.loads", "marshal.load",
               "eval(", "exec(", "os.system", "subprocess.", "__import__")


def _graph(raw):
    return raw["@value"] if "@type" in raw else raw


def slice_sink(raw: dict, hops: int = 1) -> dict:
    g = _graph(raw)
    verts, edges = g.get("vertices", []), g.get("edges", [])
    contains, call_of, source_file = {}, {}, {}          # method->calls, call->callee, method->file
    for e in edges:
        lbl, o, i = e["label"], _unwrap(e["outV"]), _unwrap(e["inV"])
        ends = (e.get("outVLabel"), e.get("inVLabel"))
        if lbl == "CONTAINS" and ends == ("METHOD", "CALL"):
            contains.setdefault(o, set()).add(i)
        elif lbl == "CALL" and ends == ("CALL", "METHOD"):
            call_of[o] = i
        elif lbl == "SOURCE_FILE" and ends == ("METHOD", "FILE"):
            source_file[o] = i
    call_container = {c: m for m, cs in contains.items() for c in cs}   # reverse of CONTAINS
    seed_calls = {_unwrap(v["id"]) for v in verts if v.get("label") == "CALL"
                  and any(tok in (_prop(v, "CODE") or "") for tok in SINK_TOKENS)}
    keep_methods = {call_container[c] for c in seed_calls if c in call_container}
    callee_callers = {}                                                 # callee_method -> {(caller_method, bridge_call)}
    for c, callee in call_of.items():
        caller = call_container.get(c)
        if caller is not None:
            callee_callers.setdefault(callee, set()).add((caller, c))
    frontier, bridge_calls = set(keep_methods), set()
    for _ in range(hops):
        nxt = set()
        for m in frontier:
            for caller, c in callee_callers.get(m, ()):
                bridge_calls.add(c)
                if caller not in keep_methods:
                    nxt.add(caller)
        keep_methods |= nxt
        frontier = nxt
    keep_calls = set(seed_calls) | set(bridge_calls)
    for m in keep_methods:
        keep_calls |= contains.get(m, set())
    keep_files = {source_file[m] for m in keep_methods if m in source_file}
    keep = keep_methods | keep_calls | keep_files
    kv = [v for v in verts if _unwrap(v["id"]) in keep]
    ke = [e for e in edges if _unwrap(e["outV"]) in keep and _unwrap(e["inV"]) in keep]
    inner = {"vertices": kv, "edges": ke}
    return {"@type": raw["@type"], "@value": inner} if "@type" in raw else inner


if __name__ == "__main__":
    raw = json.loads(Path(sys.argv[1]).read_text())
    hops = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    out = slice_sink(raw, hops)
    Path(sys.argv[2]).write_text(json.dumps(out))
    g = _graph(out)
    print(f"sliced -> {len(g['vertices'])} vertices, {len(g['edges'])} edges")
