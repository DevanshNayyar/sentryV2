"""C sink-catalog entries (catalog-breadth Phase 3). Pure DATA — proves the sink-catalog
machinery generalizes to C by adding an FQN, REUSING the Python/Ruby/C# symbol-presence
dangerous-function pattern unchanged (a bare SinkSpec, no is_safe).

CWE-676 "use of a potentially dangerous function": the unbounded ``strcpy`` is dangerous by
IDENTITY — the danger is the symbol itself, not any argument value. So the discriminator is the
symbol: any reachable ``strcpy`` call is a finding, and a bare always-dangerous SinkSpec (no
predicate) suffices. The bounded counterpart ``strncpy`` is a DIFFERENT, uncatalogued symbol, so
the safe fixture stays SILENT with no predicate needed — a genuine non-match on a distinct symbol,
not a vacuous absent-symbol silence.

c2cpg resolves the stdlib call's method_full_name to the bare name ``strcpy``; key the catalog on
that exact symbol. Verified against the committed c2cpg capture (fixtures/c_sink_gold/) by
G-CATALOG-C-SINK: ``strcpy(dst, src)`` FIRES reachable_dangerous_sink, ``strncpy(dst, src, n)``
stays SILENT."""
from dispatch.sink_catalog import SinkSpec

SINKS = {
    "strcpy": SinkSpec(fqn="strcpy"),
}
