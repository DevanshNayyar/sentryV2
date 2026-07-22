#!/usr/bin/env python3
"""harness/gap_fix_loop.py — a two-role FIXER<->MANAGER fleet with a shared doc.

A DIFFERENT fleet from orchestrate.py: instead of builder/gate/reviewer over the
BACKLOG, this is a bounded FIXER<->MANAGER loop to close ONE well-specified gap,
communicating through a single doc (harness/gap_fix/LEDGER.md).

Per iteration:
  FIXER   (headless `claude -p`) edits harness/orchestrate.py to meet the
          ledger's acceptance criteria + appends its report to the ledger.
  MANAGER (headless `claude -p`, independent) tests the fix against EVERY
          criterion, writes SATISFIED|CHANGES-REQUESTED to MANAGER_VERDICT, and
          appends a criterion-by-criterion verdict to the ledger.
  SATISFIED -> done. Otherwise the FIXER reads the MANAGER's feedback from the
  ledger next iteration.

Deterministic here: the loop bound + verdict parsing. The LLMs do only fix/test.
This SCRIPT never edits code and never decides the gap is closed on its own — the
MANAGER's tested verdict does, and a human reviews the diff before any commit.

Usage:  python harness/gap_fix_loop.py
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GAP = ROOT / "harness" / "gap_fix"
LEDGER = GAP / "LEDGER.md"
VERDICT_F = GAP / "MANAGER_VERDICT"
ROLES = ROOT / "harness" / "prompts" / "roles"

MODEL = "claude-opus-4-8"
MAX_ITERS = 3
MAX_TURNS = 30
TIMEOUT = 900                 # 15 min per agent session
PERM = "bypassPermissions"    # headless agents must run pytest/git without prompts


def compose(role: str) -> str:
    tmpl = (ROLES / f"{role}.tmpl.md").read_text()
    return (tmpl.replace("{{LEDGER}}", str(LEDGER))
                .replace("{{VERDICT}}", str(VERDICT_F))
                .replace("{{ROOT}}", str(ROOT)))


def launch(role: str) -> int:
    cmd = ["claude", "-p", "--model", MODEL,
           "--max-turns", str(MAX_TURNS), "--permission-mode", PERM]
    try:
        r = subprocess.run(cmd, input=compose(role), text=True, cwd=str(ROOT),
                           capture_output=True, timeout=TIMEOUT)
        (GAP / f"_last_{role}.out").write_text((r.stdout or "") + (r.stderr or ""))
        return r.returncode
    except FileNotFoundError:
        print("ERROR: 'claude' CLI not found on PATH"); return 127
    except subprocess.TimeoutExpired:
        print(f"{role} timed out after {TIMEOUT}s"); return 124


def verdict() -> str:
    if not VERDICT_F.exists():
        return "CHANGES-REQUESTED"          # fail closed: no verdict == not accepted
    return VERDICT_F.read_text().strip().splitlines()[0].strip().upper()


def main() -> int:
    if not LEDGER.exists():
        print(f"ERROR: ledger missing at {LEDGER}"); return 2
    for i in range(1, MAX_ITERS + 1):
        print(f"\n===== iteration {i}/{MAX_ITERS} =====", flush=True)
        if VERDICT_F.exists():
            VERDICT_F.unlink()              # clear stale verdict before this round
        print(f"[{i}] FIXER ...", flush=True)
        rc = launch("fixer")
        if rc in (124, 127):
            return rc
        print(f"[{i}] MANAGER ...", flush=True)
        rc = launch("manager")
        if rc in (124, 127):
            return rc
        v = verdict()
        print(f"[{i}] MANAGER verdict: {v}", flush=True)
        if v.startswith("SATISFIED"):
            print("\nGAP FIXED — manager SATISFIED. Human: review the diff, then commit.")
            return 0
    print(f"\nloop exhausted after {MAX_ITERS} iterations without SATISFIED — human needed.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
