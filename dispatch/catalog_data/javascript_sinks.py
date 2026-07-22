"""JavaScript sink-catalog entries (catalog-breadth Phase 3). Pure DATA — proves the sink-catalog
machinery generalizes to JS by adding an FQN + REUSING the Java weak-digest predicate unchanged
(blueprint §3.1: the predicate shape generalizes, only the FQN differs).

Weak crypto in Node is `crypto.createHash(algorithm)` — the same string-arg shape as Java's
`MessageDigest.getInstance("MD5")` (NOT Python's symbol-presence `hashlib.md5`). So the discriminator
is the algorithm string ARG, and `_message_digest_is_safe` (first-string-literal: MD5/SHA-1 weak,
SHA-256 safe, unknown->safe) applies verbatim. jssrc2cpg resolves the call's method_full_name to the
bare `crypto.createHash` (candidate set `{"crypto.createHash", "crypto"}`), so the entry keys on that.
Verified against the committed jssrc2cpg capture (fixtures/javascript_sink_gold/) by G-CATALOG-JS-SINK:
`crypto.createHash('md5')` FIRES, `crypto.createHash('sha256')` stays SILENT."""
from dispatch.sink_catalog import SinkSpec, _message_digest_is_safe

SINKS = {
    "crypto.createHash": SinkSpec(fqn="crypto.createHash", is_safe=_message_digest_is_safe),
}
