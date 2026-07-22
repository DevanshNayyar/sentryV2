"""Python sink-catalog entries. The yaml.load north-star is the narrow-first proof
(Doc 23 §4 / CLAUDE.md §9). Imports the spec + predicate back from sink_catalog — safe because
those are defined above sink_catalog's own aggregate import."""
from dispatch.sink_catalog import SinkSpec, _yaml_load_is_safe

SINKS = {
    "yaml.load": SinkSpec(fqn="yaml.load", is_safe=_yaml_load_is_safe),
    # Weak crypto in Python is SYMBOL-presence: the broken algorithm IS the symbol
    # (`hashlib.md5`), unlike Java's `MessageDigest.getInstance("MD5")` string-arg. So a bare
    # always-dangerous SinkSpec (no is_safe) suffices — any reachable `hashlib.md5` call is a
    # weak-hash finding. The safe fixture uses `hashlib.sha256`, a different uncatalogued symbol,
    # so it stays SILENT with no predicate needed. Verified against the committed pythonsrc2cpg
    # capture (fixtures/python_sink_gold/) by gate G-CATALOG-PY-SINK.
    "hashlib.md5": SinkSpec(fqn="hashlib.md5"),
}
