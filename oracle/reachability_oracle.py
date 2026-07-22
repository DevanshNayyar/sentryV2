"""
Doc 11 companion — reachability oracle (pure Python, no Neo4j).

This mirrors, at the AST level, the exact traversal the production verdict query
performs over the CPG in the graph:

    EntryPoint -ENTERS_AT-> CpgMethod -CONTAINS_CALL-> CpgCall
               -RESOLVES_TO*-> CpgMethod ... -> vulnerable sink

It exists so the both-polarity oracle (known-bad must FIRE, known-safe must stay
SILENT) is runnable in any environment, including CI with no database. The graph
build (Doc 8) produces the same edges from the same source; this is the
language-level shadow of that traversal, used to validate the fixtures and the
oracle logic independently of the store.

Simplifications (documented, acceptable for the gold fixture):
  * Resolves plain `import yaml` and `yaml.<attr>(...)` calls. Aliased imports
    (`import yaml as y`) would need alias tracking; the gold fixture uses plain
    imports on purpose so this path is what gets exercised.
  * Call resolution is by name (intra-module). The CPG handles cross-module and
    dispatch; here, a bare call name maps to a local function def if one exists,
    otherwise it is treated as an external qualified call.
"""
from __future__ import annotations

import ast
import json
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Sink:
    module: str
    function: str

    @property
    def qualified(self) -> str:
        return f"{self.module}.{self.function}"


def _qualified_call_name(node: ast.Call) -> str | None:
    """Return 'yaml.load' for yaml.load(...), 'parse_config' for parse_config(...)."""
    f = node.func
    if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name):
        return f"{f.value.id}.{f.attr}"
    if isinstance(f, ast.Name):
        return f.id
    return None


def build_call_graph(source: str) -> dict[str, set[str]]:
    """func_name -> set of qualified call names made in its body."""
    tree = ast.parse(source)
    graph: dict[str, set[str]] = {}
    for fn in (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)):
        calls: set[str] = set()
        for call in (c for c in ast.walk(fn) if isinstance(c, ast.Call)):
            name = _qualified_call_name(call)
            if name:
                calls.add(name)
        graph[fn.name] = calls
    return graph


def reachable_to_sink(
    graph: dict[str, set[str]], entry_funcs: list[str], sink: Sink
) -> list[str] | None:
    """BFS from each entry function. Return the path to the sink, or None."""
    local_funcs = set(graph.keys())
    target = sink.qualified
    for entry in entry_funcs:
        # stack holds (current_func, path_so_far)
        stack: list[tuple[str, list[str]]] = [(entry, [entry])]
        seen: set[str] = set()
        while stack:
            func, path = stack.pop()
            if func in seen:
                continue
            seen.add(func)
            for callee in graph.get(func, set()):
                if callee == target:
                    return path + [callee]
                if callee in local_funcs:
                    stack.append((callee, path + [callee]))
    return None


def reachable_functions(graph: dict[str, set[str]], entry_funcs: list[str]) -> set[str]:
    """The set of local functions reachable from any entry point (entries included)."""
    local_funcs = set(graph.keys())
    seen: set[str] = set()
    stack = [e for e in entry_funcs]
    while stack:
        func = stack.pop()
        if func in seen:
            continue
        seen.add(func)
        for callee in graph.get(func, set()):
            if callee in local_funcs and callee not in seen:
                stack.append(callee)
    return seen


def unresolved_sink_dispatch(source: str, sink: Sink) -> set[str]:
    """Functions that perform a reflective call into the SINK'S OWN module whose
    target cannot be resolved statically — e.g. `getattr(yaml, name)(...)` where
    `name` is not a constant. Such a call MIGHT be the sink and MIGHT be the safe
    alternative; a static analyzer cannot tell. Returning the function name lets
    the verdict fail closed (INDETERMINATE) instead of silent."""
    tree = ast.parse(source)
    flagged: set[str] = set()
    for fn in (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)):
        for call in (c for c in ast.walk(fn) if isinstance(c, ast.Call)):
            f = call.func
            if isinstance(f, ast.Name) and f.id == "getattr" and call.args:
                mod = call.args[0]
                attr = call.args[1] if len(call.args) > 1 else None
                on_sink_module = isinstance(mod, ast.Name) and mod.id == sink.module
                # a constant attr is statically resolvable (not indeterminate);
                # anything non-constant is an unresolved dispatch.
                resolvable = isinstance(attr, ast.Constant)
                if on_sink_module and not resolvable:
                    flagged.add(fn.name)
    return flagged


def verdict(source: str, entry_funcs: list[str], sink: Sink) -> tuple[str, list[str] | None, str | None]:
    """Three-state reachability verdict shadowing the production query.

    FIRE          a static path from an entry point reaches the sink.
    INDETERMINATE no static path, BUT a reachable function dispatches reflectively
                  into the sink's module so the sink cannot be ruled out (fail
                  closed — Design 8.5 / Architecture C5.5 / Part IV-B B.1).
    SILENT        no path AND nothing reachable touches the sink module unresolved.

    Returns (state, evidence_path, indeterminate_reason).
    """
    graph = build_call_graph(source)
    path = reachable_to_sink(graph, entry_funcs, sink)
    if path:
        return "FIRE", path, None
    reachable = reachable_functions(graph, entry_funcs)
    if unresolved_sink_dispatch(source, sink) & reachable:
        return "INDETERMINATE", None, "unresolved_dynamic_dispatch_on_sink_module"
    return "SILENT", None, None


def evaluate_polarity(fixture_dir: Path, polarity: dict, spec: dict) -> dict:
    target_path = fixture_dir / polarity["target"]
    source = target_path.read_text()
    entry_funcs = [e["function"] for e in spec["entry_points"]]
    sink = Sink(**spec["vulnerable_sink"])
    actual, path, reason = verdict(source, entry_funcs, sink)
    return {
        "polarity": polarity["name"],
        "expected": polarity["expected_verdict"],
        "actual": actual,
        "pass": actual == polarity["expected_verdict"],
        "evidence_path": path,
        "indeterminate_reason": reason,
        "invariant": polarity.get("maps_to_invariant"),
    }


def run(fixture_dir: Path) -> list[dict]:
    spec = json.loads((fixture_dir / "expected.json").read_text())
    return [evaluate_polarity(fixture_dir, p, spec) for p in spec["polarities"]]


def main(argv: list[str]) -> int:
    fixture_dir = Path(argv[1]) if len(argv) > 1 else Path(__file__).resolve().parents[1] / "fixtures" / "pyyaml_gold"
    results = run(fixture_dir)
    all_pass = True
    for r in results:
        status = "PASS" if r["pass"] else "FAIL"
        if r["evidence_path"]:
            detail = " -> ".join(r["evidence_path"])
        elif r["actual"] == "INDETERMINATE":
            detail = f"(no static path; fail-closed: {r['indeterminate_reason']})"
        else:
            detail = "(no path to sink)"
        print(f"[{status}] {r['polarity']:<13} expected={r['expected']:<13} actual={r['actual']:<13} {r['invariant']}")
        print(f"         {detail}")
        all_pass = all_pass and r["pass"]
    print("\nORACLE RESULT:", "ALL POLARITIES CORRECT" if all_pass else "POLARITY MISMATCH")
    return 0 if all_pass else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
