"""G-CP-INVARIANTS — the any-repo well-formedness suite (checkable WITHOUT ground truth).

The unit builds dispatch/driver.py::check_invariants(graph, scan_id) -> list[violations]. These are
the claims provable on ANY repo (Doc 23 §2): every node/edge schema-conformant + scan_id-partitioned
+ provenance-labeled; nothing unmapped silently dropped. Both polarities on the checker itself:
  * FIRE (clean passes): a well-formed graph yields zero violations.
  * SILENT->flagged (defect caught): an unpartitioned / provenance-less node yields >=1 violation —
    proving the checker can go RED (a checker that always returns [] certifies nothing).
Optionally, if SENTRY_ACCEPT_REPO is set, the same invariants are asserted over a live scan of that
repo. Falsify: make check_invariants always return [] -> the defect-caught assert goes RED. No DB.
RED until dispatch/driver.py::check_invariants exists.
"""
from __future__ import annotations

import os

from dispatch import driver  # RED until built

_SCAN = "s-inv"


def _wellformed():
    return driver.GraphHandle(
        nodes=[{"label": "CpgMethod", "props": {"full_name": "m", "name": "m", "cpg_type": "METHOD",
                                                 "scan_id": _SCAN, "provenance": "proven"}}],
        edges=[],
    )


def test_wellformed_graph_has_no_violations():
    assert driver.check_invariants(_wellformed(), _SCAN) == []


def test_unpartitioned_node_is_flagged():
    bad = driver.GraphHandle(
        nodes=[{"label": "CpgMethod", "props": {"full_name": "m", "provenance": "proven"}}],  # no scan_id
        edges=[],
    )
    assert driver.check_invariants(bad, _SCAN) != [], "an unpartitioned node must be flagged"


def test_provenanceless_node_is_flagged():
    bad = driver.GraphHandle(
        nodes=[{"label": "CpgMethod", "props": {"full_name": "m", "scan_id": _SCAN}}],  # no provenance
        edges=[],
    )
    assert driver.check_invariants(bad, _SCAN) != [], "a provenance-less node must be flagged"


def test_live_owner_repo_invariants_if_supplied():
    repo = os.environ.get("SENTRY_ACCEPT_REPO")
    if not repo:
        import pytest
        pytest.skip("no SENTRY_ACCEPT_REPO set (owner repo is supplied at acceptance time)")
    result = driver.scan(repo, workdir=os.environ.get("SENTRY_WORKDIR", "/tmp"))
    assert driver.check_invariants(result.graph, result.scan_id) == [], "owner-repo scan must satisfy all invariants"
