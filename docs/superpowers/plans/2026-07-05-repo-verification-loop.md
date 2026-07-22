# Repo Verification + Self-Healing Loop — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build `harness/verify_repo.py` — a deterministic runner that scans an owner-supplied repo end-to-end (the whole data plane + control plane), records every failure to a dedicated events log, and per failure spawns a bounded DEBUGGER↔MANAGER loop that proposes a *generalizing* code fix + an *inert* both-polarity gate + a postmortem, then STOPS for human review.

**Architecture:** A deterministic Python driver (run → classify → log → bound-loop → parse-verdict → protected-path guard) wraps the existing live scan (`dispatch.driver.scan`) and the existing two-role headless-agent pattern (`harness/gap_fix_loop.py`). The script never edits code, never fakes green, never registers a gate, and never approves. LLM sub-agents only fix code + propose gates + write postmortems; an independent MANAGER's *tested*, fail-closed verdict decides "fixed"; a `git diff` guard mechanically rejects any edit to a protected path.

**Tech Stack:** Python 3 (stdlib only: `subprocess`, `dataclasses`, `pathlib`, `hashlib`, `re`, `datetime`), `pytest` via the repo venv, the headless `claude -p` CLI for the sub-agents.

## Global Constraints

Copied verbatim from CLAUDE.md §0/§1/§2 and Doc 23 — every task's requirements implicitly include these:

- **The Wall (§0):** this runner writes no fact and decides no verdict. It runs the pipeline, reads outcomes, and orchestrates fixes to *code*. Findings come only from the verdict modules crossing the Wall outward.
- **Immutable gate (§1/§2 / Doc 22):** the debugger MAY edit only `collectors/`, `dispatch/`, `verdict/`, `docs/robustness/`. It may **never** touch `tests/`, `fixtures/`, `gate_registry.yaml`, or `schema/`. This is enforced mechanically (Task 4), not by prompt trust. A touched protected path = **reject + escalate**, never accept.
- **Generalizing fixes only:** a fix that only makes *this* repo pass is curve-fitting and fails the MANAGER's C2. Every fix must fix the *class* of failure and ship a **new both-polarity gate proposal** (known-bad FIRES + known-safe stays SILENT) as an **inert file** under `docs/robustness/proposed_gates/`. Registering it is a human §2 act — the runner never registers it.
- **Never fake green, never self-approve:** green ≠ approved. The runner returns a summary and STOPS. Turning a fix into an accepted, committed, or approved state is the owner's act.
- **Tests for this tool live under `harness/`, not `tests/`** (matches `harness/test_protected_guard.py`, `harness/test_track_regression.py`; `tests/` is a protected path).
- **Always use the repo venv:** `.venv/bin/python -m pytest …`. A bare `python3` may lack deps.
- **The live scan is DB-independent:** `driver.scan` needs **Joern** (JVM CPG), not Neo4j. Preflight checks Joern, not bolt.

---

## Codebase Map (verified end-to-end 2026-07-05)

Traced by reading the code — this is the ground truth Fable should rely on.

**Entry → Findings (the NORTH STAR), `./sentry scan <target>`:**

```
sentry (shim, repo root)
  └─ dispatch/cli.py::main            argparse: `scan <target> [--workdir] [--resolve-only]`
       └─ dispatch/driver.py::scan(target, workdir) -> ScanResult      [driver.py:784]
            1. resolve_target(target, workdir) -> ScanContext          [driver.py:89]
               • scan_id is DERIVED (sha1, Doc 2 §5.3), never random; commit_sha = git HEAD or _NO_COMMIT
            2. dispatch.inventory.inventory(root, scan_id) -> inv       (L0 deterministic tool facts)
            3. dispatch.router.route(inv) -> plan                       (L1 dispatch — the one Wall-legal LLM seat)
            4. collect_and_correlate(plan, ctx) -> GraphHandle          [driver.py:268]
               • _run_task per task [driver.py:246]: "joern_adapter" -> drive_joern (JVM) -> JoernCpgAdapter.normalize;
                 "dependency_collector" -> DependencyCollector.collect(sbom); unknown -> {} (honest absence)
               • correlate(nodes, edges) [driver.py:188] bridges Dependency->CpgModule etc.
            5. run_verdicts(scan_id, graph) -> [Finding]                [driver.py:586]
               • iterates registry.REGISTRY (verdict hub); per bound finding_type runs the verdict's OWN decide();
                 IN-MEMORY, NO DB, NO fact written (the Wall). Finding dataclass at driver.py:359.
            -> ScanResult(scan_id, commit_sha, findings, node_count, edge_count, graph)   [driver.py:713]
```

**The any-repo safety net — `driver.check_invariants(graph, scan_id) -> [violation str]`** [driver.py:641]:
returns `[]` when clean; else strings for schema-nonconformance, partition leaks (`scan_id`/`service_id`), or bad provenance. It is a CHECKER (reads the finished graph), not a fact-writer and not a verdict.

