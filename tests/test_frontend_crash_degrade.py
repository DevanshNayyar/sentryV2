"""GATE G-DEGRADE-FRONTEND-CRASH — class: a wired Joern frontend CRASHES at parse/export time.

Registered 2026-07-09 (owner-approved §2) from the real-repo acceptance run (Plan #6, gap6);
runtime analog of G-CP-DEGRADE (same INV-OBS-NOPROVEN). Robustness loop slug:
runtimeerror-joern-parse-failed-rc-1-par-aa0c1e4c

THE FAILURE (live `sentry scan`):
    RuntimeError: joern-parse failed (rc=1):
    ... language: `gosrc` ... java.util.NoSuchElementException: None.get

ROOT CAUSE / CLASS: the router dispatches a `joern_adapter` task for any service whose
language has a WIRED frontend (`dispatch/driver._JOERN_FRONTEND_ID`). But a wired frontend
can still CRASH at runtime on a legitimate repo (e.g. `gosrc2cpg` raising
`NoSuchElementException`) — a failure the STATIC router cannot foresee. `drive_joern` raises
RuntimeError on that crash, and pre-fix that RuntimeError propagated through `_run_task` ->
`collect_and_correlate`, ABORTING THE WHOLE SCAN — one unparseable service killed every
other service's facts. The generalizing fix degrades THAT service to a labeled Observation
(the runtime analog of the existing frontend-LESS `degrade_observations`), so the scan
survives and honestly records "a frontend could not parse this service".

BOTH POLARITIES (this file discriminates the fix; it does not curve-fit the target repo —
`drive_joern` is monkeypatched, no `go`/`gosrc` literal keys the assertion):
  * KNOWN-BAD input that FIRES on the defect — `drive_joern` raises a frontend-crash
    RuntimeError. Pre-fix `_run_task` re-raised (scan aborts). The fix must SWALLOW it into a
    single `frontend_parse_failed` Observation and NOT raise. Revert the try/except and this
    test goes RED (the RuntimeError propagates).
  * KNOWN-SAFE input that stays SILENT — `drive_joern` returns a normal (empty) export
    envelope. The degrade path must NOT fire: zero `frontend_parse_failed` Observations. This
    proves the fix degrades ONLY on a real frontend crash, never on a healthy parse.

Registered in gate_registry.yaml as G-DEGRADE-FRONTEND-CRASH. pytest.ini `pythonpath` puts the
repo root (`.`) on the path, so `from dispatch import driver` resolves.
"""
from __future__ import annotations

import pytest

from dispatch import driver
from dispatch.driver import ScanContext


def _kinds(batch, kind):
    """Every emitted Observation node of the given `kind` (order-independent)."""
    out = []
    for n in batch.get("nodes", []) or []:
        label = getattr(n, "label", None) or (n.get("label") if isinstance(n, dict) else None)
        props = getattr(n, "props", None) or (n.get("props") if isinstance(n, dict) else None) or {}
        if label == "Observation" and props.get("kind") == kind:
            out.append(props)
    return out


def _ctx(tmp_path):
    return ScanContext(scan_id="scan-x", commit_sha="0" * 40, root=str(tmp_path))


_TASK = {"collector": "joern_adapter", "service_id": "svc", "args": {"languages": ["go"]}}


def test_frontend_crash_degrades_not_aborts(tmp_path, monkeypatch):
    """KNOWN-BAD: a frontend crash (drive_joern RuntimeError) must be degraded to a single
    `frontend_parse_failed` Observation, NOT re-raised. RED if the try/except is reverted."""
    def _boom(*a, **k):
        raise RuntimeError(
            "joern-parse failed (rc=1):\n...java.util.NoSuchElementException: None.get")
    monkeypatch.setattr(driver, "drive_joern", _boom)

    batch = driver._run_task(_TASK, _ctx(tmp_path))          # must not raise

    obs = _kinds(batch, "frontend_parse_failed")
    assert len(obs) == 1, "a frontend crash must yield exactly one degrade Observation"
    # INV-OBS-NOPROVEN — the escape hatch never claims proof.
    assert obs[0].get("provenance") == "inferred"
    # Honest degrade: no phantom CpgMethod fabricated for the unparseable service (the Wall).
    labels = {getattr(n, "label", None) for n in batch.get("nodes", []) or []}
    assert "CpgMethod" not in labels


def test_healthy_parse_does_not_degrade(tmp_path, monkeypatch):
    """KNOWN-SAFE: a healthy parse (drive_joern returns a normal envelope) must NOT trip the
    degrade path — zero `frontend_parse_failed` Observations. Proves the fix degrades only on
    a real crash, not on every joern_adapter task."""
    monkeypatch.setattr(driver, "drive_joern", lambda *a, **k: {"nodes": [], "edges": []})

    batch = driver._run_task(_TASK, _ctx(tmp_path))

    assert _kinds(batch, "frontend_parse_failed") == [], \
        "a healthy parse must not emit a frontend_parse_failed Observation"
