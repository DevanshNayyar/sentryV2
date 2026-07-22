# cp.acceptance — Real-repo acceptance & hardening record (2026-07-08)

Executes Plan #6 (`docs/superpowers/plans/2026-07-07-gap6-acceptance-hardening.md`) and the
robustness-loop of CLAUDE.md §10. Goal: prove `sentry scan` runs cleanly (fail-closed, no
crashes, **honest degradation**) across a curated set of **real public repos spanning every
wired frontend**, and triage each surfaced failure into a **generalizing fix + an INERT
both-polarity proposed gate** under `docs/robustness/proposed_gates/`.

> **STOP for human review — nothing here is approved or registered.** The one proposed gate is
> inert (`docs/robustness/proposed_gates/…`, NOT in `gate_registry.yaml`, NOT under `tests/`).
> Registering it and approving this record are human §2 acts. This document only reports what was
> RUN and OBSERVED.

## How it was run (isolation)

- The owner working tree carried uncommitted WIP under **protected paths** (`tests/`,
  `fixtures/`, `service/`) that would (a) trip `verify_repo.preflight()`'s clean-tree guard and
  (b) make the loop's `touched_protected()` tamper-guard **falsely escalate every failure**. A
  first `git stash` was also popped by concurrent git activity mid-run (the branch had already
  shifted `scan-persistence`→`gap5-ui-integration`). So the whole acceptance run was isolated in
  a dedicated **git worktree** based on HEAD `087839a` (branch `verify-repo-acceptance`, `.venv`
  symlinked). The owner's main tree + WIP were never touched.
- Per repo: clone locally → `export SENTRY_ACCEPT_REPO=<path>` →
  `caffeinate -dimsu .venv/bin/python harness/verify_repo.py`. Live scan is DB-independent
  (`SENTRY_PERSIST` unset), so no Neo4j was needed.

## Curated repos (one small, real, non-adversarial app per wired frontend)

| Frontend | Repo | Commit | Source files |
|---|---|---|---|
| Python | `miguelgrinberg/microblog` (Flask) | `a975ef6` | 34 `.py` |
| JavaScript | `w3cj/express-api-starter` (Express) | `45958d0` | 8 `.js` |
| Java | `VulnerableApp-master` (Spring; existing owner target) | — | 137 `.java` |
| Ruby | `heroku/ruby-getting-started` (Rails) | `81caafb` | 37 `.rb` |
| C# | `gothinkster/aspnetcore-realworld-example-app` (ASP.NET) | `9feb3fb` | 75 `.cs` |
| Go | `golang/example` | `7f05d21` | 37 `.go` |

## Results — per-repo `verify_repo.py` summary

| Frontend | exit | passes | failures | findings | Outcome |
|---|---|---|---|---|---|
| Python | 0 | 1 | 0 | 0 | **clean** — survived; non-empty graph extracted, no finding, no crash |
| JavaScript | 0 | 1 | 0 | 0 | **clean** |
| Java | 0 | 1 | 0 | **2** | **clean** — real SQLi `reachable_tainted_sink` findings |
| Ruby | 0 | 1 | 0 | 0 | **clean** |
| C# | 0 | 1 | 0 | 0 | **clean** |
| Go | — | — | 1 | 0 | **1 failure → generalizing fix + inert gate (verified); now degrades cleanly** |

Five of six frontends passed clean on the first pass. Go surfaced one genuine robustness
failure, triaged below.

### `VERIFY_EVENTS.log` (the acceptance-run failure log)

```
2026-07-08T01:26:09Z | verify | exception/scan | runtimeerror-joern-parse-failed-rc-1-par-aa0c1e4c | RuntimeError: joern-parse failed (rc=1):
2026-07-08T01:55:11Z | verify | exception/scan | runtimeerror-joern-parse-failed-rc-1-par-aa0c1e4c | RuntimeError: joern-parse failed (rc=1):
```
(Both lines are the same Go failure — pass 1 and the pass-2 re-scan; the two 2026-07-05/06 lines
above them in the file are from a prior acceptance session, unrelated.)

## The one failure — triage (slug `runtimeerror-joern-parse-failed-rc-1-par-aa0c1e4c`)

