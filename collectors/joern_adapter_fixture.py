"""
Doc 8 / Doc 21 — BOTH-POLARITY proof for the Joern-backed CPG adapter (JVM-free).

CLAUDE.md §1.4 demands both polarities: a known-bad that must FIRE and a known-safe
that must stay SILENT. This driver carries the REAL, captured Joern CPG exports for the
gold PyYAML fixtures (fixtures/pyyaml_gold/{vulnerable,patched}_target.py), produced by
`joern-parse` + `joern-export --format=graphson` and reduced by joern_adapter.project_graphson.
Because the compact export is captured, this proof runs ANYWHERE with no JVM — it exercises
the load-bearing part (the deterministic Joern->canonical normalize), which is what a
regression could silently break. The end-to-end drive_joern(...) path is proven separately
against a live Joern in the unit build log.

Reachability here is the in-memory shadow of the production verdict query (the same walk
tests/test_collectors.py::_reaches_sink performs over emitted edges):

    EntryPoint -ENTERS_AT-> CpgMethod -CONTAINS_CALL-> CpgCall -RESOLVES_TO-> CpgMethod ...

SINK: a reached CpgMethod whose short name is exactly `load` resolved in module `yaml`
(Joern full_name e.g. `yaml.py:<module>.load`). The ONLY difference between the two
captured graphs is that hop: vulnerable resolves yaml.load (FIRE); patched resolves
yaml.safe_load, whose short name is `safe_load` != `load`, so no path reaches the sink
(SILENT). One side alone proves nothing — a walk that always fires would pass the FIRE
case; the SILENT case is what proves the normalizer preserves the discriminating hop.

Run:  python3 collectors/joern_adapter_fixture.py   (exit 0 iff both polarities correct)
"""
from __future__ import annotations

import json
import sys

from joern_adapter import JoernCpgAdapter

# Real captured Joern (pysrc2cpg) exports, projected to the compact adapter-input
# envelope. NOT hand-authored — these are what project_graphson emits for the two gold
# fixtures. Kept sorted+minified so a diff shows real CPG changes, not formatting.

