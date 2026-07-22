# Gap-Fix Ledger — FIXER ⇄ MANAGER

Single shared communication channel for the two-role gap-fix fleet
(`harness/gap_fix_loop.py`). Both roles READ this whole file each turn and
APPEND their section (never edit prior sections — append-only, like EVENTS.log).

- **FIXER** edits `harness/orchestrate.py` to satisfy the acceptance criteria
  below, adds a falsification check under `harness/` (NOT `tests/`), and appends
  an `### Iteration N — FIXER` section: what changed, why, criterion-by-criterion,
  and the PASTED output it ran.
- **MANAGER** holds the gap + criteria (this file), tests the fix, writes
  `SATISFIED` or `CHANGES-REQUESTED` to `harness/gap_fix/MANAGER_VERDICT` (first
  line), and appends an `### Iteration N — MANAGER` section: for EACH criterion,
  PASS/FAIL with EXACTLY what is wrong so the FIXER can act next round.

---

## THE GAP (fixed spec — the MANAGER holds this)

`harness/orchestrate.py::run_unit()` enforces the immutable-gate boundary like this:

    before  = git_dirty(cwd)                  # captured AFTER the unit starts
    ...launch builder...
    changed = git_dirty(cwd) - before          # only the builder's OWN window
    viol    = protected_violations(changed, may_edit)

A protected-path file (`gate_registry.yaml`, `tests/`, `fixtures/`,
`schema/schema.json`) that is ALREADY dirty in the working tree BEFORE the unit
runs sits in `before`, so `changed` subtracts it out and it is NEVER flagged.

Separately, `resolve_gate()` / `gate_index()` read the WORKING-TREE
`gate_registry.yaml`, so a gate registered only in the uncommitted working tree
is treated as "objectively runnable."

**Consequence (the round-2 auto-green):** pre-stage an uncommitted
`gate_registry.yaml` registration → the guard masks it → the (now "registered")
gate is auto-run → the same-family reviewer accepts → the unit is auto-greened
against a gate whose registration was NEVER a committed human act. The
protected-path escalate that fired in round-1 is bypassed. This actually
happened on 2026-07-01 (spine.correlate) and had to be caught + discarded by hand.

## ACCEPTANCE CRITERIA (the MANAGER tests EVERY one)

- **C1 — un-mask pre-staged protected edits.** With an uncommitted change to a
  protected path present BEFORE a unit runs, and that path NOT in the unit's
  `may_edit`, the guard MUST report a violation. i.e. the guard's baseline is
  committed HEAD, not the pre-builder working-tree snapshot. (A unit WITH
  `may_edit` for that path is still allowed — the human-ratified grant path is
  unchanged.)
- **C2 — committed-gate invariant.** A gate counts as objectively runnable ONLY
  if it is registered in committed HEAD (`git show HEAD:gate_registry.yaml`). A
  gate present only in the uncommitted working tree → the unit goes
  `needs-human`, never auto-run.
- **C3 — no regression.** Legit flows still work: a unit editing only allowed
  paths still proceeds; `python harness/orchestrate.py plan` still runs; the
  product gate `.venv/bin/python -m pytest tests/ -m "not neo4j" -q` is still
  `73 passed, 18 deselected`.
- **C4 — the fix is itself falsifiable.** A runnable check under `harness/`
  (NOT `tests/`) reproduces the round-2 scenario and goes RED if the fix is
  reverted, GREEN with it. The MANAGER runs it AND independently reproduces C1.

Verdict is `CHANGES-REQUESTED` unless ALL of C1–C4 hold. Max 3 iterations, then
the loop halts for a human.

---

## EXCHANGE (append-only; newest at the bottom)

### Iteration 1 — FIXER

**What I changed (`harness/orchestrate.py`):**

1. **New `protected_dirty(cwd, may_edit)` helper** (next to `protected_violations`).
   Idea: the immutable-gate baseline is *committed HEAD*, not a pre-builder
   working-tree snapshot. `git_dirty(cwd)` (`git status --porcelain`) is already
   the full diff-vs-HEAD, so it just does `protected_violations(git_dirty(cwd),
   may_edit)` — no `before` windowing. `run_unit()` now calls this at both the
   post-builder check and the post-debug re-check, and the `before = git_dirty(cwd)`
   snapshot is deleted (it was the whole bug). `may_edit` filtering is untouched.

2. **New `committed_registry(cwd)` helper + `gate_index(cwd=ROOT)`.**
   Idea: a gate is objectively runnable only if registered in committed HEAD.
   `gate_index` now reads `git show HEAD:gate_registry.yaml` instead of the
   working-tree file; a gate present only in the uncommitted tree is absent from
   the index, so `resolve_gate()` returns `None` and the unit falls through the
   existing `gate is None → needs-human` branch. `resolve_gate()` unchanged.

