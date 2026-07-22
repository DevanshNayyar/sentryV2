"""G-CATALOG-DATA-SPLIT — the per-language catalog-data split (dispatch/catalog_data/) is
behavior-preserving.

The sink/taint catalog DATA was moved out of dispatch/{sink,taint}_catalog.py into per-language
files under dispatch/catalog_data/ (blueprint §2). A move must not add, drop, or alter a single
key — otherwise a scan verdict silently changes. This gate pins the EXACT key sets that were
inline before the split, so dropping/renaming an entry in any *_sinks.py / *_taint.py goes RED.

Falsify: delete a key from dispatch/catalog_data/java_taint.py -> test_taint_sink_keys_unchanged RED.
"""
from dispatch import sink_catalog, taint_catalog

# The exact key sets that existed inline before the split
# (sink_catalog.SINKS + taint_catalog.SOURCES/SINKS at the pre-split HEAD).
_PRE_SINK_KEYS = {
    "yaml.load",
    "javax.crypto.Cipher.getInstance",
    "java.security.MessageDigest.getInstance",
    "javax.xml.bind.Unmarshaller.unmarshal",
    "javax.xml.parsers.SAXParser.parse",
    "javax.xml.parsers.SAXParserFactory.newSAXParser",
    "javax.xml.parsers.DocumentBuilder.parse",
    "com.fasterxml.jackson.databind.ObjectMapper.readValue",
}
_PRE_TAINT_SOURCES = {
    "java.util.Map.get",
    "javax.servlet.http.HttpServletRequest.getParameter",
}
_PRE_TAINT_SINK_KEYS = {
    "org.springframework.jdbc.core.JdbcTemplate.query",
    "java.lang.Runtime.exec",
    "java.nio.file.Paths.get",
    "javax.servlet.http.HttpServletResponse.sendRedirect",
    "java.io.PrintWriter.write",
    "javax.naming.directory.DirContext.search",
}


def test_sink_keys_unchanged():
    # The aggregate must be a superset that still CONTAINS every pre-split key (new-language
    # entries added by later units are allowed to grow it; none may disappear).
    assert _PRE_SINK_KEYS <= set(sink_catalog.SINKS)


def test_taint_sources_unchanged():
    assert _PRE_TAINT_SOURCES <= set(taint_catalog.SOURCES)


def test_taint_sink_keys_unchanged():
    assert _PRE_TAINT_SINK_KEYS <= set(taint_catalog.SINKS)


def test_predicates_preserved():
    # The yaml.load arg-safety predicate must survive the move intact (a safe Loader stays SILENT,
    # an absent Loader stays DANGEROUS) — proves the move carried the CALLABLE, not just the key.
    assert sink_catalog.is_dangerous({"fqn": "yaml.load", "code": "yaml.load(f)"}) is True
    assert sink_catalog.is_dangerous(
        {"fqn": "yaml.load", "code": "yaml.load(f, Loader=yaml.SafeLoader)"}) is False
