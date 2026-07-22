"""Java Tier-1 sink-catalog entries (weak crypto, XXE, insecure deser). Moved verbatim from
sink_catalog.SINKS — same keys, same predicate objects (behavior-preserving, G-CATALOG-DATA-SPLIT)."""
from dispatch.sink_catalog import (
    SinkSpec,
    _cipher_is_safe,
    _message_digest_is_safe,
    _xxe_is_safe,
    _deser_is_safe,
)

SINKS = {
    # weak crypto (Tier-1 Unit 1) — argument-literal predicates, silent-on-unknown.
    "javax.crypto.Cipher.getInstance": SinkSpec(
        fqn="javax.crypto.Cipher.getInstance", is_safe=_cipher_is_safe),
    "java.security.MessageDigest.getInstance": SinkSpec(
        fqn="java.security.MessageDigest.getInstance", is_safe=_message_digest_is_safe),
    # XXE (Tier-1 Unit 2) — sibling-call predicate (shared _xxe_is_safe across the parse sinks).
    "javax.xml.bind.Unmarshaller.unmarshal": SinkSpec(
        fqn="javax.xml.bind.Unmarshaller.unmarshal", is_safe=_xxe_is_safe),
    "javax.xml.parsers.SAXParser.parse": SinkSpec(
        fqn="javax.xml.parsers.SAXParser.parse", is_safe=_xxe_is_safe),
    "javax.xml.parsers.SAXParserFactory.newSAXParser": SinkSpec(
        fqn="javax.xml.parsers.SAXParserFactory.newSAXParser", is_safe=_xxe_is_safe),
    "javax.xml.parsers.DocumentBuilder.parse": SinkSpec(
        fqn="javax.xml.parsers.DocumentBuilder.parse", is_safe=_xxe_is_safe),
    # insecure deserialization (Tier-1 Unit 3) — sibling-call predicate.
    "com.fasterxml.jackson.databind.ObjectMapper.readValue": SinkSpec(
        fqn="com.fasterxml.jackson.databind.ObjectMapper.readValue", is_safe=_deser_is_safe),
}
