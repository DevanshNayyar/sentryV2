"""Ruby sink-catalog entries (catalog-breadth Phase 3). Pure DATA — proves the sink-catalog
machinery generalizes to Ruby by adding an FQN + REUSING the Java/JS weak-digest predicate
unchanged. No engine change (blueprint §2).

Weak crypto in Ruby's ``Digest.hexdigest(<algo>, data)`` encodes the algorithm as the FIRST
STRING ARGUMENT — the SAME shape as Java ``MessageDigest.getInstance("MD5")`` and Node
``crypto.createHash('md5')`` — NOT in the module symbol. So the discriminator is the argument,
and the sink REUSES ``_message_digest_is_safe`` unchanged (MD2/MD4/MD5, SHA-1 weak; SHA-256/384/512
safe; unknown/non-literal → safe). This deliberately AVOIDS a ``Digest::MD5``-symbol design: rubysrc2cpg
has a stdlib stub for ``Digest::MD5`` but not ``Digest::SHA256`` (and mislabels ``Digest::SHA512`` as
SHA1), so keying on the module symbol gives a VACUOUS true-negative (the safe call yields no candidate) —
the reject the string-arg form fixes.

rubysrc2cpg resolves BOTH ``Digest.hexdigest('MD5', data)`` and ``Digest.hexdigest('SHA256', data)`` to
the SAME stable stdlib symbol ``digest.Digest.hexdigest``; the sink catalog's dotted-suffix match
(``sink_catalog._spec_for``) resolves that against the key ``Digest.hexdigest`` regardless of the
``require`` prefix. Verified against the committed rubysrc2cpg captures (fixtures/ruby_sink_gold/) by
G-CATALOG-RUBY-SINK: the vulnerable export FIRES and the safe export — which DOES produce the same
``digest.Digest.hexdigest`` candidate — stays SILENT only because the predicate judges 'SHA256' safe."""
from dispatch.sink_catalog import SinkSpec, _message_digest_is_safe

SINKS = {
    # Ruby weak-hash: Digest.hexdigest(<algo>, data) — algorithm is the first STRING ARG, so REUSE the
    # Java/JS weak-digest predicate unchanged. rubysrc2cpg resolves the call to digest.Digest.hexdigest;
    # the catalog's dotted-suffix match keys it on Digest.hexdigest.
    "Digest.hexdigest": SinkSpec(fqn="Digest.hexdigest", is_safe=_message_digest_is_safe),
}
