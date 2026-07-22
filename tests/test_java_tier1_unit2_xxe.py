"""Gate G-JAVA-T1-XXE (registered in gate_registry.yaml) — Java Tier-1, Unit 2: XXE.

XXE cannot be judged from the sink call's OWN arguments — the parse/unmarshal call takes an
input stream, not a config literal. The safety fact lives in SIBLING calls in the same enclosing
method (the `setFeature(...)` hardening on the factory). So this unit adds a BOUNDED structural
widening — `dispatch/driver._sink_records` attaches `sibling_calls` (the other CpgCalls sharing
the record's enclosing_method, from the existing CONTAINS_CALL edge — NOT dataflow, no new
schema) — and a sibling-call predicate.

Sinks: javax.xml.bind.Unmarshaller.unmarshal, javax.xml.parsers.SAXParser.parse,
javax.xml.parsers.SAXParserFactory.newSAXParser, javax.xml.parsers.DocumentBuilder.parse.

Predicate: SAFE iff a sibling setFeature call sets `disallow-doctype-decl`=true, OR both
`external-general-entities`=false AND `external-parameter-entities`=false. DANGEROUS otherwise —
including the true-vulnerable case of ZERO setFeature siblings (the absence a single-call
predicate structurally cannot see) and the partially-hardened case (only external-general
disabled, parameter entities still open — VulnerableApp's Level 2).

Polarities proven here (no DB, no Joern):
  * predicate: no-siblings DANGEROUS, partial-hardening DANGEROUS, full-hardening SAFE (two forms);
  * driver plumbing: `_sink_records` over a synthetic same-method graph actually ATTACHES the
    sibling, and the predicate over those REAL records is DANGEROUS without hardening / SAFE with it;
  * reachability axis: dangerous+reachable FIRES, unreachable SILENT, hardened+reachable SILENT.

Run: .venv/bin/python -m pytest tests/test_java_tier1_unit2_xxe.py -v
"""
from __future__ import annotations

from dispatch import sink_catalog
from dispatch import driver
import reachable_dangerous_sink as rds

_UNMARSHAL = "javax.xml.bind.Unmarshaller.unmarshal"
_SAXPARSE = "javax.xml.parsers.SAXParser.parse"

_DISALLOW = "http://apache.org/xml/features/disallow-doctype-decl"
_GENERAL = "http://xml.org/sax/features/external-general-entities"
_PARAM = "http://xml.org/sax/features/external-parameter-entities"

_MFN_UNMARSHAL = "javax.xml.bind.Unmarshaller.unmarshal:java.lang.Object(java.io.File)"
_MFN_SETFEATURE = "javax.xml.parsers.SAXParserFactory.setFeature:void(java.lang.String,boolean)"


def _setfeature(uri: str, value: str) -> dict:
    """A sibling-call fact for a `setFeature(feature, bool)` hardening call."""
    return {"fqns": frozenset({"spf.setFeature", "javax.xml.parsers.SAXParserFactory.setFeature"}),
            "code": f'spf.setFeature("{uri}", {value})'}


def _sink(fqn: str, siblings=(), enclosing: str = "app.parseXml") -> dict:
    return {"fqn": fqn, "code": "unmarshaller.unmarshal(input)",
            "enclosing_method": enclosing, "sibling_calls": tuple(siblings)}


# ── predicate polarities (sibling_calls supplied directly) ──
def test_xxe_no_hardening_siblings_is_dangerous():
    # zero setFeature siblings — the true-vulnerable case a single-call predicate cannot see
    assert sink_catalog.is_dangerous(_sink(_UNMARSHAL, siblings=())) is True


def test_xxe_partial_hardening_is_dangerous():
    # only external-general-entities disabled; parameter entities remain open (Level 2)
    assert sink_catalog.is_dangerous(_sink(_UNMARSHAL, siblings=[_setfeature(_GENERAL, "false")])) is True


def test_xxe_disallow_doctype_is_safe():
    assert sink_catalog.is_dangerous(_sink(_UNMARSHAL, siblings=[_setfeature(_DISALLOW, "true")])) is False


def test_xxe_both_external_entities_false_is_safe():
    sibs = [_setfeature(_GENERAL, "false"), _setfeature(_PARAM, "false")]
    assert sink_catalog.is_dangerous(_sink(_UNMARSHAL, siblings=sibs)) is False


def test_xxe_saxparser_parse_no_hardening_is_dangerous():
    assert sink_catalog.is_dangerous(_sink(_SAXPARSE, siblings=())) is True


# ── driver sibling-plumbing over a REAL synthetic graph (proves the widening, not just the predicate) ──
def _graph_with_calls(calls):
    """A GraphHandle: one CpgMethod containing the given (uid, code, method_full_name) calls,
    wired with real CONTAINS_CALL edges — the structural edge `_sink_records` reads for siblings."""
    method = "app.parseXml"
    nodes = [{"label": "CpgMethod", "props": {"full_name": method, "name": "parseXml", "is_external": False}}]
    edges = []
    for uid, code, mfn in calls:
        nodes.append({"label": "CpgCall", "props": {"uid": uid, "code": code, "method_full_name": mfn}})
        edges.append({"type": "CONTAINS_CALL", "from_label": "CpgMethod", "from_key": {"full_name": method},
                      "to_label": "CpgCall", "to_key": {"uid": uid}, "props": {"provenance": "proven"}})
    return driver.correlate(nodes, edges)


def _unmarshal_record(graph):
    return next(r for r in driver._sink_records(graph) if "unmarshal" in str(r["code"]))


def test_sink_records_attaches_same_method_siblings():
    g = _graph_with_calls([("u1", "unmarshaller.unmarshal(input)", _MFN_UNMARSHAL),
                           ("u2", f'spf.setFeature("{_DISALLOW}", true)', _MFN_SETFEATURE)])
    sib_codes = [str(s["code"]) for s in _unmarshal_record(g)["sibling_calls"]]
    assert any("setFeature" in c for c in sib_codes), f"sibling setFeature not attached; got {sib_codes}"


def test_xxe_dangerous_via_real_records_no_hardening():
    g = _graph_with_calls([("u1", "unmarshaller.unmarshal(input)", _MFN_UNMARSHAL)])
    assert sink_catalog.is_dangerous(_unmarshal_record(g)) is True


def test_xxe_safe_via_real_records_with_hardening():
    g = _graph_with_calls([("u1", "unmarshaller.unmarshal(input)", _MFN_UNMARSHAL),
                           ("u2", f'spf.setFeature("{_DISALLOW}", true)', _MFN_SETFEATURE)])
    assert sink_catalog.is_dangerous(_unmarshal_record(g)) is False


# ── reachability axis ──
def test_xxe_fires_when_reachable():
    r = rds.decide([_sink(_UNMARSHAL, siblings=())], reachable_methods={"app.parseXml"})
    assert r.fired


def test_xxe_silent_when_unreachable():
    r = rds.decide([_sink(_UNMARSHAL, siblings=())], reachable_methods=set())
    assert not r.fired


def test_xxe_hardened_silent_when_reachable():
    r = rds.decide([_sink(_UNMARSHAL, siblings=[_setfeature(_DISALLOW, "true")])],
                   reachable_methods={"app.parseXml"})
    assert not r.fired
