"""Ruby Tier-2 taint SOURCES + SINKS (catalog-breadth Phase 4: command injection). Pure DATA —
the FLOWS_TO collapse + reachable_tainted_sink verdict + driver binding are the SAME engine proven
for Java (blueprint §1.2), reused here by adding entries only. ``dangerous_arg`` is the injection
argument index (Joern: 0=receiver); a flow into any OTHER argument is not dangerous. Every value
below was verified against a real rubysrc2cpg capture (fixtures/ruby_taint_gold/).

SPIKE (blueprint §4 — rubysrc2cpg resolution was unverified): unlike the DYNAMIC_DISPATCH pythonsrc
callee-regex keys, rubysrc2cpg RESOLVES the Kernel builtins and stamps their ``method_full_name`` as
``__core.Kernel.gets`` / ``__core.Kernel.system`` (verified in the committed graphson: gets 4x / system
3x in cmdi_vulnerable, system-only in cmdi_safe). The keys therefore MUST be the resolved mfns, NOT the
bare regex callees ``gets`` / ``system`` (the bare form did not match in the spike). Keying on
``__core.Kernel.system`` (vs a bare ``system``) is also more precise: it avoids matching an unrelated
``foo.system``.
"""
from dispatch.taint_catalog import TaintSinkSpec

# Attacker-controlled taint SOURCE. Written single-level `gets` (stdin — a real attacker-controlled
# input for a Ruby CLI) because it produces a clean FLOWS_TO; realistic Rails `params[:x]` multi-level
# sources need the separate collapse_flows engine task (a known gap tracked separately). This certifies
# the taint machinery generalizes to Ruby, not realistic Rails coverage.
SOURCES = frozenset({
    "__core.Kernel.gets",
})

SINKS = {
    # command injection — system(cmd): a free-standing Kernel call, so the command string lands at
    # ARGUMENT_INDEX 1 (arg 0 would be a receiver, absent here). Verified against
    # fixtures/ruby_taint_gold/cmdi_vulnerable.
    "__core.Kernel.system": TaintSinkSpec(dangerous_arg=1),
}