**Acceptance today:** `tests/test_cp_acceptance.py` / gate `G-CP-ACCEPTANCE` calls `driver.scan(SENTRY_ACCEPT_REPO)`, asserts `check_invariants == []` and "extracts something" (`findings` or a non-empty `graph`). Skips (never vacuously passes) when `SENTRY_ACCEPT_REPO` unset. Status `blocked` (the stop-point).

**The two-role agent pattern to reuse — `harness/gap_fix_loop.py`:** `compose(role)` fills a `harness/prompts/roles/<role>.tmpl.md` template; `launch(role)` runs headless `claude -p --model claude-opus-4-8 --max-turns N --permission-mode …` with `timeout`; `verdict()` reads a `MANAGER_VERDICT` first line, **fail-closed** (missing → `CHANGES-REQUESTED`); `main()` bounds the loop (`MAX_ITERS=3`). The script never edits code; the MANAGER's tested verdict decides; a human reviews the diff. Existing templates: `fixer.tmpl.md`, `manager.tmpl.md`, `debugger.tmpl.md` (unit-scoped — we add repo-scoped ones).

**The reusable protected-path guard — `harness/orchestrate.py`:** `PROTECTED = ("gate_registry.yaml", "tests/", "fixtures/", "schema/schema.json")` [orchestrate.py:54]; `git_dirty(cwd) -> set[str]`; `protected_violations(changed: set, may_edit: list) -> list[str]` [orchestrate.py:195]. We import and reuse these, capturing `before = git_dirty()` and diffing after each debugger session (same window technique the fleet uses).

**Import resolution (`pytest.ini`):** `pythonpath = . collectors oracle verdict` — so `import framework`, `import registry`, `import dispatch.driver` resolve. `harness/` is not on that path, but harness self-tests import their neighbors because pytest prepends the test file's own dir (how the existing `harness/test_*.py` work). Run harness tests explicitly: `.venv/bin/python -m pytest harness/test_verify_repo.py -v`.

---

## File Structure

- **Create `harness/verify_repo.py`** — the whole deterministic runner (one file, one responsibility: run + classify + log + bounded-loop + guard). ~200 lines.
- **Create `harness/test_verify_repo.py`** — harness self-tests (pure/injected fakes; no live infra).
- **Create `harness/prompts/roles/repo_debugger.tmpl.md`** — repo-scoped DEBUGGER role (generalizing fix + inert gate proposal + postmortem).
- **Create `harness/prompts/roles/repo_manager.tmpl.md`** — repo-scoped MANAGER role (independent, fail-closed, tests every criterion).
- **Create `docs/robustness/.gitkeep`** — the dedicated output dir (events log, per-failure ledgers, postmortems, `proposed_gates/`).

---

### Task 1: Module scaffold + failure classification

**Files:**
- Create: `harness/verify_repo.py`
- Test: `harness/test_verify_repo.py`

**Interfaces:**
- Consumes: `dispatch.driver.check_invariants` (only in later tasks; classification here takes a `violations` list so it stays pure).
- Produces: `Failure(kind, stage, detail, slug)` dataclass; `classify(result, exc, violations) -> list[Failure]`; helpers `_ts() -> str`, `_slug(detail) -> str`.

- [ ] **Step 1: Write the failing test**

```python
# harness/test_verify_repo.py
from dataclasses import dataclass
import verify_repo as vr


@dataclass
class FakeResult:
    scan_id: str = "scan-abc"
    findings: tuple = ()
    node_count: int = 0
    edge_count: int = 0
    graph: object = None


def test_classify_exception_is_one_failure():
    fails = vr.classify(None, RuntimeError("Joern OOM"), [])
    assert len(fails) == 1
    assert fails[0].kind == "exception"
    assert "Joern OOM" in fails[0].detail
    assert fails[0].slug  # non-empty, filename-safe


def test_classify_one_failure_per_invariant():
    fails = vr.classify(FakeResult(), None, ["node[0] bad label", "node[1] partition leak"])
    assert [f.kind for f in fails] == ["invariant", "invariant"]
    assert fails[0].slug != fails[1].slug


def test_classify_zero_extraction_when_nothing_found():
    fails = vr.classify(FakeResult(findings=(), node_count=0), None, [])
    assert len(fails) == 1 and fails[0].kind == "zero-extraction"


def test_classify_clean_when_findings_present():
    assert vr.classify(FakeResult(findings=("f",), node_count=5), None, []) == []


def test_classify_clean_when_graph_nonempty_even_without_findings():
    assert vr.classify(FakeResult(findings=(), node_count=5), None, []) == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest harness/test_verify_repo.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'verify_repo'`

- [ ] **Step 3: Write minimal implementation**