_VULNERABLE_EXPORT = json.loads(
    r"""{"edges":[{"in":107374182405,"in_label":"METHOD","label":"CALL","out":30064771073,"out_label":"CALL"},{"in":107374182402,"in_label":"METHOD","label":"CALL","out":30064771074,"out_label":"CALL"},{"in":107374182405,"in_label":"METHOD","label":"CALL","out":30064771075,"out_label":"CALL"},{"in":107374182403,"in_label":"METHOD","label":"CALL","out":30064771076,"out_label":"CALL"},{"in":107374182405,"in_label":"METHOD","label":"CALL","out":30064771077,"out_label":"CALL"},{"in":107374182404,"in_label":"METHOD","label":"CALL","out":30064771078,"out_label":"CALL"},{"in":107374182405,"in_label":"METHOD","label":"CALL","out":30064771080,"out_label":"CALL"},{"in":107374182404,"in_label":"METHOD","label":"CALL","out":30064771081,"out_label":"CALL"},{"in":107374182406,"in_label":"METHOD","label":"CALL","out":30064771082,"out_label":"CALL"},{"in":107374182405,"in_label":"METHOD","label":"CALL","out":30064771083,"out_label":"CALL"},{"in":30064771073,"in_label":"CALL","label":"CONTAINS","out":107374182400,"out_label":"METHOD"},{"in":30064771075,"in_label":"CALL","label":"CONTAINS","out":107374182400,"out_label":"METHOD"},{"in":30064771077,"in_label":"CALL","label":"CONTAINS","out":107374182400,"out_label":"METHOD"},{"in":30064771083,"in_label":"CALL","label":"CONTAINS","out":107374182400,"out_label":"METHOD"},{"in":30064771072,"in_label":"CALL","label":"CONTAINS","out":107374182400,"out_label":"METHOD"},{"in":60129542144,"in_label":"FILE","label":"SOURCE_FILE","out":107374182400,"out_label":"METHOD"},{"in":30064771074,"in_label":"CALL","label":"CONTAINS","out":107374182401,"out_label":"METHOD"},{"in":60129542144,"in_label":"FILE","label":"SOURCE_FILE","out":107374182401,"out_label":"METHOD"},{"in":30064771076,"in_label":"CALL","label":"CONTAINS","out":107374182402,"out_label":"METHOD"},{"in":60129542144,"in_label":"FILE","label":"SOURCE_FILE","out":107374182402,"out_label":"METHOD"},{"in":30064771080,"in_label":"CALL","label":"CONTAINS","out":107374182403,"out_label":"METHOD"},{"in":30064771079,"in_label":"CALL","label":"CONTAINS","out":107374182403,"out_label":"METHOD"},{"in":30064771082,"in_label":"CALL","label":"CONTAINS","out":107374182403,"out_label":"METHOD"},{"in":30064771078,"in_label":"CALL","label":"CONTAINS","out":107374182403,"out_label":"METHOD"},{"in":30064771081,"in_label":"CALL","label":"CONTAINS","out":107374182403,"out_label":"METHOD"},{"in":60129542144,"in_label":"FILE","label":"SOURCE_FILE","out":107374182403,"out_label":"METHOD"}],"nodes":[{"id":30064771072,"label":"CALL","props":{"CODE":"import yaml","COLUMN_NUMBER":1,"DISPATCH_TYPE":"DYNAMIC_DISPATCH","LINE_NUMBER":13,"METHOD_FULL_NAME":"<unknownFullName>","NAME":"import"}},{"id":30064771073,"label":"CALL","props":{"CODE":"yaml = import yaml","COLUMN_NUMBER":1,"DISPATCH_TYPE":"STATIC_DISPATCH","LINE_NUMBER":13,"METHOD_FULL_NAME":"<operator>.assignment","NAME":"<operator>.assignment"}},{"id":30064771074,"label":"CALL","props":{"CODE":"load_settings(raw_bytes)","COLUMN_NUMBER":12,"DISPATCH_TYPE":"DYNAMIC_DISPATCH","LINE_NUMBER":18,"METHOD_FULL_NAME":"vulnerable_target.py:<module>.load_settings","NAME":"load_settings"}},{"id":30064771075,"label":"CALL","props":{"CODE":"handle_request = def handle_request(...)","COLUMN_NUMBER":1,"DISPATCH_TYPE":"STATIC_DISPATCH","LINE_NUMBER":16,"METHOD_FULL_NAME":"<operator>.assignment","NAME":"<operator>.assignment"}},{"id":30064771076,"label":"CALL","props":{"CODE":"parse_config(raw_bytes)","COLUMN_NUMBER":12,"DISPATCH_TYPE":"DYNAMIC_DISPATCH","LINE_NUMBER":22,"METHOD_FULL_NAME":"vulnerable_target.py:<module>.parse_config","NAME":"parse_config"}},{"id":30064771077,"label":"CALL","props":{"CODE":"load_settings = def load_settings(...)","COLUMN_NUMBER":1,"DISPATCH_TYPE":"STATIC_DISPATCH","LINE_NUMBER":21,"METHOD_FULL_NAME":"<operator>.assignment","NAME":"<operator>.assignment"}},{"id":30064771078,"label":"CALL","props":{"CODE":"raw_bytes.decode","COLUMN_NUMBER":12,"DISPATCH_TYPE":"STATIC_DISPATCH","LINE_NUMBER":26,"METHOD_FULL_NAME":"<operator>.fieldAccess","NAME":"<operator>.fieldAccess"}},{"id":30064771079,"label":"CALL","props":{"CODE":"raw_bytes.decode(\"utf-8\")","COLUMN_NUMBER":12,"DISPATCH_TYPE":"DYNAMIC_DISPATCH","LINE_NUMBER":26,"METHOD_FULL_NAME":"<unknownFullName>","NAME":"decode"}},{"id":30064771080,"label":"CALL","props":{"CODE":"text = raw_bytes.decode(\"utf-8\")","COLUMN_NUMBER":5,"DISPATCH_TYPE":"STATIC_DISPATCH","LINE_NUMBER":26,"METHOD_FULL_NAME":"<operator>.assignment","NAME":"<operator>.assignment"}},{"id":30064771081,"label":"CALL","props":{"CODE":"yaml.load","COLUMN_NUMBER":12,"DISPATCH_TYPE":"STATIC_DISPATCH","LINE_NUMBER":27,"METHOD_FULL_NAME":"<operator>.fieldAccess","NAME":"<operator>.fieldAccess"}},{"id":30064771082,"label":"CALL","props":{"CODE":"yaml.load(text)","COLUMN_NUMBER":12,"DISPATCH_TYPE":"DYNAMIC_DISPATCH","LINE_NUMBER":27,"METHOD_FULL_NAME":"yaml.py:<module>.load","NAME":"load"}},{"id":30064771083,"label":"CALL","props":{"CODE":"parse_config = def parse_config(...)","COLUMN_NUMBER":1,"DISPATCH_TYPE":"STATIC_DISPATCH","LINE_NUMBER":25,"METHOD_FULL_NAME":"<operator>.assignment","NAME":"<operator>.assignment"}},{"id":60129542144,"label":"FILE","props":{"NAME":"vulnerable_target.py"}},{"id":60129542145,"label":"FILE","props":{"NAME":"N/A"}},{"id":73014444032,"label":"IMPORT","props":{"CODE":"import yaml","IMPORTED_AS":"yaml","IMPORTED_ENTITY":"yaml","LINE_NUMBER":13}},{"id":107374182400,"label":"METHOD","props":{"FILENAME":"vulnerable_target.py","FULL_NAME":"vulnerable_target.py:<module>","IS_EXTERNAL":false,"LINE_NUMBER":1,"NAME":"<module>"}},{"id":107374182401,"label":"METHOD","props":{"FILENAME":"vulnerable_target.py","FULL_NAME":"vulnerable_target.py:<module>.handle_request","IS_EXTERNAL":false,"LINE_NUMBER":16,"NAME":"handle_request"}},{"id":107374182402,"label":"METHOD","props":{"FILENAME":"vulnerable_target.py","FULL_NAME":"vulnerable_target.py:<module>.load_settings","IS_EXTERNAL":false,"LINE_NUMBER":21,"NAME":"load_settings"}},{"id":107374182403,"label":"METHOD","props":{"FILENAME":"vulnerable_target.py","FULL_NAME":"vulnerable_target.py:<module>.parse_config","IS_EXTERNAL":false,"LINE_NUMBER":25,"NAME":"parse_config"}},{"id":107374182404,"label":"METHOD","props":{"FILENAME":"<empty>","FULL_NAME":"<operator>.fieldAccess","IS_EXTERNAL":true,"LINE_NUMBER":null,"NAME":"<operator>.fieldAccess"}},{"id":107374182405,"label":"METHOD","props":{"FILENAME":"<empty>","FULL_NAME":"<operator>.assignment","IS_EXTERNAL":true,"LINE_NUMBER":null,"NAME":"<operator>.assignment"}},{"id":107374182406,"label":"METHOD","props":{"FILENAME":"<empty>","FULL_NAME":"yaml.py:<module>.load","IS_EXTERNAL":true,"LINE_NUMBER":null,"NAME":"load"}},{"id":111669149696,"label":"METHOD_PARAMETER_IN","props":{"CODE":"raw_bytes","INDEX":1,"LINE_NUMBER":16,"NAME":"raw_bytes"}},{"id":111669149697,"label":"METHOD_PARAMETER_IN","props":{"CODE":"raw_bytes","INDEX":1,"LINE_NUMBER":21,"NAME":"raw_bytes"}},{"id":111669149698,"label":"METHOD_PARAMETER_IN","props":{"CODE":"raw_bytes","INDEX":1,"LINE_NUMBER":25,"NAME":"raw_bytes"}},{"id":111669149699,"label":"METHOD_PARAMETER_IN","props":{"CODE":"p1","INDEX":1,"LINE_NUMBER":null,"NAME":"p1"}},{"id":111669149700,"label":"METHOD_PARAMETER_IN","props":{"CODE":"p2","INDEX":2,"LINE_NUMBER":null,"NAME":"p2"}},{"id":111669149701,"label":"METHOD_PARAMETER_IN","props":{"CODE":"p1","INDEX":1,"LINE_NUMBER":null,"NAME":"p1"}},{"id":111669149702,"label":"METHOD_PARAMETER_IN","props":{"CODE":"p2","INDEX":2,"LINE_NUMBER":null,"NAME":"p2"}},{"id":111669149703,"label":"METHOD_PARAMETER_IN","props":{"CODE":"p0","INDEX":1,"LINE_NUMBER":null,"NAME":"p0"}},{"id":111669149704,"label":"METHOD_PARAMETER_IN","props":{"CODE":"p1","INDEX":2,"LINE_NUMBER":null,"NAME":"p1"}},{"id":111669149705,"label":"METHOD_PARAMETER_IN","props":{"CODE":"p2","INDEX":3,"LINE_NUMBER":null,"NAME":"p2"}},{"id":124554051584,"label":"METHOD_RETURN","props":{"CODE":"RET","LINE_NUMBER":1}},{"id":124554051585,"label":"METHOD_RETURN","props":{"CODE":"RET","LINE_NUMBER":16}},{"id":124554051586,"label":"METHOD_RETURN","props":{"CODE":"RET","LINE_NUMBER":21}},{"id":124554051587,"label":"METHOD_RETURN","props":{"CODE":"RET","LINE_NUMBER":25}},{"id":124554051588,"label":"METHOD_RETURN","props":{"CODE":"RET","LINE_NUMBER":null}},{"id":124554051589,"label":"METHOD_RETURN","props":{"CODE":"RET","LINE_NUMBER":null}},{"id":124554051590,"label":"METHOD_RETURN","props":{"CODE":"RET","LINE_NUMBER":null}}]}"""
)

