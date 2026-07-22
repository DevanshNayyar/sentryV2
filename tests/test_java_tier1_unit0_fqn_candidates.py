"""Gate G-JAVA-T1-FQN-CANDIDATES (registered in gate_registry.yaml) — Java Tier-1, Unit 0.

WHAT THIS PROVES — the fqn candidate-set fix that unblocks every Java Tier-1 sink WITHOUT
moving the proven Python behaviour. `dispatch/driver._sink_records` now offers, per recorded
call, a `fqns` SET of match candidates — the call-site regex callee AND the Joern-resolved
`method_full_name` split at its first ':' — and `dispatch/sink_catalog._spec_for` matches if
ANY candidate hits the catalog. It is a strict SUPERSET of the historic single-candidate
(regex-only) match, so nothing that fired before stops firing.

WHY BOTH SIGNALS ARE REQUIRED (measured on real captures, not assumed):
  * PYTHON `yaml.load(f, Loader=yaml.FullLoader)` — method_full_name is a file-scope shape
    `yaml.py:<module>.load` (split@':' = 'yaml.py', NOT a symbol); only the regex callee gives
    'yaml.load'. Preferring method_full_name outright would break the north-star gate.
  * JAVA `Runtime.getRuntime().exec(cmd)` — a CHAINED call whose regex callee is the RECEIVER
    ('Runtime.getRuntime'), the wrong method; only method_full_name gives the true sink
    'java.lang.Runtime.exec'. Only the union recovers it.

Both polarities are REAL committed Joern captures (docling_cpg / java_gold) driven through the
production `project_graphson -> JoernCpgAdapter.normalize -> correlate -> _sink_records` path —
not synthetic dicts. Plus a synthetic instance-call (SAXParserFactory.setFeature) for the
pure-helper contract. Importable as-is: pytest.ini `pythonpath` puts `.`/`collectors` on the path.

Run: .venv/bin/python -m pytest tests/test_java_tier1_unit0_fqn_candidates.py -v
"""
from __future__ import annotations

import json
from pathlib import Path

from collectors.joern_adapter import project_graphson, JoernCpgAdapter
from dispatch import driver

_REPO = Path(__file__).resolve().parents[1]
_DOCLING_VULN = _REPO / "fixtures" / "docling_cpg" / "vulnerable.graphson.json"
_JAVA_VULN = _REPO / "fixtures" / "java_gold" / "vulnerable.graphson.json"


def _sink_records_for(graphson_path: Path):
    """Drive the REAL production path (the same one `findings_for_captured_cpg` uses) over a
    committed capture, and return the driver's recorded sink call facts."""
    doc = json.loads(graphson_path.read_text(encoding="utf-8"))
    export = project_graphson(doc) if driver._is_raw_graphson(doc) else doc
    adapter = JoernCpgAdapter("gate-unit0", "_NO_COMMIT")
    batch = adapter.normalize(export, [])
    graph = driver.correlate(list(batch["nodes"]), list(batch["edges"]))
    return driver._sink_records(graph)


def _candidates_where(records, needle: str):
    """The `fqns` candidate set of the first recorded call whose `code` contains `needle`
    (None if no such call was recorded at all)."""
    for r in records:
        if needle in str(r.get("code") or ""):
            return set(r.get("fqns") or ())
    return None


def test_python_yaml_load_candidate_preserved():
    """PYTHON polarity: the north-star `yaml.load(...)` call must keep 'yaml.load' as a
    candidate (from the regex callee), even though its method_full_name is the non-symbol
    file-scope shape. Losing it would turn G-CP-SCAN-E2E RED."""
    cands = _candidates_where(_sink_records_for(_DOCLING_VULN), "yaml.load(f")
    assert cands is not None, "no yaml.load call recorded in the docling capture"
    assert "yaml.load" in cands, f"'yaml.load' candidate lost (would break the proven gate); got {cands}"


def test_java_chained_call_recovers_dotted_fqn_from_method_full_name():
    """JAVA polarity: `Runtime.getRuntime().exec(cmd)` — the regex callee is the receiver
    'Runtime.getRuntime'; only the method_full_name candidate yields the real sink
    'java.lang.Runtime.exec'. Without the mfn candidate this dotted fqn is unreachable."""
    cands = _candidates_where(_sink_records_for(_JAVA_VULN), ".exec(cmd)")
    assert cands is not None, "no exec call recorded in the java_gold capture"
    assert "java.lang.Runtime.exec" in cands, f"dotted Java fqn not recovered; got {cands}"


def test_java_instance_call_setfeature_shape():
    """A synthetic Java instance call (the XXE `setFeature` shape): the regex callee is the
    instance var 'spf.setFeature'; the dotted sink fqn comes from method_full_name. Both are
    offered — the catalog decides which matters."""
    cands = driver._fqn_candidates(
        "spf.setFeature(FEATURE, false)",
        "javax.xml.parsers.SAXParserFactory.setFeature:void(java.lang.String,boolean)")
    assert "javax.xml.parsers.SAXParserFactory.setFeature" in cands
    assert "spf.setFeature" in cands


def test_operator_and_unknown_placeholders_excluded():
    """Joern operator placeholders and the <unknownFullName> sentinel are not real symbols and
    must never become candidates. A bare field-access node (`yaml.FullLoader`) and an
    assignment node (`data = yaml.load(f)`) each offer nothing: their code has no `ident(` head
    for the regex, and their method_full_name is an excluded operator placeholder."""
    assert driver._fqn_candidates("yaml.FullLoader", "<operator>.fieldAccess") == frozenset()
    assert driver._fqn_candidates("data = yaml.load(f)", "<operator>.assignment") == frozenset()
    assert driver._fqn_candidates("x", "<unknownFullName>") == frozenset()
