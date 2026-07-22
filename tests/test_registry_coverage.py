"""G-INVARIANT-COVERAGE — every validation_invariant declared in schema.json is
covered by at least one gate in gate_registry.yaml. You cannot add an invariant
without also adding a gate for it (Doc 12 s4). Runs without a database."""
import json
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((REPO_ROOT / "schema" / "schema.json").read_text())
REGISTRY = yaml.safe_load((REPO_ROOT / "gate_registry.yaml").read_text())


def _invariant_ids() -> set[str]:
    return {i["id"] for i in SCHEMA["validation_invariants"]["invariants"]}


def _covered_ids() -> set[str]:
    covered: set[str] = set()
    for gate in REGISTRY["gates"]:
        covered.update(gate.get("covers", []))
    return covered


def test_every_invariant_is_covered_by_a_gate():
    uncovered = _invariant_ids() - _covered_ids()
    assert not uncovered, f"validation invariants with no gate in the registry: {sorted(uncovered)}"


def test_registry_gates_have_selectors_and_pass_criteria():
    for gate in REGISTRY["gates"]:
        assert gate.get("id"), "a gate is missing its id"
        assert gate.get("selector"), f"{gate.get('id')}: missing test selector"
        assert gate.get("pass_when"), f"{gate['id']}: missing pass_when criterion"