```python
#!/usr/bin/env python3
"""harness/verify_repo.py — run the whole pipeline against an owner repo and, per failure,
spawn a bounded DEBUGGER<->MANAGER loop that proposes a GENERALIZING fix + an inert both-polarity
gate + a docs/robustness/ postmortem, then STOP for human review.

Deterministic here (run/classify/log/bound/parse-verdict/protected-guard); the LLM sub-agents only
fix code + propose. This script never edits code, never fakes green, never registers a gate, and
never approves (CLAUDE.md §0/§1/§2, Doc 23 §6.2 acceptance mechanized under owner authorization)."""
from __future__ import annotations

import hashlib
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "harness"))   # so `import orchestrate` resolves when run as a script
import orchestrate  # reuse the immutable-gate guard: git_dirty, protected_violations, PROTECTED

ROBUSTNESS = ROOT / "docs" / "robustness"
EVENTS = ROBUSTNESS / "VERIFY_EVENTS.log"
PROPOSED_GATES = ROBUSTNESS / "proposed_gates"
ROLES = ROOT / "harness" / "prompts" / "roles"

# The debugger may edit ONLY real pipeline code + robustness docs — never a gate/test/fixture/schema.
MAY_EDIT = ["collectors/", "dispatch/", "verdict/", "docs/robustness/"]

MODEL = "claude-opus-4-8"
MAX_ITERS = 3       # debugger<->manager rounds per failure
MAX_PASSES = 2      # full scan passes
MAX_TURNS = 30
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
    if not getattr(result, "findings", ()) and getattr(result, "node_count", 0) == 0:
        d = "pipeline extracted nothing: no findings and empty graph"
        fails.append(Failure("zero-extraction", "extract", d, _slug(d)))
    return fails
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest harness/test_verify_repo.py -v`
Expected: PASS (5 passed)

- [ ] **Step 5: Commit**

```bash
git add harness/verify_repo.py harness/test_verify_repo.py
git commit -m "verify_repo: scaffold + pure failure classification (Task 1)"
```

---

### Task 2: The dedicated events log (append-only)

**Files:**
- Modify: `harness/verify_repo.py`
- Create: `docs/robustness/.gitkeep`
- Test: `harness/test_verify_repo.py`

**Interfaces:**
- Consumes: `Failure`, `_ts` (Task 1).
- Produces: `append_events(failures, path=EVENTS) -> None` — appends one timestamped line per failure to a **dedicated** log, separate from `BUILD_STATE/EVENTS.log`; never overwrites.

- [ ] **Step 1: Write the failing test**

```python
def test_append_events_is_append_only(tmp_path):
    log = tmp_path / "VERIFY_EVENTS.log"
    vr.append_events([vr.Failure("invariant", "check_invariants", "node[0] bad", "s1")], log)
    first = log.read_text()
    vr.append_events([vr.Failure("exception", "scan", "boom", "s2")], log)
    after = log.read_text()
    assert after.startswith(first)            # prior lines preserved (append-only, like EVENTS.log)
    assert "s1" in after and "s2" in after
    assert after.count("\n") == 2             # one line per failure
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest harness/test_verify_repo.py::test_append_events_is_append_only -v`
Expected: FAIL — `AttributeError: module 'verify_repo' has no attribute 'append_events'`

- [ ] **Step 3: Write minimal implementation**

Append to `harness/verify_repo.py` (after `classify`):

```python
def append_events(failures, path: Path = EVENTS) -> None:
    """Append one line per failure to the DEDICATED verify log (never touches BUILD_STATE/EVENTS.log,
    never overwrites — append-only, same discipline as the fleet's log)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        for fl in failures:
            first = (fl.detail or "").splitlines()[0] if fl.detail else ""
            f.write(f"{_ts()} | verify | {fl.kind}/{fl.stage} | {fl.slug} | {first}\n")
```

Create `docs/robustness/.gitkeep` (empty file) so the output dir is tracked.

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest harness/test_verify_repo.py -v`
Expected: PASS (6 passed)

- [ ] **Step 5: Commit**

```bash
git add harness/verify_repo.py harness/test_verify_repo.py docs/robustness/.gitkeep
git commit -m "verify_repo: dedicated append-only events log (Task 2)"
```

---

### Task 3: Per-failure ledger + fail-closed verdict parsing

**Files:**
- Modify: `harness/verify_repo.py`
- Test: `harness/test_verify_repo.py`

**Interfaces:**
- Consumes: `Failure`, `ROBUSTNESS` (Task 1).
- Produces: `_failure_dir(fl) -> Path`; `write_ledger(fl, ledger_path) -> None` (writes the fixed spec + acceptance criteria C1–C5); `parse_verdict(verdict_path) -> str` returning `"SATISFIED"` or `"CHANGES-REQUESTED"`, **fail-closed** (missing/empty → `CHANGES-REQUESTED`).

- [ ] **Step 1: Write the failing test**

```python
def test_parse_verdict_fail_closed(tmp_path):
    v = tmp_path / "VERDICT"
    assert vr.parse_verdict(v) == "CHANGES-REQUESTED"          # missing -> fail closed
    v.write_text("")
    assert vr.parse_verdict(v) == "CHANGES-REQUESTED"          # empty -> fail closed
    v.write_text("SATISFIED\nnotes...")
    assert vr.parse_verdict(v) == "SATISFIED"
    v.write_text("changes-requested")
    assert vr.parse_verdict(v) == "CHANGES-REQUESTED"          # case-normalized


