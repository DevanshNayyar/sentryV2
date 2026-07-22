"""Python Tier-2 taint SOURCES + SINKS (catalog-breadth Phase 1: command injection). Pure DATA —
the FLOWS_TO collapse + reachable_tainted_sink verdict + driver binding are the SAME engine proven
for Java (blueprint §1.2), reused here by adding entries only. ``dangerous_arg`` is the injection
argument index (Joern: 0=receiver); a flow into any OTHER argument is not dangerous. Every value
below was verified against a real pythonsrc2cpg capture (fixtures/python_taint_gold/).

pythonsrc calls are DYNAMIC_DISPATCH, so ``method_full_name`` is file-scope, not a resolvable
symbol — matching keys on the call-site-regex callee (the bare written symbol), per §5a.
"""
from dispatch.taint_catalog import TaintSinkSpec

# Attacker-controlled taint SOURCES. Written single-level `request.get(...)` because pythonsrc does
# not collapse the multi-level `request.args.get()` Flask chain into FLOWS_TO (a known collapse_flows
# engine gap tracked separately); this certifies the taint machinery, not realistic Flask coverage.
SOURCES = frozenset({
    "request.get",
})

SINKS = {
    # command injection — os.system(cmd): the tainted command string lands at arg 1
    # (arg 0 is the `os` receiver). Verified against fixtures/python_taint_gold/cmdi_vulnerable.
    "os.system": TaintSinkSpec(dangerous_arg=1),
    # SQL injection — cursor.execute(q): the tainted query string lands at arg 1 (arg 0 is the
    # `cursor` receiver). Verified against fixtures/python_taint_breadth_gold/sqli_vulnerable.
    "cursor.execute": TaintSinkSpec(dangerous_arg=1),
    # path traversal — open(p): `open` is a FREE function (no receiver), so its first positional
    # argument is ARGUMENT_INDEX 1, not 0. Verified against fixtures/python_taint_breadth_gold/path_vulnerable.
    "open": TaintSinkSpec(dangerous_arg=1),
}
