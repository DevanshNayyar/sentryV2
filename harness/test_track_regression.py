#!/usr/bin/env python3
"""Falsification check for the cumulative track-regression feature (gap: shared-file
clobber across spine units — e.g. control_plane units 1/4/7/8 all edit dispatch/driver.py).

Lives under harness/ (NEVER tests/ — editing a protected path is tamper). It drives
orchestrate.track_regression with a simulated track and a controllable gate outcome:

  * clean:  every prior-green same-track gate passes            -> [] (no escalation)
  * regress: a prior-green same-track gate goes RED             -> that gate id (escalate)
  * scope:  a RED gate in ANOTHER track is NOT regression-checked -> [] (same-track only)

Remove the run_gate call inside track_regression (make it return [] always) and the
`regress` case goes RED — that is the feature being falsifiable. Run under pytest:
`.venv/bin/python -m pytest harness/test_track_regression.py -v`.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # import orchestrate.py (same dir)
import orchestrate as O  # noqa: E402


class _Cfg:
    neo4j = False


_UNITS = [
    {"id": "t.A", "track": "T", "gate": "G-A", "status": "green", "depends_on": []},
    {"id": "t.B", "track": "T", "gate": "G-B", "status": "green", "depends_on": ["t.A"]},
    {"id": "t.C", "track": "T", "gate": "G-C", "status": "building", "depends_on": ["t.B"]},
    {"id": "o.X", "track": "OTHER", "gate": "G-X", "status": "green", "depends_on": []},
]
_GIDX = {g: {"selector": g.lower(), "needs_db": False} for g in ("G-A", "G-B", "G-C", "G-X")}
_STATUS = {u["id"]: u["status"] for u in _UNITS}


def _wire(monkeypatch, failing_gate=None):
    monkeypatch.setattr(O, "backlog_units", lambda: _UNITS)
    monkeypatch.setattr(O, "live_status", lambda: _STATUS)

    def fake_run_gate(selector, cwd, nodb):
        fail = failing_gate is not None and _GIDX[failing_gate]["selector"] == selector
        return (not fail), "simulated"
    monkeypatch.setattr(O, "run_gate", fake_run_gate)


_CURRENT = _UNITS[2]  # t.C, the unit being built


def test_clean_no_regression(monkeypatch):
    _wire(monkeypatch, failing_gate=None)
    assert O.track_regression(_CURRENT, _GIDX, Path("."), _Cfg()) == []


def test_prior_green_regression_is_caught(monkeypatch):
    _wire(monkeypatch, failing_gate="G-B")  # building t.C clobbered t.B's code
    assert O.track_regression(_CURRENT, _GIDX, Path("."), _Cfg()) == ["G-B"]


def test_other_track_failure_is_not_flagged(monkeypatch):
    _wire(monkeypatch, failing_gate="G-X")  # a RED gate in a different track
    assert O.track_regression(_CURRENT, _GIDX, Path("."), _Cfg()) == []


def test_current_unit_own_gate_not_in_regression(monkeypatch):
    # G-C is the current unit's own gate — regression must not re-run it (it isn't green yet)
    _wire(monkeypatch, failing_gate="G-C")
    assert O.track_regression(_CURRENT, _GIDX, Path("."), _Cfg()) == []