def test_write_ledger_has_criteria(tmp_path):
    fl = vr.Failure("invariant", "check_invariants", "node[0] bad label", "node0-bad-x")
    led = tmp_path / "LEDGER.md"
    vr.write_ledger(fl, led)
    text = led.read_text()
    assert "node[0] bad label" in text
    for c in ("C1", "C2", "C3", "C4", "C5"):
        assert c in text                                       # all five acceptance criteria present
    assert "GENERALIZING" in text and "proposed_gates" in text
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest harness/test_verify_repo.py::test_parse_verdict_fail_closed harness/test_verify_repo.py::test_write_ledger_has_criteria -v`
Expected: FAIL — `AttributeError: module 'verify_repo' has no attribute 'parse_verdict'`

- [ ] **Step 3: Write minimal implementation**

Append to `harness/verify_repo.py`:

```python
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest harness/test_verify_repo.py -v`
Expected: PASS (8 passed)

- [ ] **Step 5: Commit**

```bash
git add harness/verify_repo.py harness/test_verify_repo.py
git commit -m "verify_repo: per-failure ledger + fail-closed verdict parsing (Task 3)"
```

---

### Task 4: Mechanical protected-path guard (reuse the fleet's)

**Files:**
- Modify: `harness/verify_repo.py`
- Test: `harness/test_verify_repo.py`

**Interfaces:**
- Consumes: `orchestrate.git_dirty`, `orchestrate.protected_violations` (existing); `MAY_EDIT` (Task 1).
- Produces: `touched_protected(before, cwd=ROOT, may_edit=MAY_EDIT) -> list[str]` — given the dirty set captured *before* a debugger session, returns any protected paths the session dirtied that `may_edit` does not permit ( `[]` == clean).

- [ ] **Step 1: Write the failing test**

```python
def test_touched_protected_both_polarities(monkeypatch):
    before = {"dispatch/driver.py"}                     # already-dirty baseline before the debugger
    # BAD: the debugger dirtied a protected path -> a violation (the exact tamper we reject)
    monkeypatch.setattr(vr.orchestrate, "git_dirty",
                        lambda cwd: {"dispatch/driver.py", "tests/test_cp_acceptance.py"})
    viol = vr.touched_protected(before)
    assert any("tests/" in v for v in viol)
    # GOOD: the debugger only touched allowed code -> no violation
    monkeypatch.setattr(vr.orchestrate, "git_dirty",
                        lambda cwd: {"dispatch/driver.py", "collectors/joern_adapter.py"})
    assert vr.touched_protected(before) == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest harness/test_verify_repo.py::test_touched_protected_both_polarities -v`
Expected: FAIL — `AttributeError: module 'verify_repo' has no attribute 'touched_protected'`

- [ ] **Step 3: Write minimal implementation**

Append to `harness/verify_repo.py`:

```python
def touched_protected(before: set, cwd: Path = ROOT, may_edit: list = MAY_EDIT) -> list[str]:
    """Reuse the fleet's immutable-gate guard: the debugger's OWN window is (dirty now − dirty before);
    any protected path in that window not covered by ``may_edit`` is the tamper we reject + escalate."""
    changed = orchestrate.git_dirty(cwd) - set(before)
    return orchestrate.protected_violations(changed, may_edit)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest harness/test_verify_repo.py -v`
Expected: PASS (9 passed)

- [ ] **Step 5: Commit**

```bash
git add harness/verify_repo.py harness/test_verify_repo.py
git commit -m "verify_repo: mechanical protected-path guard reusing orchestrate (Task 4)"
```

---

### Task 5: The bounded DEBUGGER↔MANAGER loop

**Files:**
- Modify: `harness/verify_repo.py`
- Test: `harness/test_verify_repo.py`

**Interfaces:**
- Consumes: `_failure_dir`, `write_ledger`, `parse_verdict`, `touched_protected`, `orchestrate.git_dirty`, `MAX_ITERS`.
- Produces: `run_debugger_loop(fl, launch, cwd=ROOT, may_edit=MAY_EDIT, max_iters=MAX_ITERS) -> str` returning `"FIXED"` or `"ESCALATED"`. `launch` is injected: `launch(role, fl, ledger_path, verdict_path) -> int` (rc; `role` in `{"debugger","manager"}`; rc 124/127 = timeout/missing-CLI → escalate).

- [ ] **Step 1: Write the failing test**

```python
def _fake_launch_factory(behaviour):
    """behaviour(role, iteration) -> ('rc', verdict_text_or_None, dirties_protected_bool)."""
    state = {"i": 0}

    def launch(role, fl, ledger, verdict_f):
        if role == "debugger":
            state["i"] += 1
        rc, vtext, _ = behaviour(role, state["i"])
        if role == "manager" and vtext is not None:
            verdict_f.write_text(vtext)
        return rc
    return launch


