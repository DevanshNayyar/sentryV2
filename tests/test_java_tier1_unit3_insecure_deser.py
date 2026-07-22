"""Gate G-JAVA-T1-INSECURE-DESER (registered in gate_registry.yaml) — Java Tier-1, Unit 3:
insecure deserialization.

Sink: com.fasterxml.jackson.databind.ObjectMapper.readValue. Like XXE, its danger is not in its
own arguments but in a SIBLING call in the same enclosing method — so this unit REUSES Unit 2's
`sibling_calls` plumbing (no new driver work).

Predicate: DANGEROUS iff a sibling enables polymorphic default typing (`enableDefaultTyping` or
`activateDefaultTyping`) WITHOUT a `PolymorphicTypeValidator` also present among the siblings;
SAFE otherwise. Plain `readValue` with no default-typing sibling — VulnerableApp's actual usage
in JSONSerializationUtils.java — is SAFE, matching real Jackson semantics (default typing is
opt-in; without it, readValue alone is not a gadget-chain vector).

Polarities proven here (no DB, no Joern):
  * predicate: default-typing-without-validator DANGEROUS; default-typing-WITH-validator SAFE;
    plain readValue (no siblings) SAFE;
  * real sibling-plumbing over a synthetic same-method graph (DANGEROUS with an enableDefaultTyping
    sibling / SAFE with readValue alone);
  * reachability axis.

Run: .venv/bin/python -m pytest tests/test_java_tier1_unit3_insecure_deser.py -v
"""
from __future__ import annotations

from dispatch import sink_catalog
from dispatch import driver
import reachable_dangerous_sink as rds

_READVALUE = "com.fasterxml.jackson.databind.ObjectMapper.readValue"
_MFN_READVALUE = "com.fasterxml.jackson.databind.ObjectMapper.readValue:java.lang.Object(java.lang.String,java.lang.Class)"
_MFN_ENABLE = "com.fasterxml.jackson.databind.ObjectMapper.enableDefaultTyping:com.fasterxml.jackson.databind.ObjectMapper()"


def _sibling(code: str) -> dict:
    return {"fqns": frozenset({code.split("(")[0]}), "code": code}


def _sink(siblings=(), enclosing: str = "app.fromJson") -> dict:
    return {"fqn": _READVALUE, "code": "mapper.readValue(body, Foo.class)",
            "enclosing_method": enclosing, "sibling_calls": tuple(siblings)}


# ── predicate polarities (sibling_calls supplied directly) ──
def test_deser_default_typing_without_validator_is_dangerous():
    assert sink_catalog.is_dangerous(_sink(siblings=[_sibling("mapper.enableDefaultTyping()")])) is True


def test_deser_default_typing_with_validator_is_safe():
    # activateDefaultTyping(ptv, ...) constrained by a PolymorphicTypeValidator -> safe
    sibs = [_sibling("mapper.activateDefaultTyping(BasicPolymorphicTypeValidator.builder().build())")]
    assert sink_catalog.is_dangerous(_sink(siblings=sibs)) is False


def test_deser_plain_readvalue_is_safe():
    # no default-typing sibling at all — VulnerableApp's real usage; not a gadget vector
    assert sink_catalog.is_dangerous(_sink(siblings=())) is False


# ── real sibling-plumbing over a synthetic same-method graph ──
def _graph_with_calls(calls):
    method = "app.fromJson"
    nodes = [{"label": "CpgMethod", "props": {"full_name": method, "name": "fromJson", "is_external": False}}]
    edges = []
    for uid, code, mfn in calls:
        nodes.append({"label": "CpgCall", "props": {"uid": uid, "code": code, "method_full_name": mfn}})
        edges.append({"type": "CONTAINS_CALL", "from_label": "CpgMethod", "from_key": {"full_name": method},
                      "to_label": "CpgCall", "to_key": {"uid": uid}, "props": {"provenance": "proven"}})
    return driver.correlate(nodes, edges)


def _readvalue_record(graph):
    return next(r for r in driver._sink_records(graph) if "readValue" in str(r["code"]))


def test_deser_dangerous_via_real_records_with_default_typing():
    g = _graph_with_calls([("u1", "mapper.readValue(body, Foo.class)", _MFN_READVALUE),
                           ("u2", "mapper.enableDefaultTyping()", _MFN_ENABLE)])
    assert sink_catalog.is_dangerous(_readvalue_record(g)) is True


def test_deser_safe_via_real_records_plain_readvalue():
    g = _graph_with_calls([("u1", "mapper.readValue(body, Foo.class)", _MFN_READVALUE)])
    assert sink_catalog.is_dangerous(_readvalue_record(g)) is False


# ── reachability axis ──
def test_deser_fires_when_reachable():
    r = rds.decide([_sink(siblings=[_sibling("mapper.enableDefaultTyping()")])],
                   reachable_methods={"app.fromJson"})
    assert r.fired


def test_deser_silent_when_unreachable():
    r = rds.decide([_sink(siblings=[_sibling("mapper.enableDefaultTyping()")])], reachable_methods=set())
    assert not r.fired


def test_deser_plain_silent_when_reachable():
    r = rds.decide([_sink(siblings=())], reachable_methods={"app.fromJson"})
    assert not r.fired
