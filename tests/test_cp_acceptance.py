"""G-CP-ACCEPTANCE — the real 'working' bar: live owner-repo ingestion extracts something.

Terminal gate (Doc 23 §6.2). The owner supplies a repo at run time via SENTRY_ACCEPT_REPO; the whole
pipeline must trigger end-to-end and EXTRACT SOMETHING — >=1 Finding, or (on a clean repo) a
well-formed, fully-labeled graph with no crash and no silent drop. Any failure during ingestion is
closed in the run by the robustness loop (harness/gap_fix_loop.py) with a GENERALIZING fix + a
both-polarity gate + a docs/robustness/ postmortem — never per-repo hand-code.

This gate legitimately cannot run until the owner supplies the repo (it is the human-in-the-loop
terminal). It SKIPS (does not vacuously pass) when SENTRY_ACCEPT_REPO is unset; the fleet leaves
cp.acceptance not-green until the real acceptance run passes and the human approves.
RED until dispatch/driver.py::scan exists (and the owner repo is supplied).
"""
from __future__ import annotations

import os

import pytest

from dispatch import driver  # RED until built


def _repo():
    repo = os.environ.get("SENTRY_ACCEPT_REPO")
    if not repo:
        pytest.skip("owner repo supplied at acceptance time — set SENTRY_ACCEPT_REPO to run the acceptance gate")
    return repo


def test_pipeline_triggers_and_extracts_something():
    result = driver.scan(_repo(), workdir=os.environ.get("SENTRY_WORKDIR", "/tmp"))
    # well-formed + labeled + no silent drop (invariants hold on the unknown repo)
    assert driver.check_invariants(result.graph, result.scan_id) == []
    # extracts something: at least one Finding, OR a non-empty correlated graph on a clean repo
    extracted = bool(result.findings) or bool(result.graph.nodes)
    assert extracted, "the pipeline must extract something from the owner repo (findings or a graph)"