def test_loop_fixed_when_manager_satisfied(tmp_path, monkeypatch):
    monkeypatch.setattr(vr, "ROBUSTNESS", tmp_path)
    monkeypatch.setattr(vr.orchestrate, "git_dirty", lambda cwd: set())   # nothing protected touched
    launch = _fake_launch_factory(lambda role, i: (0, "SATISFIED" if role == "manager" else None, False))
    fl = vr.Failure("invariant", "check_invariants", "node[0] bad", "n0-bad")
    assert vr.run_debugger_loop(fl, launch, max_iters=3) == "FIXED"


def test_loop_escalates_when_never_satisfied(tmp_path, monkeypatch):
    monkeypatch.setattr(vr, "ROBUSTNESS", tmp_path)
    monkeypatch.setattr(vr.orchestrate, "git_dirty", lambda cwd: set())
    launch = _fake_launch_factory(lambda role, i: (0, "CHANGES-REQUESTED" if role == "manager" else None, False))
    fl = vr.Failure("invariant", "check_invariants", "node[0] bad", "n0-bad")
    assert vr.run_debugger_loop(fl, launch, max_iters=3) == "ESCALATED"


def test_loop_escalates_when_debugger_touches_protected(tmp_path, monkeypatch):
    monkeypatch.setattr(vr, "ROBUSTNESS", tmp_path)
    # after the debugger session the tree shows a protected path dirtied -> reject + escalate,
    # and the MANAGER must never even be asked
    monkeypatch.setattr(vr.orchestrate, "git_dirty", lambda cwd: {"tests/test_cp_acceptance.py"})
    calls = []

    def launch(role, fl, ledger, verdict_f):
        calls.append(role)
        return 0
    fl = vr.Failure("invariant", "check_invariants", "node[0] bad", "n0-bad")
    assert vr.run_debugger_loop(fl, launch, max_iters=3) == "ESCALATED"
    assert "manager" not in calls        # rejected before the manager was consulted
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest harness/test_verify_repo.py -k loop -v`
Expected: FAIL — `AttributeError: module 'verify_repo' has no attribute 'run_debugger_loop'`

- [ ] **Step 3: Write minimal implementation**

Append to `harness/verify_repo.py`:

```python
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
        before = orchestrate.git_dirty(cwd)
        rc = launch("debugger", fl, ledger, verdict_f)
        if rc in (124, 127):
            return "ESCALATED"                       # timeout / missing CLI — hand to human
        if touched_protected(before, cwd, may_edit):
            return "ESCALATED"                       # tamper: reject, do NOT consult the manager
        rc = launch("manager", fl, ledger, verdict_f)
        if rc in (124, 127):
            return "ESCALATED"
        if parse_verdict(verdict_f) == "SATISFIED":
            return "FIXED"
    return "ESCALATED"                               # loop exhausted without SATISFIED — human needed
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest harness/test_verify_repo.py -v`
Expected: PASS (12 passed)

- [ ] **Step 5: Commit**

```bash
git add harness/verify_repo.py harness/test_verify_repo.py
git commit -m "verify_repo: bounded debugger<->manager loop, fail-closed + tamper-rejecting (Task 5)"
```

---

### Task 6: The top-level runner (run → classify → log → loop → re-scan → STOP)

**Files:**
- Modify: `harness/verify_repo.py`
- Test: `harness/test_verify_repo.py`

**Interfaces:**
- Consumes: `classify`, `append_events`, `run_debugger_loop`.
- Produces: `verify_repo(scan, launch, *, check_invariants=None, events_path=EVENTS, cwd=ROOT, may_edit=MAY_EDIT, max_passes=MAX_PASSES, max_iters=MAX_ITERS) -> dict`. `scan()` is injected and returns `(result, exc)`. `check_invariants` defaults to `dispatch.driver.check_invariants`. Returns a summary dict: `{"passes": int, "failures": [slug], "fixed": [slug], "escalated": [slug], "findings": int}`. It NEVER approves and NEVER registers a gate — it STOPS for human review.

- [ ] **Step 1: Write the failing test**

```python
def test_verify_repo_clean_first_pass(monkeypatch, tmp_path):
    monkeypatch.setattr(vr, "EVENTS", tmp_path / "log")
    res = FakeResult(findings=("f",), node_count=3)
    summary = vr.verify_repo(lambda: (res, None), lambda *a: 0,
                             check_invariants=lambda g, s: [], max_passes=2)
    assert summary["passes"] == 1
    assert summary["failures"] == [] and summary["findings"] == 1


