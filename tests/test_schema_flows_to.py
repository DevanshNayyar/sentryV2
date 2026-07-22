"""Gate G-TAINT-SCHEMA — the FLOWS_TO taint edge is declared in the locked schema (§9 extension).

FLOWS_TO is the Tier-2 taint backbone (spec docs/superpowers/specs/2026-07-06-java-tier2-taint-design.md
§4): a CpgCall->CpgCall collapse of Joern's REACHING_DEF DDG carrying the argument index the flow
enters. This gate asserts the schema declares it with the right identity/provenance surface and the
matching INV-FLOWS-TO invariant, and that the schema_version was bumped for the extension.
"""
import json
from pathlib import Path

SCHEMA = json.loads((Path(__file__).resolve().parents[1] / "schema" / "schema.json").read_text())


def test_flows_to_declared():
    rel = SCHEMA["relationships"]["FLOWS_TO"]
    assert rel["from"] == "CpgCall" and rel["to"] == "CpgCall"
    assert rel["database"] == "system"
    assert set(rel["required_properties"]) == {"scan_id", "provenance"}
    assert rel["provenance_allowed"] == ["proven", "inferred"]
    assert rel["crosses_wall"] is False
    assert "arg_index" in rel["optional_properties"]


def test_flows_to_invariant_present():
    ids = [inv["id"] for inv in SCHEMA["validation_invariants"]["invariants"]]
    assert "INV-FLOWS-TO" in ids


def test_schema_version_bumped():
    assert SCHEMA["$schema_meta"]["schema_version"] == "2.0.0-draft.6"
