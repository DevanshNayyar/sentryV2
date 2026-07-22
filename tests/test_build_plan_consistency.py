"""Ties Doc 17 (build_plan.yaml) to Doc 12 (gate_registry.yaml): every gate a
phase names must exist in the registry, and phases must form a valid DAG with a
single flagship milestone. Runs without a database. This is the gate on the
build plan itself — you cannot name a phase gate that doesn't exist."""
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]


def _plan():
    return yaml.safe_load((REPO_ROOT / "build_plan.yaml").read_text())


def _registry():
    return yaml.safe_load((REPO_ROOT / "gate_registry.yaml").read_text())


def test_every_phase_gate_exists_in_registry():
    registry_ids = {g["id"] for g in _registry()["gates"]}
    for ph in _plan()["phases"]:
        for gid in ph["gate"]["ids"]:
            assert gid in registry_ids, f"phase {ph['id']} names unknown gate {gid}"


def test_phase_dependencies_reference_real_phases():
    phases = _plan()["phases"]
    ids = {p["id"] for p in phases}
    for p in phases:
        for dep in p.get("depends_on", []):
            assert dep in ids, f"phase {p['id']} depends on unknown phase {dep}"


def test_dependencies_are_acyclic_and_precede():
    phases = _plan()["phases"]
    order = {p["id"]: i for i, p in enumerate(phases)}
    for p in phases:
        for dep in p.get("depends_on", []):
            assert order[dep] < order[p["id"]], f"{p['id']} depends on later phase {dep}"


def test_exactly_one_flagship_milestone():
    milestones = [p for p in _plan()["phases"] if p.get("milestone")]
    assert len(milestones) == 1, "there must be exactly one flagship milestone phase"
    assert milestones[0]["id"] == "P5"


# --- build-plan status tracking (CLAUDE.md §1 gate-closing ritual) ---------
# build_plan.yaml is the single source of "where we are": a current_phase pointer
# and a per-phase status. These gates keep that bookkeeping honest so a fresh
# session can trust it. They do NOT replace human approval — they only assert the
# recorded state is well-formed.

_VALID_STATUSES = {"approved", "active", "pending"}


def test_current_phase_points_to_a_real_phase():
    plan = _plan()
    assert "current_phase" in plan, "build_plan.yaml must declare current_phase (the ritual pointer)"
    ids = {p["id"] for p in plan["phases"]}
    assert plan["current_phase"] in ids, f"current_phase {plan['current_phase']!r} is not a defined phase"


def test_every_phase_has_a_valid_status():
    for p in _plan()["phases"]:
        assert p.get("status") in _VALID_STATUSES, (
            f"phase {p['id']} has status {p.get('status')!r}, not one of {sorted(_VALID_STATUSES)}")


def test_approved_phases_carry_commit_and_date():
    for p in _plan()["phases"]:
        if p.get("status") == "approved":
            assert p.get("approved_commit"), f"approved phase {p['id']} missing approved_commit"
            assert p.get("approved_date"), f"approved phase {p['id']} missing approved_date"


def test_at_most_one_active_phase_and_it_is_current():
    plan = _plan()
    active = [p["id"] for p in plan["phases"] if p.get("status") == "active"]
    assert len(active) <= 1, f"at most one phase may be active, got {active}"
    by_id = {p["id"]: p for p in plan["phases"]}
    cur = plan["current_phase"]
    if active:
        assert active == [cur], f"the active phase {active} must equal current_phase {cur!r}"
    else:
        # no active phase => the plan is complete; current_phase points at an approved phase
        assert by_id[cur].get("status") == "approved", (
            f"with no active phase, current_phase {cur!r} must be approved (plan complete)")
