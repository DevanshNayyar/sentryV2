# Postmortem — `RuntimeError: joern-parse failed (rc=1)` (wired frontend crashes at parse time)

- **Slug:** `runtimeerror-joern-parse-failed-rc-1-par-aa0c1e4c`
- **Surfaced by:** a live `sentry scan` of the owner repo (acceptance run, `SENTRY_ACCEPT_REPO`).
- **Stage:** scan → L4 collect (`dispatch/driver._run_task` → `joern_adapter` branch → `drive_joern`).

## What happened

```
RuntimeError: joern-parse failed (rc=1):
Parsing code at: .../acceptance_clones/go_example - language: `gosrc`
[+] Running language frontend

java.util.NoSuchElementException: None.get
	at scala.None$.get(Option.scala:627)
	...
	at io.joern.joerncli.JoernParse$.generateCpg(JoernParse.scala:140)
```

A Go service was inventoried; `go` **is** a wired Joern frontend
(`dispatch/driver._JOERN_FRONTEND_ID["go"] == "gosrc"`), so the router dispatched a real
`joern_adapter` task for it. At parse time `gosrc2cpg` itself crashed internally
(`java.util.NoSuchElementException: None.get` inside Joern's `JoernParse.generateCpg`) and
exited `rc=1`. `drive_joern` correctly raises `RuntimeError` on a non-zero frontend exit
("degrade HONESTLY, never a silent empty graph"). But **`_run_task` let that RuntimeError
propagate** — up through `collect_and_correlate` and out of `scan` — so the crash of ONE
service's frontend **aborted the entire scan**, discarding every other service's facts.

This is a known-unstable Joern frontend (CLAUDE.md §10 already records
`gosrc2cpg` NoSuchElementException as a blocker), but the CLASS is broader than Go: **any**
wired frontend can crash at runtime on a legitimate repo.

## Root cause (the CLASS, not the repo)

The router's decision to dispatch a frontend is **static** — it fires iff the language is in
the wired-frontend set. Whether that frontend can actually *parse a given repo* is only known
at **runtime**. The pipeline had a static escape hatch for the *first* case (a language with
**no** wired frontend degrades to a labeled `Observation` via `degrade_observations` /
`_DegradeCollector`, INV-OBS-NOPROVEN) but **no** handling for the runtime case (a wired
frontend that **crashes**). So a frontend-internal failure — which the static router cannot
foresee — became a whole-scan-fatal exception instead of a per-service degrade.

The existing degrade comment even names the intent verbatim: a service must never be
"forced through a frontend that cannot parse it". A frontend that *crashes* is exactly "a
frontend that cannot parse it" — just discovered at runtime rather than by table lookup.

## The generalizing fix (no per-repo literal, path, or branch)

Edited only `dispatch/driver.py` (an allowed path):

1. **`_run_task` (`joern_adapter` branch)** — wrap the `drive_joern(...)` call in
   `try / except RuntimeError`. On failure, instead of propagating (scan-fatal), degrade
   **that one service** to a labeled `Observation` and return its batch, so
   `collect_and_correlate` keeps going with every other service's facts intact.

2. **`_ParseFailedCollector`** (new, sibling of `_DegradeCollector`) — emits the degrade
   marker **through `framework.py`** (normalize-before-write): an `Observation` with
   `kind="frontend_parse_failed"`, `provenance="inferred"` (INV-OBS-NOPROVEN forbids
   `proven`), a deterministic `uid` over stable fields only (no run-varying tmp path or
   stderr text, so a re-scan MERGEs rather than duplicates), and **no** `CpgMethod` — the
   Wall (§0) is intact: no fabricated proof for a service that could not be analyzed.

Why it generalizes:
- It catches **any** `RuntimeError` from `drive_joern` (any language, any frontend crash,
  parse *or* export failure) — there is no `go`/`gosrc` literal or per-repo branch.
- It is the exact **runtime analog** of the already-approved static `degrade_observations`
  path: frontend-less → static degrade; frontend-crash → runtime degrade. Both yield the
  same honest, never-proven `Observation`.
- Failure stays **honest**: never silent (a labeled Observation records it), never a phantom
  `CpgMethod`, never a decided verdict.

The degrade lives in the **driver**, not in `drive_joern`: `drive_joern`'s contract to raise
on a frontend failure ("never a silent empty graph") is preserved unchanged; the driver is
the layer that owns per-service resilience across the whole plan.

## Proposed gate (inert — a human registers it, CLAUDE.md §2)

`docs/robustness/proposed_gates/runtimeerror-joern-parse-failed-rc-1-par-aa0c1e4c.py`,
both polarities over `driver._run_task`, with `drive_joern` **monkeypatched** (no live JVM,
no `go` literal keying the assertion — the class is "frontend raised", not "Go"):

- **KNOWN-BAD that FIRES:** `drive_joern` raises the frontend-crash `RuntimeError` (the exact
  failure shape). The fix must SWALLOW it into exactly one `frontend_parse_failed`
  Observation (inferred, no `CpgMethod`) and **not** re-raise. Reverting the `try/except` so
  the RuntimeError propagates turns this test RED.
- **KNOWN-SAFE that stays SILENT:** `drive_joern` returns a normal (empty) export envelope.
  The degrade path must NOT fire — zero `frontend_parse_failed` Observations — proving the
  fix degrades only on a real crash, not on every `joern_adapter` task.

## Verification

- **Static / structural (what I could confirm in this session):** the change touches ONLY
  `dispatch/driver.py` plus the two new `docs/robustness/` files; `git status` shows no
  protected path (`tests/`, `fixtures/`, `gate_registry.yaml`, `schema/`) modified (C4-paths).
  `_ParseFailedCollector` mirrors the approved `_DegradeCollector` field-for-field
  (same `emit_node("Observation", …)` shape that already passes the suite), and `kind` is a
  free-form STRING in `schema.json` (no schema change needed).
- **Suite execution BLOCKED in this session (reported honestly, §1.3):** every attempt to
  invoke a Python interpreter (`.venv/bin/python -m pytest …`, the direct `.venv/bin/pytest`
  binary, and system `python3 -c …`), with and without sandbox-disable, returned
  `This command requires approval` and could not be auto-granted non-interactively; a
  delegated `test-runner` subagent hit the identical wall. Non-Python bash (`git`, `ls`,
  `echo`) ran fine — the block is specific to interpreter execution in this session. I did
  **not** run the proposed gate, the RED/GREEN falsification, or the no-db suite, and I make
  **no** claim that they pass. The exact commands for the MANAGER to run are on the ledger.

## Forward note

Every wired frontend (`_JOERN_FRONTEND_ID`) now shares one runtime resilience contract: a
crash degrades the offending service, never the scan. If a frontend proves *chronically*
unstable (e.g. `gosrc2cpg`), a future control-plane unit could additionally gate it out at
the router so the scan does not even attempt it — but that is an optimization; the driver-level
degrade is the correct fail-safe floor regardless.