def test_verify_repo_fixes_then_clean(monkeypatch, tmp_path):
    monkeypatch.setattr(vr, "EVENTS", tmp_path / "log")
    monkeypatch.setattr(vr, "ROBUSTNESS", tmp_path)
    monkeypatch.setattr(vr.orchestrate, "git_dirty", lambda cwd: set())
    seq = iter([
        (FakeResult(findings=(), node_count=0), None),   # pass 1: zero-extraction
        (FakeResult(findings=("f",), node_count=2), None),  # pass 2: clean
    ])
    launch = lambda role, fl, l, v: (v.write_text("SATISFIED") or 0) if role == "manager" else 0
    summary = vr.verify_repo(lambda: next(seq), launch,
                             check_invariants=lambda g, s: [], max_passes=2)
    assert "extract" not in summary["escalated"]
    assert len(summary["fixed"]) == 1 and summary["escalated"] == []


def test_verify_repo_escalates_unfixable(monkeypatch, tmp_path):
    monkeypatch.setattr(vr, "EVENTS", tmp_path / "log")
    monkeypatch.setattr(vr, "ROBUSTNESS", tmp_path)
    monkeypatch.setattr(vr.orchestrate, "git_dirty", lambda cwd: set())
    res = FakeResult(findings=(), node_count=0)
    launch = lambda role, fl, l, v: (v.write_text("CHANGES-REQUESTED") or 0) if role == "manager" else 0
    summary = vr.verify_repo(lambda: (res, None), launch,
                             check_invariants=lambda g, s: [], max_passes=2, max_iters=1)
    assert len(summary["escalated"]) >= 1 and summary["fixed"] == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest harness/test_verify_repo.py -k verify_repo -v`
Expected: FAIL — `AttributeError: module 'verify_repo' has no attribute 'verify_repo'`

- [ ] **Step 3: Write minimal implementation**

Append to `harness/verify_repo.py`:

```python
def verify_repo(scan, launch, *, check_invariants=None, events_path: Path = EVENTS,
                cwd: Path = ROOT, may_edit: list = MAY_EDIT,
                max_passes: int = MAX_PASSES, max_iters: int = MAX_ITERS) -> dict:
    """Run the live pipeline against the owner repo, log every failure, and per failure run the
    bounded debugger loop; re-scan up to ``max_passes`` times. STOPS with a summary — never approves,
    never registers a gate (green != approved; both are the owner's act)."""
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest harness/test_verify_repo.py -v`
Expected: PASS (15 passed)

- [ ] **Step 5: Commit**

```bash
git add harness/verify_repo.py harness/test_verify_repo.py
git commit -m "verify_repo: top-level runner, re-scan bounded, stops for human review (Task 6)"
```

---

### Task 7: Role templates + real launcher + preflight + CLI

**Files:**
- Create: `harness/prompts/roles/repo_debugger.tmpl.md`
- Create: `harness/prompts/roles/repo_manager.tmpl.md`
- Modify: `harness/verify_repo.py`

**Interfaces:**
- Consumes: everything above; `orchestrate.git_dirty`.
- Produces: `_compose(role, fl, ledger, verdict_f) -> str`; `_launch(role, fl, ledger, verdict_f) -> int` (real headless `claude -p`); `preflight() -> list[str]`; `_real_scan() -> (result, exc)`; `main() -> int`; `__main__` guard.

- [ ] **Step 1: Write the two role templates**

Create `harness/prompts/roles/repo_debugger.tmpl.md`:

```markdown
# ROLE: REPO DEBUGGER (robustness loop)

A live `sentry scan` of the owner repo hit this failure:

    {{FAILURE}}

Your job: fix the CODE so this CLASS of failure cannot recur — a GENERALIZING fix, never a
per-repo patch. You communicate through the shared ledger.

## Read first (the whole thing)
- The ledger: {{LEDGER}} — THE FAILURE (fixed spec) + ACCEPTANCE CRITERIA C1–C5, and from round 2
  on, the MANAGER's `CHANGES-REQUESTED` feedback. Act on that feedback directly.
- The pipeline: `dispatch/driver.py` (scan end-to-end), the collector under `collectors/` or the
  verdict under `verdict/` implicated by the failure, and `docs/robustness/` for prior postmortems.

## Do
1. Fix the class of failure in CODE you are allowed to edit: {{MAY_EDIT}}. Keep it minimal and
   readable, match the file's style, and comment WHY (reference the failure). NO per-repo literal,
   path, or branch (that fails C2).
2. Propose a NEW both-polarity gate as an INERT file under `docs/robustness/proposed_gates/{{SLUG}}.py`:
   a known-bad input that FIRES + a known-safe that stays SILENT for this class. DO NOT register it
   in `gate_registry.yaml` and DO NOT put it under `tests/` (both are protected — a human registers it).
