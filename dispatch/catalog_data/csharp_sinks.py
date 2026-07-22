"""C# sink-catalog entries (catalog-breadth Phase 3). Pure DATA — proves the sink-catalog
machinery generalizes to C# by adding an FQN, REUSING the Python/Ruby symbol-presence weak-hash
pattern unchanged (a bare SinkSpec, no is_safe).

Weak crypto in C#, like Python's ``hashlib.md5`` and Ruby's ``Digest::MD5``, encodes the broken
algorithm IN THE TYPE SYMBOL (``MD5.Create()``), NOT in a string arg (unlike Java's
``MessageDigest.getInstance("MD5")``). So the discriminator is the symbol itself: any reachable
``MD5.Create`` factory call is a weak-hash finding, and a bare always-dangerous SinkSpec (no
predicate) suffices. The safe fixture uses the uncatalogued ``SHA256.Create`` symbol, so it stays
SILENT with no predicate needed — and because csharpsrc2cpg fully resolves that safe call to a
real ``System.Security.Cryptography.SHA256.Create`` candidate (not ``<unknownFullName>``), the
negative is a genuine non-match, not a vacuous absent-symbol silence.

csharpsrc2cpg fully resolves the factory call's method_full_name head to the stable, fully
qualified ``System.Security.Cryptography.MD5.Create``; key the catalog on that exact FQN
(exact-match, most robust). Verified against the committed csharpsrc2cpg capture
(fixtures/csharp_sink_gold/) by G-CATALOG-CS-SINK: ``MD5.Create()`` FIRES reachable_dangerous_sink,
``SHA256.Create()`` stays SILENT."""
from dispatch.sink_catalog import SinkSpec

SINKS = {
    "System.Security.Cryptography.MD5.Create": SinkSpec(fqn="System.Security.Cryptography.MD5.Create"),
}
