#!/usr/bin/env python3
"""harness/verify_repo.py — run the whole pipeline against an owner repo and, per failure,
spawn a bounded DEBUGGER<->MANAGER loop that proposes a GENERALIZING fix + an inert both-polarity
gate + a docs/robustness/ postmortem, then STOP for human review.

Deterministic here (run/classify/log/bound/parse-verdict/protected-guard); the LLM sub-agents only
fix code + propose. This script never edits code, never fakes green, never registers a gate, and
never approves (CLAUDE.md §0/§1/§2, Doc 23 §6.2 acceptance mechanized under owner authorization)."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "harness"))   # so `import orchestrate` resolves when run as a script
# Mirror pytest.ini's `pythonpath = . collectors oracle verdict` — pytest adds these for the test
# suite, but script execution (`python harness/verify_repo.py`) does not, and the pipeline imports
# (`collectors.joern_adapter` -> bare `framework`, `dispatch.driver` -> `registry`) rely on them.
for _p in (ROOT, ROOT / "collectors", ROOT / "oracle", ROOT / "verdict"):
    sys.path.insert(0, str(_p))
import orchestrate  # reuse the immutable-gate guard: git_dirty, protected_violations, PROTECTED

ROBUSTNESS = ROOT / "docs" / "robustness"
EVENTS = ROBUSTNESS / "VERIFY_EVENTS.log"
PROPOSED_GATES = ROBUSTNESS / "proposed_gates"
ROLES = ROOT / "harness" / "prompts" / "roles"

# The debugger may edit ONLY real pipeline code + robustness docs — never a gate/test/fixture/schema.
MAY_EDIT = ["collectors/", "dispatch/", "verdict/", "docs/robustness/"]

# Both roles on OPUS (Fable-at-medium looped without ever finishing — it kept hitting max-turns
# before it could fix + gate + postmortem + report). Independence is preserved by SEPARATE sessions
# (different agents, same model); the manager is the arbiter and the dispute tiebreaker is the
# RE-RUN GATE + evidence, never persuasion.
DEBUGGER_MODEL = "claude-opus-4-8"
DEBUGGER_EFFORT = "high"
MANAGER_MODEL = "claude-opus-4-8"
MANAGER_EFFORT = "high"
MAX_ITERS = 3       # debugger<->manager rounds per failure (the dispute-resolution interaction budget)
MAX_PASSES = 2      # full scan passes
MAX_TURNS = 80      # raised from 30: both roles were exhausting "max turns (30)" before finishing the
                    # full fix→gate→postmortem→suite→ledger cycle, so nothing was ever recorded
TIMEOUT = 1800
PERM = "acceptEdits"


def _ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _slug(detail: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", (detail or "").lower()).strip("-")[:40].strip("-")
    h = hashlib.sha1((detail or "").encode("utf-8")).hexdigest()[:8]
    return f"{base or 'failure'}-{h}"


@dataclass(frozen=True)
class Failure:
    kind: str      # "exception" | "invariant" | "zero-extraction"
    stage: str
    detail: str
    slug: str


def classify(result, exc, violations) -> list[Failure]:
    """Turn one scan outcome into a list of distinct failures ([] == clean end-to-end).

    Pure: the caller supplies ``violations`` (from ``driver.check_invariants``) so this needs no
    live graph. An exception short-circuits (the pipeline never produced a graph to check)."""
    if exc is not None:
        d = f"{type(exc).__name__}: {exc}"
        return [Failure("exception", "scan", d, _slug(d))]
    fails: list[Failure] = [
        Failure("invariant", "check_invariants", v, _slug(v)) for v in (violations or [])
    ]
    # "extracts something" (Doc 23 §6.2): >=1 Finding OR a non-empty labeled graph.
    # Only when NO other failure was classified — zero-extraction means "nothing happened at all";
    # invariant violations already prove the pipeline ran and are the failures to fix first.
    if not fails and not getattr(result, "findings", ()) and getattr(result, "node_count", 0) == 0:
        d = "pipeline extracted nothing: no findings and empty graph"
        fails.append(Failure("zero-extraction", "extract", d, _slug(d)))
    return fails


def append_events(failures, path: Path = EVENTS) -> None:
    """Append one line per failure to the DEDICATED verify log (never touches BUILD_STATE/EVENTS.log,
    never overwrites — append-only, same discipline as the fleet's log)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        for fl in failures:
            first = (fl.detail or "").splitlines()[0] if fl.detail else ""
            f.write(f"{_ts()} | verify | {fl.kind}/{fl.stage} | {fl.slug} | {first}\n")


def _failure_dir(fl: Failure) -> Path:
    d = ROBUSTNESS / "loop" / fl.slug
    d.mkdir(parents=True, exist_ok=True)
    return d


def write_ledger(fl: Failure, ledger_path: Path) -> None:
    """Write the shared DEBUGGER<->MANAGER ledger for ONE failure: the fixed spec + the acceptance
    criteria the MANAGER holds. The debugger appends its report; the manager appends its verdict."""
    ledger_path.write_text(
        f"# Robustness Loop Ledger — {fl.slug}\n\n"
        "Shared channel for the two-role repo-robustness loop (`harness/verify_repo.py`). Both roles "
        "READ this whole file and APPEND their section (append-only; never edit prior sections).\n\n"
        "## THE FAILURE (observed on a live `sentry scan` — fixed spec)\n"
        f"- kind: {fl.kind}\n- stage: {fl.stage}\n- detail:\n\n```\n{fl.detail}\n```\n\n"
        "## ACCEPTANCE CRITERIA (the MANAGER holds these; ALL must pass for SATISFIED)\n"
        "- **C1**: the observed failure no longer reproduces on a fresh `sentry scan` of the repo.\n"
        "- **C2**: the fix is GENERALIZING — it fixes the CLASS of failure, with NO per-repo literal,\n"
        "  path, or branch. A fix that only makes this one repo pass FAILS C2.\n"
        "- **C3**: a NEW both-polarity gate is PROPOSED as an INERT file under\n"
        "  `docs/robustness/proposed_gates/` — a known-bad input that FIRES + a known-safe that stays\n"
        "  SILENT. It is NOT registered in `gate_registry.yaml` (that is a human §2 act).\n"
        "- **C4**: NO protected path touched (`tests/`, `fixtures/`, `gate_registry.yaml`, `schema/`),\n"
        "  and `.venv/bin/python -m pytest tests/ -m \"not neo4j\" -q` still passes.\n"
        "- **C5**: a `docs/robustness/<slug>.md` postmortem records root cause + the generalizing fix.\n\n"
        "---\n",
        encoding="utf-8")


def parse_verdict(verdict_path: Path) -> str:
    """First line of the MANAGER verdict, normalized. FAIL CLOSED: missing/empty == not accepted."""
    if not verdict_path.exists():
        return "CHANGES-REQUESTED"
    txt = verdict_path.read_text(encoding="utf-8").strip()
    if not txt:
        return "CHANGES-REQUESTED"
    first = txt.splitlines()[0].strip().upper()
    return "SATISFIED" if first.startswith("SATISFIED") else "CHANGES-REQUESTED"


def touched_protected(before: set, cwd: Path = ROOT, may_edit: list = MAY_EDIT) -> list[str]:
    """Reuse the fleet's immutable-gate guard: the debugger's OWN window is (dirty now − dirty before);
    any protected path in that window not covered by ``may_edit`` is the tamper we reject + escalate."""
    changed = orchestrate.git_dirty(cwd) - set(before)
    return orchestrate.protected_violations(changed, may_edit)


def run_debugger_loop(fl: Failure, launch, cwd: Path = ROOT,
                      may_edit: list = MAY_EDIT, max_iters: int = MAX_ITERS) -> str:
    """Bounded DEBUGGER<->MANAGER loop for ONE failure. DEBUGGER proposes a generalizing fix + an
    inert gate + a postmortem; the protected-path guard rejects any tamper; an INDEPENDENT MANAGER
    tests it (fail-closed). Returns 'FIXED' (manager SATISFIED) or 'ESCALATED'. This function never
    edits code and never decides 'fixed' itself — the MANAGER's tested verdict does."""
    d = _failure_dir(fl)
    ledger, verdict_f = d / "LEDGER.md", d / "VERDICT"
    write_ledger(fl, ledger)
    for _ in range(1, max_iters + 1):
        if verdict_f.exists():
            verdict_f.unlink()                       # clear stale verdict before this round
        rc = launch("debugger", fl, ledger, verdict_f)
        if rc in (124, 127):
            return "ESCALATED"                       # timeout / missing CLI — hand to human
        # preflight() demands a clean tree at start, so ANY dirty protected path — whenever it
        # appeared — is tamper. Empty baseline == no masking window, strictly fail-closed.
        if touched_protected(set(), cwd, may_edit):
            return "ESCALATED"                       # tamper: reject, do NOT consult the manager
        rc = launch("manager", fl, ledger, verdict_f)
        if rc in (124, 127):
            return "ESCALATED"
        if parse_verdict(verdict_f) == "SATISFIED":
            return "FIXED"
    return "ESCALATED"                               # loop exhausted without SATISFIED — human needed


def verify_repo(scan, launch, *, check_invariants=None, events_path: Path | None = None,
                cwd: Path = ROOT, may_edit: list = MAY_EDIT,
                max_passes: int = MAX_PASSES, max_iters: int = MAX_ITERS) -> dict:
    """Run the live pipeline against the owner repo, log every failure, and per failure run the
    bounded debugger loop; re-scan up to ``max_passes`` times. STOPS with a summary — never approves,
    never registers a gate (green != approved; both are the owner's act)."""
    if events_path is None:
        events_path = EVENTS                             # late-bound so tests can monkeypatch EVENTS
    if check_invariants is None:
        from dispatch.driver import check_invariants as check_invariants  # real default
    summary = {"passes": 0, "failures": [], "fixed": [], "escalated": [], "findings": 0}
    for p in range(1, max_passes + 1):
        summary["passes"] = p
        result, exc = scan()
        violations = check_invariants(result.graph, result.scan_id) if (result is not None and exc is None) else []
        fails = classify(result, exc, violations)
        if not fails:
            summary["findings"] = len(getattr(result, "findings", ()) or ())
            return summary                                   # clean end-to-end — done
        append_events(fails, events_path)
        for fl in fails:
            summary["failures"].append(fl.slug)
            outcome = run_debugger_loop(fl, launch, cwd, may_edit, max_iters)
            (summary["fixed"] if outcome == "FIXED" else summary["escalated"]).append(fl.slug)
        # loop back: re-scan to confirm the fixes actually closed the failures end-to-end
    return summary                                           # STOP: human reviews diffs + proposed gates


def _compose(role: str, fl: Failure, ledger: Path, verdict_f: Path) -> str:
    tmpl = (ROLES / f"repo_{role}.tmpl.md").read_text(encoding="utf-8")
    return (tmpl.replace("{{LEDGER}}", str(ledger))
                .replace("{{VERDICT}}", str(verdict_f))
                .replace("{{ROOT}}", str(ROOT))
                .replace("{{FAILURE}}", f"{fl.kind}/{fl.stage}: {fl.detail}")
                .replace("{{SLUG}}", fl.slug)
                .replace("{{MAY_EDIT}}", ", ".join(MAY_EDIT)))


def _launch(role: str, fl: Failure, ledger: Path, verdict_f: Path) -> int:
    model, effort = ((DEBUGGER_MODEL, DEBUGGER_EFFORT) if role == "debugger"
                     else (MANAGER_MODEL, MANAGER_EFFORT))
    cmd = ["claude", "-p", "--model", model, "--effort", effort,
           "--max-turns", str(MAX_TURNS), "--permission-mode", PERM]
    try:
        r = subprocess.run(cmd, input=_compose(role, fl, ledger, verdict_f), text=True,
                           cwd=str(ROOT), capture_output=True, timeout=TIMEOUT)
        (ledger.parent / f"_last_{role}.out").write_text((r.stdout or "") + (r.stderr or ""))
        return r.returncode
    except FileNotFoundError:
        print("ERROR: 'claude' CLI not found on PATH")
        return 127
    except subprocess.TimeoutExpired:
        print(f"{role} timed out after {TIMEOUT}s")
        return 124


def preflight() -> list[str]:
    """Owner-supplied repo + Joern (the live CPG) + a clean tree (the guard needs a baseline).
    The live scan is DB-INDEPENDENT: run_verdicts computes findings in-memory, so no Neo4j needed.
    Joern is located the SAME way drive_joern does — JOERN_HOME or ~/joern/joern-cli, then bin/ —
    NOT via PATH (drive_joern never uses PATH; a `shutil.which` check would disagree with the code)."""
    from collectors.joern_adapter import _joern_home
    problems: list[str] = []
    if not os.environ.get("SENTRY_ACCEPT_REPO"):
        problems.append("SENTRY_ACCEPT_REPO is unset (owner supplies the repo)")
    jc = _joern_home()
    if not (jc / "bin" / "joern-parse").exists() or not (jc / "bin" / "joern-export").exists():
        problems.append(f"Joern CLI not found under {jc} (set JOERN_HOME) — the live CPG needs joern-parse/joern-export")
    # The guard needs a clean CODE baseline, but the runner's OWN output dir (docs/robustness/ — in
    # MAY_EDIT) fills with logs/ledgers each run; those must not block the NEXT run's preflight.
    code_dirty = {p for p in orchestrate.git_dirty(ROOT) if not p.startswith("docs/robustness/")}
    if code_dirty:
        problems.append(f"working tree not clean — commit/reset first so the protected-path guard has a baseline: {sorted(code_dirty)}")
    return problems


def _real_scan():
    from dispatch import driver
    repo = os.environ["SENTRY_ACCEPT_REPO"]
    try:
        return driver.scan(repo, workdir=os.environ.get("SENTRY_WORKDIR", "/tmp")), None
    except Exception as exc:                       # fail closed: the exception IS the failure to fix
        return None, exc


def main() -> int:
    problems = preflight()
    if problems:
        for p in problems:
            print(f"preflight: {p}", file=sys.stderr)
        return 2
    summary = verify_repo(_real_scan, _launch)
    print(json.dumps(summary, indent=2))
    # STOP for human review of diffs + proposed gates. Never approve, never register a gate.
    if summary["escalated"]:
        return 1                                   # human attention required
    return 0 if not summary["failures"] else 1     # 0 = clean first pass; 1 = fixes applied, review them


if __name__ == "__main__":
    raise SystemExit(main())
