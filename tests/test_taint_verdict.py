"""Gate G-TAINT-VERDICT — the reachable_tainted_sink verdict, both-polarity on synthetic graphs.

FIRES iff a taint SOURCE reaches a SINK's DANGEROUS argument index via FLOWS_TO* AND the sink's
method is reachable. Two conjuncts, both falsified here: taint into a SAFE arg (bound params) stays
SILENT (arg-position axis), and the same flow in an UNREACHABLE method stays SILENT (reachability
axis). No Joern/DB — pure decide() over dicts (the no-db shadow of the composite reads).
"""
from reachable_tainted_sink import decide

SRC = "uidS"
SINK = "uidQ"
SINKS = [{"uid": SINK, "fqn": "org.springframework.jdbc.core.JdbcTemplate.query",
          "enclosing_method": "m", "dangerous_arg": 1}]


def test_fires_when_taint_reaches_dangerous_arg_and_reachable():
    flows = [{"src": SRC, "dst": SINK, "arg_index": 1}]
    r = decide(flows, {SRC}, SINKS, {"m"})
    assert r.fired and r.tainted_sinks


def test_silent_when_taint_reaches_safe_arg():
    flows = [{"src": SRC, "dst": SINK, "arg_index": 2}]   # bound params, not the SQL string
    r = decide(flows, {SRC}, SINKS, {"m"})
    assert not r.fired


def test_silent_when_unreachable():
    flows = [{"src": SRC, "dst": SINK, "arg_index": 1}]
    r = decide(flows, {SRC}, SINKS, set())               # method m not reachable
    assert not r.fired


def test_silent_when_no_source():
    flows = [{"src": SRC, "dst": SINK, "arg_index": 1}]
    r = decide(flows, set(), SINKS, {"m"})               # SRC is not a taint source
    assert not r.fired


def test_transitive_flow_through_intermediate_call():
    mid = "uidM"
    flows = [{"src": SRC, "dst": mid, "arg_index": 1},
             {"src": mid, "dst": SINK, "arg_index": 1}]
    r = decide(flows, {SRC}, SINKS, {"m"})
    assert r.fired


def test_registered_in_verdict_registry():
    import registry as verdict_registry
    entry = verdict_registry.get("reachable_tainted_sink")
    assert entry["module"] == "reachable_tainted_sink"
