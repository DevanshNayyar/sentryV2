"""
Doc 8 — CPG Adapter Normalization (the big one).

Wraps a CPG frontend and NORMALIZES its output to the canonical Sentry schema
BEFORE write (Doc 1 L2). Here the frontend is Python's `ast` (the gold case is
Python); production adapters wrap Joern/tree-sitter/CodeQL/Semgrep and map their
native node types to the same canonical labels. The contract this honours:
  * relabel is deterministic, preserving the original CPG type in cpg_type;
  * CALL.dispatchType -> CpgCall.dispatch -> RESOLVES_TO provenance (Doc 2 s2.5);
  * scan_id + synthesized uid on every structural node;
  * the emitted nodes/edges, assembled, carry the reachability path.

Dispatch classification (the honesty mechanism): a call whose callee resolves to a
known local function, or an attribute on a known imported module, is STATIC_DISPATCH
(proven). A call through a variable/parameter (duck typing, DI, reflection) is
DYNAMIC_DISPATCH (inferred) -> caps any finding on that edge at provisional.
"""
from __future__ import annotations

import ast
from pathlib import Path

from framework import Collector, synthesize_uid, dispatch_to_provenance


def _callee_name(call: ast.Call) -> str | None:
    f = call.func
    if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name):
        return f"{f.value.id}.{f.attr}"
    if isinstance(f, ast.Name):
        return f.id
    return None


def classify_dispatch(call: ast.Call, imports: set[str], local_funcs: set[str]) -> str:
    """STATIC if resolvable (local function or attribute on an imported module); else DYNAMIC."""
    f = call.func
    name = _callee_name(call)
    if isinstance(f, ast.Name) and name in local_funcs:
        return "STATIC_DISPATCH"
    if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in imports:
        return "STATIC_DISPATCH"
    return "DYNAMIC_DISPATCH"


class CpgAdapter(Collector):
    def normalize(self, source_path: Path | str, entry_funcs: list[str]) -> dict:
        # Coerce to Path at the boundary: a str path (the natural output of os.path.join at a
        # dispatch/orchestration seam) has no .read_text() and would raise "'str' object has no
        # attribute 'read_text'". Same class as the dependency_collector SBOM crash —
        # docs/robustness/attributeerror-str-object-has-no-attribu-70025555.md.
        source_path = Path(source_path)
        src = source_path.read_text()
        file_path = str(source_path)
        tree = ast.parse(src)

        imports = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        func_defs = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        local_funcs = set(func_defs)
        stem = source_path.stem

        def fq(local_name: str) -> str:
            return f"{stem}.{local_name}"

        # CpgFile (one per normalized source). cpg_type preserves the frontend's file
        # node type ('FILE' in the Joern CPG vocabulary this adapter normalizes to);
        # provenance is 'proven' (the file is observed, not inferred — schema allows
        # only 'proven' on CpgFile). uid is the deterministic Doc 2 §5.3 synthesis.
        file_uid = synthesize_uid(self.scan_id, "FILE", file_path, 0, 0, file_path)
        self.emit_node("CpgFile", {
            "uid": file_uid, "cpg_type": "FILE", "file_path": file_path,
            "provenance": "proven"})

        # CpgModule per import. PROVENANCE CAVEAT: the fixed Doc 2 §2.5 derivation
        # rules cover RESOLVES_TO / EXPORTS_MODULE / MATCHES_CPE / the reference spine —
        # NOT the CpgModule node, whose schema provenance_allowed is
        # [proven, declared, inferred]. 'declared' is chosen here for consistency with
        # the merged P2 round-trip fixture (collectors/p2_roundtrip_fixture.py), NOT
        # because a fixed rule dictates it. This is an unpinned judgement; Doc 8 (pending)
        # must add an explicit CpgModule-provenance rule + a framework helper (cf.
        # dispatch_to_provenance / bridge_provenance) so it stops being an inline literal.
        for mod in imports:
            self.emit_node("CpgModule", {"import_name": mod, "provenance": "declared"})

        # CpgMethod per local function + DEFINED_IN -> its CpgFile (a proven structural
        # fact: the method is literally defined in this file; schema allows only 'proven').
        for fn_name in func_defs:
            self.emit_node("CpgMethod", {
                "full_name": fq(fn_name), "name": fn_name, "cpg_type": "METHOD",
                "is_external": False, "provenance": "proven", "file_path": file_path})
            self.emit_edge("DEFINED_IN", "CpgMethod", {"full_name": fq(fn_name)},
                           "CpgFile", {"uid": file_uid}, {"provenance": "proven"})

        # walk each function body: emit CpgCall + CONTAINS_CALL, and RESOLVES_TO when resolvable
        external_methods: set[str] = set()
        for fn_name, fn in func_defs.items():
            for call in (c for c in ast.walk(fn) if isinstance(c, ast.Call)):
                callee = _callee_name(call)
                if callee is None:
                    continue
                dispatch = classify_dispatch(call, imports, local_funcs)
                uid = synthesize_uid(self.scan_id, "CALL", file_path,
                                     getattr(call, "lineno", 0), getattr(call, "col_offset", 0), callee)
                self.emit_node("CpgCall", {
                    "uid": uid, "cpg_type": "CALL", "method_full_name": callee,
                    "dispatch": dispatch, "provenance": dispatch_to_provenance(dispatch),
                    "file_path": file_path, "line": getattr(call, "lineno", 0)})
                self.emit_edge("CONTAINS_CALL", "CpgMethod", {"full_name": fq(fn_name)},
                               "CpgCall", {"uid": uid}, {"provenance": "proven"})

                # resolve callee: local function, or an external method (e.g. yaml.load)
                resolved_full = None
                if callee in local_funcs:
                    resolved_full = fq(callee)
                elif isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name) \
                        and call.func.value.id in imports:
                    resolved_full = callee  # e.g. 'yaml.load'
                    external_methods.add(resolved_full)
                if resolved_full is not None:
                    # Forward-compat (Doc 18 seam A): RESOLVES_TO is a first-class,
                    # property-bearing edge. v4 will ride a traversal-condition property
                    # here (the call edge a runtime trace must satisfy to be "taken").
                    # v2 emits only provenance; the condition property stays unset.
                    self.emit_edge("RESOLVES_TO", "CpgCall", {"uid": uid},
                                   "CpgMethod", {"full_name": resolved_full},
                                   {"provenance": dispatch_to_provenance(dispatch)})

        # external CpgMethod nodes for resolved external sinks (e.g. yaml.load)
        for full in external_methods:
            self.emit_node("CpgMethod", {
                "full_name": full, "name": full.split(".")[-1], "cpg_type": "METHOD",
                "is_external": True, "provenance": "proven"})

        # EntryPoints (declared by the entry-point identification step) + ENTERS_AT
        for ep in entry_funcs:
            uid = synthesize_uid(self.scan_id, "ENTRYPOINT", file_path, 0, 0, ep)
            self.emit_node("EntryPoint", {
                "uid": uid, "kind": "http", "method_full_name": fq(ep),
                "exposure": "exposed", "provenance": "declared"})
            self.emit_edge("ENTERS_AT", "EntryPoint", {"uid": uid},
                           "CpgMethod", {"full_name": fq(ep)}, {"provenance": "declared"})

        return self.batch()
