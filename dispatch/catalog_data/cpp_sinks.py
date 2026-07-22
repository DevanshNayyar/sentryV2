"""C++ sink-catalog entries (catalog-breadth Phase 3). Pure DATA — proves the sink-catalog
machinery generalizes to C++ by adding an FQN, REUSING the symbol-presence dangerous-function
pattern unchanged (a bare SinkSpec, no is_safe). DISTINCT from catalog.c.sink (strcpy): this adds
real C/C++ coverage, not a duplicate entry.

CWE-676 "use of a potentially dangerous function": the unbounded ``sprintf`` is dangerous by
IDENTITY — an unbounded format write into a fixed buffer, dangerous by the symbol itself, not any
argument value. So the discriminator is the symbol: any reachable ``sprintf`` call is a finding, and
a bare always-dangerous SinkSpec (no predicate) suffices. The bounded counterpart ``snprintf`` is a
DIFFERENT, uncatalogued symbol, so the safe fixture stays SILENT with no predicate needed — a genuine
non-match on a distinct symbol (the safe export still yields a ``snprintf`` candidate via the
call-site regex callee), not a vacuous absent-symbol silence.

On the .cpp fixture c2cpg leaves the stdlib namespace unresolved
(``method_full_name = <unresolvedNamespace>.sprintf:...``), so that head is dropped by
``_fqn_candidates`` (starts with ``<``) and the match resolves via the call-site regex callee
``sprintf`` (driver dual-signal candidate set). Key the catalog on that exact bare symbol. Verified
against the committed c2cpg capture (fixtures/cpp_sink_gold/) by G-CATALOG-CPP-SINK:
``sprintf(...)`` FIRES reachable_dangerous_sink, ``snprintf(...)`` stays SILENT."""
from dispatch.sink_catalog import SinkSpec

SINKS = {
    "sprintf": SinkSpec(fqn="sprintf"),
}
