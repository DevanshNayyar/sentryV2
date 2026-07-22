"""C# Tier-2 taint SOURCES + SINKS (catalog-breadth Phase 4: command injection). Pure DATA —
the FLOWS_TO collapse + reachable_tainted_sink verdict + driver binding are the SAME engine proven
for Java (blueprint §1.2), reused here by adding entries only. ``dangerous_arg`` is the injection
argument index (Joern: 0=receiver); a flow into any OTHER argument is not dangerous. Every value
below was verified against a real csharpsrc2cpg capture (fixtures/csharp_taint_gold/).

SPIKE (blueprint §4 — csharpsrc2cpg resolution differs per side, verified in the committed graphson):
- SOURCE: csharpsrc2cpg FULLY resolves the stdin read and stamps its ``method_full_name`` as
  ``System.Console.ReadLine`` (13x in cmdi_vulnerable, ABSENT in cmdi_safe). The SOURCE key is that
  resolved mfn, NOT a bare regex callee.
- SINK: csharpsrc2cpg leaves the sink's namespace unresolved (``<unresolvedNamespace>.Start``), so the
  match is on the call-site regex CALLEE ``Process.Start`` (4x in BOTH exports), NOT the fully-qualified
  ``System.Diagnostics.Process.Start`` — taint_catalog does exact-match only (no dotted-suffix match).
"""
from dispatch.taint_catalog import TaintSinkSpec

# Attacker-controlled taint SOURCE. Written single-level `Console.ReadLine()` (stdin — a real
# attacker-controlled input for a C# console app) because it produces a clean FLOWS_TO; realistic
# ASP.NET `Request.Query[...]` / method-parameter sources need the separate collapse_flows /
# param-source engine task (a known gap tracked separately). This certifies the taint machinery
# generalizes to C#, not realistic ASP.NET coverage.
SOURCES = frozenset({
    "System.Console.ReadLine",
})

SINKS = {
    # command injection — Process.Start(cmd): the command string lands at ARGUMENT_INDEX 1 (arg 0 is
    # the receiver). Keyed on the regex callee `Process.Start` because csharpsrc2cpg leaves the
    # namespace unresolved. Verified against fixtures/csharp_taint_gold/cmdi_vulnerable.
    "Process.Start": TaintSinkSpec(dangerous_arg=1),
}