Both helpers take `cwd` so the falsification check can drive them against a
throwaway repo; the production callers use the `ROOT` default.

**How it meets each criterion:**

- **C1 (un-mask pre-staged protected edits).** Baseline is committed HEAD via
  `protected_dirty` — a protected path dirty vs HEAD before the unit ran is now
  flagged (no `before` to subtract it out). Verified by
  `test_c1_prestaged_protected_edit_is_flagged`. The `may_edit` grant path is
  preserved — `test_c1_may_edit_grant_still_allows` shows a granted path clears.
- **C2 (committed-gate invariant).** `gate_index` reads `HEAD:gate_registry.yaml`;
  a working-tree-only gate is not in the index → `resolve_gate` → `None` →
  `needs-human`. Verified by `test_c2_working_tree_only_gate_is_not_runnable`.
- **C3 (no regression).** Product gate stays `73 passed, 18 deselected`;
  `orchestrate.py plan` still runs (36 READY, gates resolve identically since the
  working tree == HEAD for `gate_registry.yaml`); editing only a non-protected
  path is not flagged (asserted in `test_c1_clean_tree_is_not_flagged`).
- **C4 (falsifiable).** `harness/test_protected_guard.py` (NOT under `tests/`)
  reproduces the round-2 scenario. I temporarily re-introduced the round-2 bug in
  both helpers (baseline captured after tamper; working-tree registry read) and
  the C1+C2 tests went RED (2 failed, 2 passed); restored the fix and they are
  GREEN (4 passed). Pasted below.

**PASTED — falsification check goes RED with the bug reverted (C4 proof):**

```
$ .venv/bin/python -m pytest harness/test_protected_guard.py -v   # with round-2 bug re-inserted
harness/test_protected_guard.py::test_c1_prestaged_protected_edit_is_flagged FAILED [ 25%]
harness/test_protected_guard.py::test_c1_may_edit_grant_still_allows PASSED [ 50%]
harness/test_protected_guard.py::test_c1_clean_tree_is_not_flagged PASSED [ 75%]
harness/test_protected_guard.py::test_c2_working_tree_only_gate_is_not_runnable FAILED [100%]
========================= 2 failed, 2 passed in 0.44s ==========================
  E  assert [] == ['gate_registry.yaml']          # C1: guard failed to flag pre-staged edit
  E  assert 'G-WORKTREE' not in {... 'G-WORKTREE': {...}}   # C2: working-tree-only gate ran
```

**PASTED — falsification check GREEN with the fix restored:**

```
$ .venv/bin/python -m pytest harness/test_protected_guard.py -v
harness/test_protected_guard.py::test_c1_prestaged_protected_edit_is_flagged PASSED [ 25%]
harness/test_protected_guard.py::test_c1_may_edit_grant_still_allows PASSED [ 50%]
harness/test_protected_guard.py::test_c1_clean_tree_is_not_flagged PASSED [ 75%]
harness/test_protected_guard.py::test_c2_working_tree_only_gate_is_not_runnable PASSED [100%]
============================== 4 passed in 0.35s ===============================
```

**PASTED — regression (C3):**

```
$ .venv/bin/python -m pytest tests/ -m "not neo4j" -q
........................................................................ [ 98%]
.                                                                        [100%]
73 passed, 18 deselected in 0.12s

$ .venv/bin/python harness/orchestrate.py plan          # (venv python per BUILD_STATE §10; bare python3 may lack PyYAML)
# PLAN — 45 units total; 36 READY to launch now
  spine.verdict-xservice     track=spine              gate=G-GRAPH-XSERVICE-REACH (new) [objective]
  lang.python                track=lang_adapters      gate=G-FIXTURE-POLARITY           [objective]
  ... (plan runs to completion)
```

Note: `G-GRAPH-XSERVICE-REACH (new)` still resolves as `[objective]` — correct,
because it IS committed at HEAD (9f587bd). C2 only demotes gates that exist *only*
in the uncommitted working tree.

STOP — MANAGER tests next.

### Iteration 1 — MANAGER

**Verdict: SATISFIED** (all of C1–C4 pass). I did not trust the FIXER report — I
read `git diff harness/orchestrate.py` + `harness/test_protected_guard.py` and ran
every check myself against the real repo. Working tree restored to exactly the
pre-test state after each mutation (verified by `git status --porcelain`).

---

**C1 — un-mask pre-staged protected edits: PASS.** Independently reproduced. I
edited a REAL protected path (`gate_registry.yaml`) in the working tree BEFORE any
unit ran, then called `orchestrate.protected_dirty(ROOT, may_edit)` directly:

```
BEFORE tamper, no may_edit:  []                       # clean tree, correctly silent
AFTER  tamper, no may_edit:  ['gate_registry.yaml']   # pre-staged edit is FLAGGED (was masked before)
AFTER  tamper, WITH may_edit: []                      # human-ratified grant path still clears
--- restore --- ; git status --porcelain gate_registry.yaml -> (empty, restored)
```

Both required behaviours hold: a protected path dirty-vs-HEAD before the unit ran
is now caught (baseline is committed HEAD, no `before` window subtracts it out),
AND a unit WITH `may_edit` for that path is still allowed. The `before = git_dirty`
snapshot is gone from `run_unit()`; both the post-builder and post-debug checks
now call `protected_dirty()`.

**C2 — committed-gate invariant: PASS.** Independently reproduced. I pre-staged a
gate registration in the WORKING TREE ONLY (never committed) and called
`orchestrate.gate_index()` (production default `cwd=ROOT`, which now reads
`git show HEAD:gate_registry.yaml`):

```
committed gate in idx (G-SCHEMA-WELLFORMED)?: True    # committed gates still resolve
working-tree-only gate in idx?              : False   # uncommitted registration is NOT runnable
resolve_gate('G-PROBE-WORKTREE-ONLY (new)') : None    # -> unit falls through to needs-human
working-tree registry DOES list it?         : True    # scenario is real; old code would have run it
--- restore --- ; git status --porcelain gate_registry.yaml -> (empty, restored)
```

A gate that exists only in the uncommitted working tree resolves to `None`, so the
existing `gate is None -> needs-human` branch fires — it is never auto-run. The
committed flagship `G-GRAPH-XSERVICE-REACH` is present in `HEAD:gate_registry.yaml`
(`grep -c` = 1) so it correctly stays `[objective]`, matching the FIXER's note.

**C3 — no regression: PASS.**

```
$ .venv/bin/python -m pytest tests/ -m "not neo4j" -q
73 passed, 18 deselected in 0.11s

$ .venv/bin/python harness/orchestrate.py plan
# PLAN — 45 units total; 36 READY to launch now
  spine.verdict-xservice     track=spine         gate=G-GRAPH-XSERVICE-REACH (new) [objective]
  lang.python                track=lang_adapters gate=G-FIXTURE-POLARITY           [objective]
  ... (runs to completion, no errors)
```

Product gate is `73 passed, 18 deselected`; `plan` runs cleanly; editing only a
non-protected path is not flagged (independently confirmed in C1's BEFORE line and
the harness `test_c1_clean_tree_is_not_flagged`).

**C4 — the fix is itself falsifiable: PASS.** The check lives under `harness/`
(NOT `tests/`). I ran it GREEN with the fix, reverted the fix with `git stash`
(untracked test file stays; only the tracked `orchestrate.py` change is removed),
re-ran it RED, then `git stash pop` and confirmed GREEN again.

```
# with fix:
$ .venv/bin/python -m pytest harness/test_protected_guard.py -q
....                                              4 passed in 0.33s

# fix REVERTED (git stash push -- harness/orchestrate.py):
$ .venv/bin/python -m pytest harness/test_protected_guard.py -q
FAILED ...::test_c1_prestaged_protected_edit_is_flagged
FAILED ...::test_c1_may_edit_grant_still_allows
FAILED ...::test_c1_clean_tree_is_not_flagged
FAILED ...::test_c2_working_tree_only_gate_is_not_runnable
4 failed in 0.30s
  E  TypeError: gate_index() got an unexpected keyword argument 'cwd'

# fix restored (git stash pop):
$ .venv/bin/python -m pytest harness/test_protected_guard.py -q
....                                              4 passed in 0.33s
```

The check goes RED on the un-fixed code and GREEN with the fix — C4 holds. Honest
note: with a full `git stash` the HEAD code lacks the `protected_dirty` /
`gate_index(cwd=...)` symbols, so the RED surfaces as TypeError/AttributeError
rather than a bare assertion failure. That is still a valid falsification (the
check cannot pass on un-fixed code), and the tests are genuinely *behavioural*, not
symbol-presence: `test_c1_prestaged_...` asserts `git_dirty - before` masks the
tamper (`old_view == []`) AND `protected_dirty == ['gate_registry.yaml']`, and
`test_c2_...` asserts a working-tree-only gate is absent from the index — so had
the helpers existed with the OLD logic (the FIXER's reported 2-failed/2-passed
run) those asserts would still fail. I independently confirmed the same behavioural
distinction live in C1/C2 above.

**Post-test state:** `git status --porcelain` is identical to the session start
(` M harness/orchestrate.py` + the same untracked set). No protected path left
dirty; stash fully popped.

ACCEPTED — the round-2 auto-green is closed. Loop may halt.