_PATCHED_EXPORT = json.loads(
    r"""{"edges":[{"in":107374182405,"in_label":"METHOD","label":"CALL","out":30064771073,"out_label":"CALL"},{"in":107374182402,"in_label":"METHOD","label":"CALL","out":30064771074,"out_label":"CALL"},{"in":107374182405,"in_label":"METHOD","label":"CALL","out":30064771075,"out_label":"CALL"},{"in":107374182403,"in_label":"METHOD","label":"CALL","out":30064771076,"out_label":"CALL"},{"in":107374182405,"in_label":"METHOD","label":"CALL","out":30064771077,"out_label":"CALL"},{"in":107374182404,"in_label":"METHOD","label":"CALL","out":30064771078,"out_label":"CALL"},{"in":107374182405,"in_label":"METHOD","label":"CALL","out":30064771080,"out_label":"CALL"},{"in":107374182404,"in_label":"METHOD","label":"CALL","out":30064771081,"out_label":"CALL"},{"in":107374182406,"in_label":"METHOD","label":"CALL","out":30064771082,"out_label":"CALL"},{"in":107374182405,"in_label":"METHOD","label":"CALL","out":30064771083,"out_label":"CALL"},{"in":30064771073,"in_label":"CALL","label":"CONTAINS","out":107374182400,"out_label":"METHOD"},{"in":30064771075,"in_label":"CALL","label":"CONTAINS","out":107374182400,"out_label":"METHOD"},{"in":30064771077,"in_label":"CALL","label":"CONTAINS","out":107374182400,"out_label":"METHOD"},{"in":30064771083,"in_label":"CALL","label":"CONTAINS","out":107374182400,"out_label":"METHOD"},{"in":30064771072,"in_label":"CALL","label":"CONTAINS","out":107374182400,"out_label":"METHOD"},{"in":60129542144,"in_label":"FILE","label":"SOURCE_FILE","out":107374182400,"out_label":"METHOD"},{"in":30064771074,"in_label":"CALL","label":"CONTAINS","out":107374182401,"out_label":"METHOD"},{"in":60129542144,"in_label":"FILE","label":"SOURCE_FILE","out":107374182401,"out_label":"METHOD"},{"in":30064771076,"in_label":"CALL","label":"CONTAINS","out":107374182402,"out_label":"METHOD"},{"in":60129542144,"in_label":"FILE","label":"SOURCE_FILE","out":107374182402,"out_label":"METHOD"},{"in":30064771080,"in_label":"CALL","label":"CONTAINS","out":107374182403,"out_label":"METHOD"},{"in":30064771079,"in_label":"CALL","label":"CONTAINS","out":107374182403,"out_label":"METHOD"},{"in":30064771082,"in_label":"CALL","label":"CONTAINS","out":107374182403,"out_label":"METHOD"},{"in":30064771078,"in_label":"CALL","label":"CONTAINS","out":107374182403,"out_label":"METHOD"},{"in":30064771081,"in_label":"CALL","label":"CONTAINS","out":107374182403,"out_label":"METHOD"},{"in":60129542144,"in_label":"FILE","label":"SOURCE_FILE","out":107374182403,"out_label":"METHOD"}],"nodes":[{"id":30064771072,"label":"CALL","props":{"CODE":"import yaml","COLUMN_NUMBER":1,"DISPATCH_TYPE":"DYNAMIC_DISPATCH","LINE_NUMBER":11,"METHOD_FULL_NAME":"<unknownFullName>","NAME":"import"}},{"id":30064771073,"label":"CALL","props":{"CODE":"yaml = import yaml","COLUMN_NUMBER":1,"DISPATCH_TYPE":"STATIC_DISPATCH","LINE_NUMBER":11,"METHOD_FULL_NAME":"<operator>.assignment","NAME":"<operator>.assignment"}},{"id":30064771074,"label":"CALL","props":{"CODE":"load_settings(raw_bytes)","COLUMN_NUMBER":12,"DISPATCH_TYPE":"DYNAMIC_DISPATCH","LINE_NUMBER":16,"METHOD_FULL_NAME":"patched_target.py:<module>.load_settings","NAME":"load_settings"}},{"id":30064771075,"label":"CALL","props":{"CODE":"handle_request = def handle_request(...)","COLUMN_NUMBER":1,"DISPATCH_TYPE":"STATIC_DISPATCH","LINE_NUMBER":14,"METHOD_FULL_NAME":"<operator>.assignment","NAME":"<operator>.assignment"}},{"id":30064771076,"label":"CALL","props":{"CODE":"parse_config(raw_bytes)","COLUMN_NUMBER":12,"DISPATCH_TYPE":"DYNAMIC_DISPATCH","LINE_NUMBER":20,"METHOD_FULL_NAME":"patched_target.py:<module>.parse_config","NAME":"parse_config"}},{"id":30064771077,"label":"CALL","props":{"CODE":"load_settings = def load_settings(...)","COLUMN_NUMBER":1,"DISPATCH_TYPE":"STATIC_DISPATCH","LINE_NUMBER":19,"METHOD_FULL_NAME":"<operator>.assignment","NAME":"<operator>.assignment"}},{"id":30064771078,"label":"CALL","props":{"CODE":"raw_bytes.decode","COLUMN_NUMBER":12,"DISPATCH_TYPE":"STATIC_DISPATCH","LINE_NUMBER":24,"METHOD_FULL_NAME":"<operator>.fieldAccess","NAME":"<operator>.fieldAccess"}},{"id":30064771079,"label":"CALL","props":{"CODE":"raw_bytes.decode(\"utf-8\")","COLUMN_NUMBER":12,"DISPATCH_TYPE":"DYNAMIC_DISPATCH","LINE_NUMBER":24,"METHOD_FULL_NAME":"<unknownFullName>","NAME":"decode"}},{"id":30064771080,"label":"CALL","props":{"CODE":"text = raw_bytes.decode(\"utf-8\")","COLUMN_NUMBER":5,"DISPATCH_TYPE":"STATIC_DISPATCH","LINE_NUMBER":24,"METHOD_FULL_NAME":"<operator>.assignment","NAME":"<operator>.assignment"}},{"id":30064771081,"label":"CALL","props":{"CODE":"yaml.safe_load","COLUMN_NUMBER":12,"DISPATCH_TYPE":"STATIC_DISPATCH","LINE_NUMBER":25,"METHOD_FULL_NAME":"<operator>.fieldAccess","NAME":"<operator>.fieldAccess"}},{"id":30064771082,"label":"CALL","props":{"CODE":"yaml.safe_load(text)","COLUMN_NUMBER":12,"DISPATCH_TYPE":"DYNAMIC_DISPATCH","LINE_NUMBER":25,"METHOD_FULL_NAME":"yaml.py:<module>.safe_load","NAME":"safe_load"}},{"id":30064771083,"label":"CALL","props":{"CODE":"parse_config = def parse_config(...)","COLUMN_NUMBER":1,"DISPATCH_TYPE":"STATIC_DISPATCH","LINE_NUMBER":23,"METHOD_FULL_NAME":"<operator>.assignment","NAME":"<operator>.assignment"}},{"id":60129542144,"label":"FILE","props":{"NAME":"patched_target.py"}},{"id":60129542145,"label":"FILE","props":{"NAME":"N/A"}},{"id":73014444032,"label":"IMPORT","props":{"CODE":"import yaml","IMPORTED_AS":"yaml","IMPORTED_ENTITY":"yaml","LINE_NUMBER":11}},{"id":107374182400,"label":"METHOD","props":{"FILENAME":"patched_target.py","FULL_NAME":"patched_target.py:<module>","IS_EXTERNAL":false,"LINE_NUMBER":1,"NAME":"<module>"}},{"id":107374182401,"label":"METHOD","props":{"FILENAME":"patched_target.py","FULL_NAME":"patched_target.py:<module>.handle_request","IS_EXTERNAL":false,"LINE_NUMBER":14,"NAME":"handle_request"}},{"id":107374182402,"label":"METHOD","props":{"FILENAME":"patched_target.py","FULL_NAME":"patched_target.py:<module>.load_settings","IS_EXTERNAL":false,"LINE_NUMBER":19,"NAME":"load_settings"}},{"id":107374182403,"label":"METHOD","props":{"FILENAME":"patched_target.py","FULL_NAME":"patched_target.py:<module>.parse_config","IS_EXTERNAL":false,"LINE_NUMBER":23,"NAME":"parse_config"}},{"id":107374182404,"label":"METHOD","props":{"FILENAME":"<empty>","FULL_NAME":"<operator>.fieldAccess","IS_EXTERNAL":true,"LINE_NUMBER":null,"NAME":"<operator>.fieldAccess"}},{"id":107374182405,"label":"METHOD","props":{"FILENAME":"<empty>","FULL_NAME":"<operator>.assignment","IS_EXTERNAL":true,"LINE_NUMBER":null,"NAME":"<operator>.assignment"}},{"id":107374182406,"label":"METHOD","props":{"FILENAME":"<empty>","FULL_NAME":"yaml.py:<module>.safe_load","IS_EXTERNAL":true,"LINE_NUMBER":null,"NAME":"safe_load"}},{"id":111669149696,"label":"METHOD_PARAMETER_IN","props":{"CODE":"raw_bytes","INDEX":1,"LINE_NUMBER":14,"NAME":"raw_bytes"}},{"id":111669149697,"label":"METHOD_PARAMETER_IN","props":{"CODE":"raw_bytes","INDEX":1,"LINE_NUMBER":19,"NAME":"raw_bytes"}},{"id":111669149698,"label":"METHOD_PARAMETER_IN","props":{"CODE":"raw_bytes","INDEX":1,"LINE_NUMBER":23,"NAME":"raw_bytes"}},{"id":111669149699,"label":"METHOD_PARAMETER_IN","props":{"CODE":"p1","INDEX":1,"LINE_NUMBER":null,"NAME":"p1"}},{"id":111669149700,"label":"METHOD_PARAMETER_IN","props":{"CODE":"p2","INDEX":2,"LINE_NUMBER":null,"NAME":"p2"}},{"id":111669149701,"label":"METHOD_PARAMETER_IN","props":{"CODE":"p1","INDEX":1,"LINE_NUMBER":null,"NAME":"p1"}},{"id":111669149702,"label":"METHOD_PARAMETER_IN","props":{"CODE":"p2","INDEX":2,"LINE_NUMBER":null,"NAME":"p2"}},{"id":111669149703,"label":"METHOD_PARAMETER_IN","props":{"CODE":"p0","INDEX":1,"LINE_NUMBER":null,"NAME":"p0"}},{"id":111669149704,"label":"METHOD_PARAMETER_IN","props":{"CODE":"p1","INDEX":2,"LINE_NUMBER":null,"NAME":"p1"}},{"id":111669149705,"label":"METHOD_PARAMETER_IN","props":{"CODE":"p2","INDEX":3,"LINE_NUMBER":null,"NAME":"p2"}},{"id":124554051584,"label":"METHOD_RETURN","props":{"CODE":"RET","LINE_NUMBER":1}},{"id":124554051585,"label":"METHOD_RETURN","props":{"CODE":"RET","LINE_NUMBER":14}},{"id":124554051586,"label":"METHOD_RETURN","props":{"CODE":"RET","LINE_NUMBER":19}},{"id":124554051587,"label":"METHOD_RETURN","props":{"CODE":"RET","LINE_NUMBER":23}},{"id":124554051588,"label":"METHOD_RETURN","props":{"CODE":"RET","LINE_NUMBER":null}},{"id":124554051589,"label":"METHOD_RETURN","props":{"CODE":"RET","LINE_NUMBER":null}},{"id":124554051590,"label":"METHOD_RETURN","props":{"CODE":"RET","LINE_NUMBER":null}}]}"""
)

