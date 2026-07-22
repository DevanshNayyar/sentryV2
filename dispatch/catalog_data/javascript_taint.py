"""JavaScript Tier-2 taint SOURCES + SINKS (catalog-breadth Phase 3: command injection). Pure DATA —
the FLOWS_TO collapse + reachable_tainted_sink verdict + driver binding are the SAME engine proven
for Java (blueprint §1.2), reused here by adding entries only. ``dangerous_arg`` is the injection
argument index (Joern: 0=receiver); a flow into any OTHER argument is not dangerous. Every value
below was verified against a real jssrc2cpg capture (fixtures/javascript_taint_gold/).

jssrc2cpg resolves the free-standing sink call ``child_process.exec(cmd)`` method_full_name to
``child_process:exec`` (candidate head ``child_process.exec``, the regex callee — specific). The
source ``req.get('cmd')`` resolves to ``<unknownFullName>`` (excluded), so it is keyed on the
call-site-regex callee ``req.get`` (the bare written symbol), per §5a.
"""
from dispatch.taint_catalog import TaintSinkSpec

# Attacker-controlled taint SOURCES. Written single-level `req.get('cmd')` (a real Express header
# accessor, attacker-controlled) rather than the multi-level `req.query.cmd` chain, because jssrc
# does not collapse multi-level chains into FLOWS_TO (a known collapse_flows engine gap tracked
# separately); this certifies the taint machinery, not realistic Express query coverage.
SOURCES = frozenset({
    "req.get",
})

SINKS = {
    # command injection — child_process.exec(cmd): the tainted command string lands at arg 1
    # (`child_process.exec` is a free-standing call, so its first positional argument is
    # ARGUMENT_INDEX 1). Verified against fixtures/javascript_taint_gold/cmdi_vulnerable.
    "child_process.exec": TaintSinkSpec(dangerous_arg=1),
}
