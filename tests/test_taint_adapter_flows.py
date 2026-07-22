"""Gate G-TAINT-ADAPTER — the adapter collapses Joern's REACHING_DEF DDG into FLOWS_TO edges
carrying the argument index the flow enters (spec 2026-07-06 §4).

Both-polarity on real committed javasrc captures (fixtures/java_tier2_gold/): the VULNERABLE
SQLi export (string-concat query) has a taint flow into the query call's arg index 1 (the SQL
string); the SAFE export (parameterized, `new Object[]{id}`) has NO flow into arg 1 — the tainted
value reaches only arg 2 (the bound-params array). This is the discriminator the taint verdict
keys on; a collapse that treated `<operator>.*` calls as endpoints would lose the vulnerable flow.
"""
import json
from pathlib import Path

from joern_adapter import project_graphson

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "java_tier2_gold"


def _env(name):
    return project_graphson(json.loads((FIX / name).read_text()))


def _flows(env):
    return [e for e in env["edges"] if e["label"] == "FLOWS_TO"]


def _query_ids(env):
    return {n["id"] for n in env["nodes"]
            if n["label"] == "CALL"
            and "JdbcTemplate.query" in (n["props"].get("METHOD_FULL_NAME") or "")}


def test_vuln_has_flow_into_query_arg1():
    env = _env("sqli_vulnerable.graphson.json")
    qids = _query_ids(env)
    assert qids, "query sink not projected"
    assert any(e["in"] in qids and e.get("arg_index") == 1 for e in _flows(env)), \
        "no taint flow into JdbcTemplate.query arg 1 (the SQL string)"


def test_safe_has_no_flow_into_query_arg1():
    env = _env("sqli_safe.graphson.json")
    qids = _query_ids(env)
    assert qids, "query sink not projected"
    assert not any(e["in"] in qids and e.get("arg_index") == 1 for e in _flows(env)), \
        "parameterized query must not carry taint into arg 1"