**Observed:** a live scan of `golang/example` aborted with
`RuntimeError: joern-parse failed (rc=1)` — `gosrc2cpg` itself crashed
(`java.util.NoSuchElementException: None.get` inside Joern's `JoernParse.generateCpg`).

**Root cause (the CLASS, not the repo):** the router dispatches a `joern_adapter` task for any
language with a **wired** frontend (`_JOERN_FRONTEND_ID`). Whether that frontend can actually
parse a given repo is only known at **runtime**. The pipeline degraded the *static* case (a
language with **no** wired frontend → labeled `Observation` via `degrade_observations`) but had
**no** handling for the *runtime* case (a wired frontend that **crashes**) — so one service's
frontend crash propagated out of `_run_task` → `collect_and_correlate` → `scan` and **aborted
the whole scan**, discarding every other service's facts.

**Generalizing fix** (`dispatch/driver.py`, +44/−1; the runtime analog of the existing static
degrade): wrap `drive_joern` in `_run_task` with `try/except RuntimeError`; on a frontend crash,
degrade *that* service to a single labeled `Observation` (`kind: "frontend_parse_failed"`,
`provenance: "inferred"`, no fabricated `CpgMethod`) via a new `_ParseFailedCollector` that
mirrors `_DegradeCollector`. Catches **any** `RuntimeError` from **any** frontend — no `go`/
`gosrc` literal, no per-repo branch.

**Verification (C1–C5), run and observed this session:**
- **C1 — reproduce-gone:** re-running `driver.scan("golang/example")` now returns cleanly:
  `node_count=1 edge_count=0 findings=0`, label breakdown `{'Observation': 1}` (the single
  `frontend_parse_failed` marker). No `RuntimeError`.
- **C2 — generalizing:** the `except` keys on the exception type, not on Go; diff has no per-repo
  literal/path/branch.
- **C3 — inert both-polarity gate, discriminates:**
  `docs/robustness/proposed_gates/runtimeerror-joern-parse-failed-rc-1-par-aa0c1e4c.py`
  (`drive_joern` monkeypatched — no `go`/`gosrc` literal). On the fixed code: **2 passed**.
  **Falsified** by reverting the fix to pre-fix HEAD: known-bad `test_frontend_crash_degrades_not_aborts`
  went **RED** (the exact `RuntimeError` propagated) while known-safe
  `test_healthy_parse_does_not_degrade` stayed **GREEN** → the gate discriminates the fix. NOT
  registered, NOT under `tests/`.
- **C4 — no protected path, no regression:** diff touches only `dispatch/driver.py` +
  `docs/robustness/`. Runnable no-db suite: **339 passed, 2 skipped, 19 deselected** (see the
  pre-existing note below).
- **C5 — postmortem:** `docs/robustness/runtimeerror-joern-parse-failed-rc-1-par-aa0c1e4c.md`.

**Provenance of the fix (honesty, §8):** the harness's bounded `DEBUGGER↔MANAGER` loop *authored*
the fix + gate + postmortem correctly, but its headless `claude -p` sub-agents **could not
execute `.venv/bin/python`** in this environment ("interpreter execution is walled" — ledger
`_last_debugger.out`), so it could never self-verify; the MANAGER fail-closed to
`CHANGES-REQUESTED` and the pass-2 re-scan re-hit an intermediate version. **The verification
above (C1–C5, incl. the RED-on-revert falsification) was run by the primary agent**, which does
have interpreter access. The fix + gate are proven; only the loop's self-check was blocked.

## Pre-existing issue found (out of scope; NOT introduced here)

On branch `gap5-ui-integration` HEAD, the no-db suite has **2 collection errors** independent of
this work: `tests/test_scan_persist_wiring.py` and `tests/test_graph_persist_roundtrip_e2e.py`
do a bare `import driver` / `import driver as sentry_driver`, but `pytest.ini` `pythonpath` is
`. collectors oracle verdict` (no `dispatch`), so `import driver` raises `ModuleNotFoundError`.
Confirmed identical on the **pre-fix HEAD baseline** → pre-existing, likely a merge artifact
(should be `from dispatch import driver`). `tests/` is protected (a human §2 act to fix); flagged
here, not touched.

## Definition-of-done status

- ✅ `sentry scan` runs cleanly (fail-closed, no crash, honest degradation) across all six wired
  frontends — 5 clean on first pass; the 6th (Go) now degrades honestly after the fix.
- ✅ The one surfaced failure is logged to `VERIFY_EVENTS.log` and triaged into a **generalizing
  fix + an INERT both-polarity proposed gate** (falsified) + a postmortem.
- ✅ **Approved & closed 2026-07-09 (owner-approved §2)** — see Disposition below: the gate is
  registered as `G-DEGRADE-FRONTEND-CRASH`, the `driver.py` fix folded, and `cp.acceptance` marked
  green. (Recorded as `⏳ pending` on 2026-07-08 when this run was observed; the human §2 acts were
  done in a later session.)

## Artifacts (all on branch `verify-repo-acceptance`)

- `dispatch/driver.py` — the generalizing fix (`_ParseFailedCollector` + `try/except` in `_run_task`).
- `docs/robustness/proposed_gates/runtimeerror-joern-parse-failed-rc-1-par-aa0c1e4c.py` — inert both-polarity gate.
- `docs/robustness/runtimeerror-joern-parse-failed-rc-1-par-aa0c1e4c.md` — postmortem.
- `docs/robustness/loop/runtimeerror-…/` — ledger + sub-agent transcripts.
- `docs/robustness/VERIFY_EVENTS.log` — the append-only failure log.

## Disposition (2026-07-09 — owner-approved §2)

The owner reviewed this record and approved. The three §2 acts were carried out and
independently re-verified in this session (RED-on-defect falsification + no-db suite), then
committed together:

- **Registered** the inert gate as **`G-DEGRADE-FRONTEND-CRASH`** — `git mv`'d
  `docs/robustness/proposed_gates/runtimeerror-…aa0c1e4c.py` → `tests/test_frontend_crash_degrade.py`
  and added the entry to `gate_registry.yaml` (runtime analog of `G-CP-DEGRADE`, `INV-OBS-NOPROVEN`).
- **Folded** the generalizing `dispatch/driver.py` fix (`_ParseFailedCollector` + `try/except` in
  `_run_task`) — already on this branch; no per-repo literal.
- **Approved** — `BUILD_STATE/STATUS.yaml` `cp.acceptance: blocked → green`; `EVENTS.log` line added.

Re-verification (this session, primary agent — the loop's sub-agents remained interpreter-walled):
the registered gate is **2 passed** with the fix and **falsified RED-on-defect** (revert the fix →
known-bad `test_frontend_crash_degrades_not_aborts` goes RED, known-safe stays GREEN); runnable
no-db suite **339 passed / 2 skipped** (the 2 collection errors are the pre-existing, out-of-scope
bare-`import driver` issue, unrelated to this fix).
