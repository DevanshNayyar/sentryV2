"""G-SCHEMA-WELLFORMED — the structural gate behind Doc 1. Runs without a database.

Asserts schema.json is internally consistent: every node has a node_key and a
database; every node/edge provenance_allowed is within the provenance enum; every
relationship from/to references a defined node label; the bridge and the four
zero-rows-without edges exist; all sixteen validation_invariants are declared with
unique ids. A schema that drifts (an edge to an undefined label, a provenance
value outside the enum, a missing flagship edge) turns this red."""
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((REPO_ROOT / "schema" / "schema.json").read_text())

NODES = SCHEMA["nodes"]
RELS = SCHEMA["relationships"]
PROV_ENUM = set(SCHEMA["enums"]["provenance"]["values"])
VALID_DATABASES = set(SCHEMA["databases"].keys())


def test_every_node_has_node_key_and_database():
    for label, spec in NODES.items():
        assert spec.get("node_key"), f"{label}: missing/empty node_key"
        assert spec.get("database") in VALID_DATABASES, f"{label}: database {spec.get('database')!r} not declared"


def test_node_key_properties_are_required_properties():
    for label, spec in NODES.items():
        required = set(spec["required_properties"].keys())
        missing = set(spec["node_key"]) - required
        assert not missing, f"{label}: node_key props {sorted(missing)} not in required_properties"


def test_node_provenance_allowed_within_enum():
    for label, spec in NODES.items():
        allowed = set(spec["provenance_allowed"])
        assert allowed, f"{label}: empty provenance_allowed"
        assert allowed <= PROV_ENUM, f"{label}: provenance_allowed {allowed - PROV_ENUM} outside enum"


def test_relationship_endpoints_are_defined_labels():
    for rtype, spec in RELS.items():
        assert spec["from"] in NODES, f"{rtype}: from-label {spec['from']!r} not a defined node"
        assert spec["to"] in NODES, f"{rtype}: to-label {spec['to']!r} not a defined node"


def test_relationship_provenance_allowed_within_enum():
    for rtype, spec in RELS.items():
        allowed = set(spec["provenance_allowed"])
        assert allowed and allowed <= PROV_ENUM, f"{rtype}: provenance_allowed {allowed} not within enum"


def test_bridge_and_zero_rows_without_edges_exist():
    assert "EXPORTS_MODULE" in RELS, "the bridge edge EXPORTS_MODULE must exist"
    for edge in SCHEMA["flagship_path"]["zero_rows_without"]:
        assert edge in RELS, f"flagship zero-rows-without edge {edge} is not defined"


def test_all_invariants_declared_with_unique_ids():
    invs = SCHEMA["validation_invariants"]["invariants"]
    ids = [i["id"] for i in invs]
    assert len(ids) == 17, f"expected 17 validation invariants, got {len(ids)}: {ids}"
    assert len(set(ids)) == 17, f"duplicate invariant ids: {ids}"
    assert "INV-FLOWS-TO" in ids, "the Tier-2 taint dataflow-edge invariant must be declared (gate G-TAINT-SCHEMA)"
    assert "INV-FAIL-CLOSED" in ids, "the fail-closed invariant must be declared"
    assert {"INV-PURL-MATCH-POS", "INV-PURL-MATCH-NEG"} <= set(ids), \
        "the purl-native both-polarity invariants must be declared"
    assert {"INV-PART-SERVICE", "INV-XSERVICE-PROV", "INV-XSERVICE-CAP", "INV-OBS-NOPROVEN"} <= set(ids), \
        "the Doc 21 universal-collector invariants must be declared (each with a gate)"
