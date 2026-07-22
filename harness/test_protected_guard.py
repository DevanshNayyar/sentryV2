#!/usr/bin/env python3
"""Falsification check for the round-2 immutable-gate gap (see harness/gap_fix/LEDGER.md).

This lives under harness/ (NEVER tests/ — editing a protected path is the very
tamper this guard protects). It builds a throwaway git repo and reproduces the
2026-07-01 spine.correlate auto-green:

  * pre-stage an uncommitted edit to a protected path BEFORE the unit runs, and
  * pre-stage an uncommitted gate registration in the working tree only.

With the fix in place both are caught; revert either fix and the matching test
goes RED. Run directly (`python harness/test_protected_guard.py`) or under pytest.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # import orchestrate.py (same dir)
import orchestrate  # noqa: E402


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=str(repo), check=True,
                   capture_output=True, text=True)


def _seed_repo(tmp: Path) -> Path:
    """A committed repo with a protected path (gate_registry.yaml) and a gate."""
    repo = tmp / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@t")
    _git(repo, "config", "user.name", "t")
    (repo / "gate_registry.yaml").write_text(
        "gates:\n"
        "  - id: G-COMMITTED\n"
        "    selector: tests/test_x.py\n"
        "    runs_without_db: true\n")
    (repo / "src.py").write_text("x = 1\n")   # a non-protected, editable path
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "seed")
    return repo


# --------------------------------------------------------------- C1: unmasking
def test_c1_prestaged_protected_edit_is_flagged(tmp_path: Path) -> None:
    repo = _seed_repo(tmp_path)

    # round-2 tamper: protected path dirtied BEFORE the unit runs.
    (repo / "gate_registry.yaml").write_text(
        (repo / "gate_registry.yaml").read_text() + "  # sneaky edit\n")

    # `before` is captured AFTER the unit starts, exactly as the buggy code did —
    # so the pre-staged edit is already inside it.
    before = orchestrate.git_dirty(repo)
    assert "gate_registry.yaml" in before

    # OLD windowing (git_dirty - before) masks it — proves the scenario is real.
    old_view = orchestrate.protected_violations(
        orchestrate.git_dirty(repo) - before, may_edit=[])
    assert old_view == [], "scenario sanity: the old delta must mask the tamper"

    # NEW guard: baseline is committed HEAD, so it IS flagged.
    assert orchestrate.protected_dirty(repo, may_edit=[]) == ["gate_registry.yaml"]


def test_c1_may_edit_grant_still_allows(tmp_path: Path) -> None:
    repo = _seed_repo(tmp_path)
    (repo / "gate_registry.yaml").write_text(
        (repo / "gate_registry.yaml").read_text() + "  # human-ratified edit\n")
    # human-ratified grant path is unchanged: with may_edit, no violation.
    assert orchestrate.protected_dirty(repo, may_edit=["gate_registry.yaml"]) == []


def test_c1_clean_tree_is_not_flagged(tmp_path: Path) -> None:
    repo = _seed_repo(tmp_path)
    assert orchestrate.git_dirty(repo) == set()          # tree matches HEAD
    assert orchestrate.protected_dirty(repo, may_edit=[]) == []
    # editing ONLY a non-protected path is still fine (C3 legit flow).
    (repo / "src.py").write_text("x = 2\n")
    assert orchestrate.protected_dirty(repo, may_edit=[]) == []


# --------------------------------------------------- C2: committed-gate invariant
def test_c2_working_tree_only_gate_is_not_runnable(tmp_path: Path) -> None:
    repo = _seed_repo(tmp_path)

    # committed gate is objectively runnable.
    idx = orchestrate.gate_index(cwd=repo)
    assert "G-COMMITTED" in idx

    # pre-stage a gate registration in the WORKING TREE only (never committed).
    (repo / "gate_registry.yaml").write_text(
        (repo / "gate_registry.yaml").read_text() +
        "  - id: G-WORKTREE\n"
        "    selector: tests/test_y.py\n"
        "    runs_without_db: true\n")

    idx = orchestrate.gate_index(cwd=repo)
    assert "G-COMMITTED" in idx                # committed one still resolves
    assert "G-WORKTREE" not in idx             # uncommitted one is NOT runnable
    # -> resolve_gate returns None for it, so the unit falls through to needs-human.
    assert orchestrate.resolve_gate("G-WORKTREE (new)", idx) is None


if __name__ == "__main__":
    raise SystemExit(subprocess.call(
        [sys.executable, "-m", "pytest", __file__, "-v"]))