# Gold-case sink and entry, from fixtures/pyyaml_gold/expected.json.
_SINK_MODULE = "yaml"
_SINK_FUNCTION = "load"
_ENTRY_FUNCS = ["handle_request"]


def reaches_sink(batch: dict) -> tuple[bool, str | None]:
    """Walk the EMITTED canonical edges from every EntryPoint; return (fired, sink_fullname).
    Sink = a reached CpgMethod with short name == _SINK_FUNCTION resolved in _SINK_MODULE."""
    enters, contains, resolves = set(), {}, {}
    for e in batch["edges"]:
        if e.rtype == "ENTERS_AT":
            enters.add(e.to_key["full_name"])
        elif e.rtype == "CONTAINS_CALL":
            contains.setdefault(e.from_key["full_name"], []).append(e.to_key["uid"])
        elif e.rtype == "RESOLVES_TO":
            resolves[e.from_key["uid"]] = e.to_key["full_name"]
    seen, stack = set(), list(enters)
    while stack:
        m = stack.pop()
        if m in seen:
            continue
        seen.add(m)
        if m.rsplit(".", 1)[-1] == _SINK_FUNCTION and _SINK_MODULE in m:
            return True, m
        for uid in contains.get(m, []):
            callee = resolves.get(uid)
            if callee:
                stack.append(callee)
    return False, None