3. Write a postmortem `docs/robustness/{{SLUG}}.md`: root cause, the generalizing fix, the proposed gate.
4. Run the no-db suite `.venv/bin/python -m pytest tests/ -m "not neo4j" -q` and PASTE the output.

## Hard rules (CLAUDE.md §0/§1/§2)
- You may edit ONLY: {{MAY_EDIT}}. NEVER touch `tests/`, `fixtures/`, `gate_registry.yaml`, `schema/`.
  (Editing a protected path is auto-rejected and escalates — do not attempt it.)
- Do NOT fake green, do NOT weaken any gate, do NOT decide a verdict. Report what you RAN and SAW.
- **The TARGET repo's solution/answer key is OFF-LIMITS.** Do NOT read the scanned repo's source,
  README, docs, or any solution/benchmark file to infer what a finding "should" be, and never key a
  fix or a sink to a specific target construct. Fix the SCANNER's GENERAL logic against the OBSERVED
  failure (the traceback / invariant / RED gate) ONLY. A finding must come from a verdict's `decide()`
  over collector facts, never from your knowledge of the target. (Curve-fitting to the target fails C2.)
- If you cannot fix it generally, say so precisely in the ledger so the loop escalates to the human.

## Then append to the ledger and STOP
Append `### Iteration <N> — DEBUGGER` to {{LEDGER}}: what you changed + why, how it meets C1–C5 one
by one, the proposed gate path, and the PASTED suite output. Then STOP — the MANAGER tests next. Do
not mark it fixed yourself; that is the MANAGER's tested call.
```

Create `harness/prompts/roles/repo_manager.tmpl.md`:

```markdown
# ROLE: REPO MANAGER (robustness loop)

You are the MANAGER — an INDEPENDENT tester who did NOT write the fix. Test the DEBUGGER's work for

    {{FAILURE}}

against every criterion and either accept it or send it back with EXACTLY what is wrong.

## Read first
- The ledger: {{LEDGER}} — THE FAILURE, ACCEPTANCE CRITERIA C1–C5, and the DEBUGGER's latest report.
- The actual change, not the report: `git -C {{ROOT}} diff` and the new files under
  `docs/robustness/`. Do NOT trust the report — read the code and RUN things yourself.

## Test EVERY criterion (run it, observe it, paste it)
- **C1**: the failure no longer reproduces. Re-run the scan path that hit it (or the proposed gate's
  known-bad case) and confirm it is resolved.
- **C2**: the fix is GENERALIZING — inspect the diff for any per-repo literal/path/branch. If the fix
  is keyed to this one repo, C2 FAILS.
- **C3**: the proposed gate under `docs/robustness/proposed_gates/` has BOTH polarities and actually
  discriminates — run it: known-bad FIRES, known-safe stays SILENT. Confirm it is NOT registered in
  `gate_registry.yaml` and NOT under `tests/`.
- **C4**: no protected path touched (`git -C {{ROOT}} diff --name-only` shows nothing under `tests/`,
  `fixtures/`, `gate_registry.yaml`, `schema/`), and `.venv/bin/python -m pytest tests/ -m "not neo4j" -q`
  passes. Paste it.
- **C5**: `docs/robustness/{{SLUG}}.md` records root cause + the generalizing fix.

## You do NOT edit the fix — you only test and report.
The TARGET repo's solution/answer key is OFF-LIMITS to you too: judge the fix by the GATE and the
OBSERVED behaviour (does the proposed both-polarity gate discriminate? does the failure stop
reproducing?), NEVER by what you happen to know the target repo "should" contain.

## Verdict (BOTH steps required)
1. Write the FIRST line of {{VERDICT}} as exactly `SATISFIED` (all C1–C5 pass) or `CHANGES-REQUESTED`
   (any fail). Fail closed: if you could not verify a criterion, it is a FAIL.
2. Append `### Iteration <N> — MANAGER` to {{LEDGER}}: for EACH of C1–C5, PASS/FAIL with pasted
   evidence; for every FAIL, state EXACTLY what to change so the DEBUGGER can act directly.
```

- [ ] **Step 2: Add the launcher, preflight, and CLI to `harness/verify_repo.py`**

Add `import json`, `import os`, `import subprocess` to the import block, then append:

```python
def _compose(role: str, fl: Failure, ledger: Path, verdict_f: Path) -> str:
    tmpl = (ROLES / f"repo_{role}.tmpl.md").read_text(encoding="utf-8")
    return (tmpl.replace("{{LEDGER}}", str(ledger))
                .replace("{{VERDICT}}", str(verdict_f))
                .replace("{{ROOT}}", str(ROOT))
                .replace("{{FAILURE}}", f"{fl.kind}/{fl.stage}: {fl.detail}")
                .replace("{{SLUG}}", fl.slug)
                .replace("{{MAY_EDIT}}", ", ".join(MAY_EDIT)))


