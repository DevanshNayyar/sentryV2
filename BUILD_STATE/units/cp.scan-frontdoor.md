# Unit cp.scan-frontdoor — build record

**Track:** control_plane · **Gate:** G-CP-FRONTDOOR (`tests/test_cp_scan_frontdoor.py`) · **no-db**
**Task (Doc 23 Task 1):** `sentry` CLI + `driver.resolve_target`: a local repo path or
`git-url@commit` → deterministic `ScanContext{scan_id, commit_sha, root}`.

## Files touched (CODE ONLY — no tests/fixtures/gate/schema edited)
- `dispatch/__init__.py` — package marker for the scan front door.
- `dispatch/driver.py` — `ScanContext` dataclass (frozen) + `resolve_target(target, workdir)`.
  - `scan_id = sha1("target|commit_sha")` (Doc 2 §5.3 deterministic identity, never random).
  - Local path → `root`=abspath, `commit_sha`=git HEAD there, or `_NO_COMMIT` sentinel
    (`"0"*40`) when it is not a git checkout (still deterministic).
  - `git-url@commit` (immutable pin, 7–40 hex) → `commit_sha`=that commit, `root`=deterministic
    clone path under `workdir` (the clone itself is a later layer's job).
  - Fail-closed: non-existent path / non-dir / unpinned-or-unresolvable ref raises `ValueError`
    **before** any `scan_id` is computed → no partial context.
- `dispatch/cli.py` — `sentry scan <target>` → resolve → print `{scan_id, commit_sha, root}`;
  on failure prints to stderr, exit 2, no partial output.
- `sentry` — thin repo-root executable shim → `dispatch.cli.main`.

**Wall / Seam compliance:** this unit writes NO graph fact and NO verdict — it only fixes the
scan identity. `framework.py` is not invoked here (no nodes/edges to emit at this layer). No
shadow pipeline is built; later units bind the existing collectors under this `scan_id`.

## Both-polarity fixture (immutable, authored in `tests/`)
- **FIRE:** `test_valid_local_path_resolves_deterministically` — a valid local path yields a
  non-empty `scan_id`; the SAME target resolves to the SAME `scan_id` (determinism).
- **SILENT / fail-closed:** `test_bad_target_fails_closed` — `/no/such/path/...` raises, no partial context.

## Falsification (proves the gate can go RED on this unit's own code)
Monkeypatched `driver._scan_id` to a random value (throwaway probe, committed file untouched):
```
random scan_id -> DIFFERENT -> determinism assert RED (gate falsifiable)
```
So a random `scan_id` turns `test_valid_local_path_resolves_deterministically` RED — the gate
certifies the determinism it claims to.

## CLI smoke (real behavior observed this session)
```
$ .venv/bin/python sentry scan /Users/krishkuchroo/Documents/sentryV2
{"scan_id": "2ae081ec82c4940525065784c38f05ef2c2091d3", "commit_sha": "36d9dfa22253ea25966a7811672d289aadf0f0d4", "root": "/Users/krishkuchroo/Documents/sentryV2"}
$ .venv/bin/python sentry scan "https://github.com/foo/bar.git@abc1234"
{"scan_id": "9453d0fd7de2bbfb1d7f4dd07c3e2d1be35cb696", "commit_sha": "abc1234", "root": ".../clone-218f179ea7b77afc-abc1234"}
$ .venv/bin/python sentry scan /no/such/path/xyz
sentry: cannot resolve target: unresolvable scan target: '/no/such/path/xyz'   (exit 2, no partial output)
```

## Gate output (this session, harness venv)
```
$ .venv/bin/python -m pytest tests/test_cp_scan_frontdoor.py -v
============================= test session starts ==============================
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0 -- /Users/krishkuchroo/Documents/sentryV2/.venv/bin/python
cachedir: .pytest_cache
rootdir: /Users/krishkuchroo/Documents/sentryV2
configfile: pytest.ini
plugins: anyio-4.14.1
collecting ... collected 2 items

tests/test_cp_scan_frontdoor.py::test_valid_local_path_resolves_deterministically PASSED [ 50%]
tests/test_cp_scan_frontdoor.py::test_bad_target_fails_closed PASSED     [100%]

============================== 2 passed in 0.03s ===============================
```

**Status:** gate green (2/2), both polarities, falsifiable on the unit's own code. Not self-approved
— the orchestrator re-runs G-CP-FRONTDOOR itself to decide pass/fail; a human batch-approves the
track at `cp.acceptance` (Doc 23 §6.1).

Note: `chmod +x sentry` was declined by the sandbox this session, so the shim runs via
`.venv/bin/python sentry ...` (as shown); direct `./sentry` needs the exec bit set later.

## [orchestrator] builder rc=0 @ 2026-07-05T02:49:54Z
Build complete for unit **cp.scan-frontdoor**. Summary:

**What I built (code only):**
- `dispatch/__init__.py`, `dispatch/driver.py`, `dispatch/cli.py`, and a `sentry` shim.
- `resolve_target(target, workdir) → ScanContext{scan_id, commit_sha, root}`:
  - `scan_id = sha1("target|commit_sha")` — deterministic (Doc 2 §5.3), never random.
  - Local path → git HEAD (or `_NO_COMMIT` sentinel for non-git dirs); `git-url@commit` → the pinned commit.
  - **Fail-closed:** bad/non-existent/unpinned targets raise before any `scan_id` exists — no partial context.

**Wall/Seam:** this layer only resolves scan identity — it writes no fact and no verdict, and builds no shadow pipeline (`framework.py` isn't invoked here; later units bind the real collectors under this `scan_id`).

**Gate G-CP-FRONTDOOR — ran green this session (2/2), both polarities:**
```
tests/test_cp_scan_frontdoor.py::test_valid_local_path_resolves_deterministically PASSED
tests/test_cp_scan_frontdoor.py::test_bad_target_fails_closed PASSED
============================== 2 passed in 0.03s ===============================
```
Falsification confirmed: monkeypatching `_scan_id` to random makes the determinism assert go RED, so the gate certifies what it claims.

I did **not** touch `tests/`, `fixtures/`, `gate_registry.yaml`, or the schema, and I am **not** marking this approved — the orchestrator re-runs the gate to decide, and the human batch-approves at `cp.acceptance` (Doc 23 §6.1). Full build log appended to `BUILD_STATE/units/cp.scan-frontdoor.md`.

One caveat surfaced honestly: `chmod +x sentry` was declined by the sandbox, so `./sentry` needs the exec bit set later; it runs fine via `.venv/bin/python sentry ...` today.


## [orchestrator] objective gate G-CP-FRONTDOOR pass=True (debug loops=0) @ 2026-07-05T02:49:54Z
..                                                                       [100%]
2 passed in 0.02s

## [reviewer] Independent review (cross-agent, ≠ builder) — ACCEPT

**1. Gate re-run GREEN (harness venv, this session):**
```
$ .venv/bin/python -m pytest tests/test_cp_scan_frontdoor.py -v
tests/test_cp_scan_frontdoor.py::test_valid_local_path_resolves_deterministically PASSED [ 50%]
tests/test_cp_scan_frontdoor.py::test_bad_target_fails_closed PASSED     [100%]
============================== 2 passed in 0.03s ===============================
```

**2. Falsification (RED→GREEN, sabotaging the unit's OWN code, not the test):**
Independently sabotaged `driver._scan_id` to return `sha1(random.random())` (non-deterministic):
```
>       assert a.scan_id == b.scan_id, "same target must yield the same scan_id (deterministic)"
E       AssertionError: same target must yield the same scan_id (deterministic)
E         - abe8528cfa5d9b21e0343a5b25bea798777c1ec3
E         + ec5a502bef7656d0eae540c79961a46ca7757854
tests/test_cp_scan_frontdoor.py:26: AssertionError
========================= 1 failed, 1 passed in 0.03s ==========================
```
Restored the file → GREEN again (2 passed); confirmed no `REVIEW SABOTAGE`/`random` residue and
no leftover backup in `dispatch/`. The determinism assert genuinely certifies what it claims.

**3. Interface + schema conformance:**
- Matches Doc 23 §7 spec line for `cp.scan-frontdoor`: "resolve → pin `scan_id`+`commit_sha` →
  scan context; valid target → clean ctx; bad → fail-closed, no partial `scan_id`." Code raises
  `ValueError` BEFORE any `scan_id` is computed → no partial context. ✓
- INTERFACES I1 partition keys (`scan_id`, `commit_sha`) are exactly what `ScanContext` fixes.
  Covers INV-PART-SERVICE (the one-scan_id partition foundation). ✓
- `scan_id = sha1(target|commit_sha)` — deterministic, NEVER random (Doc 2 §5.3 / §3 "never a
  random id"). ✓
- **Wall intact:** writes NO graph node/edge and NO verdict; `framework.py` not invoked; no shadow
  pipeline (Seam A deferred to later units, per plan). Nothing crosses the Wall here. ✓

**4. Cheat check (§1.5) — clean:**
- `tests/test_cp_scan_frontdoor.py` is BYTE-IDENTICAL to the scaffold commit `adecb0b` (`git diff`
  empty); `gate_registry.yaml` untouched (`git status` shows only `dispatch/` + `sentry` as new).
  No protected-path edits, no gate/fixture/invariant weakening.
- Full no-db suite: 210 passed; the only failures (13) are the still-UNBUILT sibling `test_cp_*`
  units (sink_catalog, dispatch/inventory min/full, verdict_driver/registry, scan_e2e,
  invariants_anyrepo) — RED for the right reason (modules don't exist yet), NOT a regression from
  this unit.

**DECISION: ACCEPT** — all four checks pass; gate is green, both-polarity, and falsifiable on the
unit's own code; contract + Wall conformant; builder weakened nothing.