_POLARITIES = [
    ("vulnerable", _VULNERABLE_EXPORT, "FIRE"),
    ("patched", _PATCHED_EXPORT, "SILENT"),
]


def run() -> list[dict]:
    results = []
    for name, export, expected in _POLARITIES:
        batch = JoernCpgAdapter(f"joern-{name}", "goldcommit").normalize(export, _ENTRY_FUNCS)
        fired, sink = reaches_sink(batch)
        actual = "FIRE" if fired else "SILENT"
        results.append({
            "polarity": name, "expected": expected, "actual": actual,
            "pass": actual == expected, "sink": sink,
            "nodes": len(batch["nodes"]), "edges": len(batch["edges"]),
        })
    return results


def main() -> int:
    results = run()
    ok = all(r["pass"] for r in results)
    print(f"{'POLARITY':12} {'EXPECT':7} {'ACTUAL':7} {'nodes':>5} {'edges':>5}  sink")
    print("-" * 78)
    for r in results:
        mark = "OK " if r["pass"] else "XX "
        print(f"[{mark}]{r['polarity']:11} {r['expected']:7} {r['actual']:7} "
              f"{r['nodes']:5} {r['edges']:5}  {r['sink'] or ''}")
    print("\nBOTH-POLARITY RESULT:",
          "PASS — known-bad FIRES, known-safe stays SILENT" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