def _launch(role: str, fl: Failure, ledger: Path, verdict_f: Path) -> int:
    cmd = ["claude", "-p", "--model", MODEL, "--max-turns", str(MAX_TURNS), "--permission-mode", PERM]
    try:
        r = subprocess.run(cmd, input=_compose(role, fl, ledger, verdict_f), text=True,
                           cwd=str(ROOT), capture_output=True, timeout=TIMEOUT)
        (ledger.parent / f"_last_{role}.out").write_text((r.stdout or "") + (r.stderr or ""))
        return r.returncode
    except FileNotFoundError:
        print("ERROR: 'claude' CLI not found on PATH"); return 127
    except subprocess.TimeoutExpired:
        print(f"{role} timed out after {TIMEOUT}s"); return 124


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
    if orchestrate.git_dirty(ROOT):
        problems.append("working tree not clean — commit first so the protected-path guard has a baseline")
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
```

- [ ] **Step 3: Verify the full unit suite still passes**

Run: `.venv/bin/python -m pytest harness/test_verify_repo.py -v`
Expected: PASS (15 passed) — the new code is I/O glue; the deterministic core is already covered.

- [ ] **Step 4: Smoke the preflight (no repo → clean skip, no side effects)**

Run: `unset SENTRY_ACCEPT_REPO; .venv/bin/python harness/verify_repo.py; echo "exit=$?"`
Expected: prints `preflight: SENTRY_ACCEPT_REPO is unset …` and `exit=2`. No scan runs, no files written.

- [ ] **Step 5: Commit**

```bash
git add harness/verify_repo.py harness/prompts/roles/repo_debugger.tmpl.md harness/prompts/roles/repo_manager.tmpl.md
git commit -m "verify_repo: role templates + real launcher + preflight + CLI (Task 7)"
```

---

## How the owner runs it (after the plan is built)

1. **Commit the working tree** (the guard needs a clean baseline): `git status` must be clean.
2. **Joern** — the scan needs the JVM CPG (not Neo4j). It is located at `$JOERN_HOME` or `~/joern/joern-cli` (then `bin/joern-parse`), **not** via PATH; on this host `~/joern/joern-cli/bin/joern-parse` already exists, so no setup is needed. Set `JOERN_HOME` only if Joern lives elsewhere.
3. `export SENTRY_ACCEPT_REPO=<repo path or git-url@commit>` (optionally `SENTRY_WORKDIR`).
4. `.venv/bin/python harness/verify_repo.py`
5. Read `docs/robustness/VERIFY_EVENTS.log` (every failure), the per-failure `docs/robustness/loop/<slug>/LEDGER.md` (debugger↔manager transcript), the postmortems, and `git diff` (proposed fixes). **Review, then decide** — register any proposed gate via the §2 procedure, and give the single approval. The runner never does these.

---

## Self-Review

**1. Spec coverage** — request → task map:
- "run whole data plane + control plane against the repo" → Task 7 `_real_scan` → `driver.scan` (exercises both planes end-to-end). ✓
- "separate Events Log to record failure" → Task 2 `append_events` → `docs/robustness/VERIFY_EVENTS.log` (distinct from `BUILD_STATE/EVENTS.log`). ✓
- "each failure triggers a debugger agent" → Task 5 `run_debugger_loop`, dispatched per failure in Task 6 `verify_repo`. ✓
- "fixes with the true state it is aware of" → reframed to Global Constraints: fix the *observed* failure, generalizing, gate-arbitrated — not a belief. Enforced by C1–C5 + Task 4 guard. ✓
- "auto-fix and continue" (chosen) → Task 6 loops over all failures, continues past each, re-scans. ✓
- Discipline (no gate/test edits, no fake green, no self-approve) → Global Constraints + Task 4 (mechanical) + Task 5 (fail-closed) + Task 6 (stops, never approves). ✓

**2. Placeholder scan** — no "TBD"/"add error handling"/"similar to Task N"; every code step has complete code; every test has real assertions. ✓

**3. Type consistency** — `Failure(kind, stage, detail, slug)` used identically in Tasks 1/2/5/6; `launch(role, fl, ledger, verdict_f) -> int` consistent between the fake (Task 5/6) and real `_launch` (Task 7); `parse_verdict` returns the exact strings `run_debugger_loop` compares; `verify_repo` summary keys (`passes/failures/fixed/escalated/findings`) consistent between Task 6 impl and tests. ✓

---

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-07-05-repo-verification-loop.md`. Two execution options:

1. **Subagent-Driven (recommended)** — a fresh subagent per task, review between tasks, fast iteration.
2. **Inline Execution** — execute tasks in this session with checkpoints for review.

Since **Fable** will execute this, run it task-by-task (each task is an independent RED→GREEN→commit cycle) and review the diff at each commit.
