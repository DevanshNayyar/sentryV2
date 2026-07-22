# Control-Plane Fleet — Overnight Autonomous Run Log

**Operator:** monitor session (autonomous, owner asleep)
**Started:** 2026-07-05, fleet launched 02:46:21Z (relaunched 04:24:52Z after the first escalation)
**Owner instruction:** keep the fleet progressing overnight; document any failure in this doc; get whatever the track can complete. Do NOT weaken gates, fake green, run acceptance, or approve anything.

## Operating policy (self-imposed guardrails)

The control-plane track is **strictly linear**: `frontdoor → inventory → dispatch → correlate → verdict-registry → sink-catalog → verdict-driver → scan-e2e`, then units 9–12 fan out from `scan-e2e`; `acceptance` (13) depends on all. **Every remaining unit depends on the previous one**, so a hard-failed unit cannot be "skipped" — nothing downstream can build past it.

On escalation:
- **Transient** (API drop / connection closed / timeout, rc=124/127, or clear infra hiccup): `reset <unit> -> todo` + relaunch fleet. Max **2 fresh retries** per unit.
- **Genuine dead-end** (stable gate RED across a fresh attempt; builder converged on a wrong solution): **STOP at that unit.** Document here. Leave for the human. Never weaken the gate/fixture, never fake green, never edit `tests/`.

On completion (all buildable units green, fleet halts at the `cp.acceptance` `blocked` stop-point): write final summary, stop. Do not run acceptance or approve.

---

## Timeline

### unit 1 — cp.scan-frontdoor — GREEN
02:46:21Z build → 02:52:26Z green (G-CP-FRONTDOOR + reviewer ACCEPT). ~6 min, clean.

### unit 2 — cp.inventory-min — GREEN
02:52:27Z build → 03:03:38Z green (G-CP-INVENTORY-MIN + reviewer ACCEPT). ~11 min, clean.

### unit 3 — cp.dispatch-min — ESCALATED once (transient), then GREEN on retry

**Failure #1 (transient — infra, NOT a code/gate defect):**
- 03:03:39Z build started.
- 03:11:18Z builder died: `API Error: Connection closed mid-response` (rc=1). The headless `claude -p` builder session lost its connection to the Anthropic API partway through its response, so it **never finished writing `dispatch/router.py`**.
- The gate `G-CP-DISPATCH-MIN` then ran 2 debug loops and stayed RED — **correctly** — because `tests/test_cp_dispatch_min.py` does `from dispatch import inventory, router` and `router` did not exist → `ImportError`.
- 04:01:05Z orchestrator escalated (gate RED after 2 debug loops) and, at concurrency 1, halted the fleet.
- **Diagnosis:** transient API connection drop, not a logic dead-end and not a gate problem. The builder got zero complete attempts; the debug loops were spinning on a tree where `router.py` never existed.
- **Action:** `reset cp.dispatch-min -> todo` (04:24:42Z) + relaunch fleet (04:24:52Z). Owner-authorized.

**Retry → GREEN:**
- 04:24:52Z rebuild. `dispatch/router.py` written this time (4.5KB, ~04:28Z).
- 04:45:08Z green (G-CP-DISPATCH-MIN + reviewer ACCEPT). ~20 min. Confirmed the failure was purely the API drop.

### unit 4 — cp.correlate-min — GREEN (after long machine-sleep freeze)
04:45:08Z build started. Machine went into Deep Idle sleep repeatedly overnight, which SUSPENDED the whole fleet (builder, orchestrator, and the 30-min timeout clock) — so the session showed ~10h "elapsed" but only a few seconds of CPU. NOT a hang; it was paused. On full wake (11:00:44 local / user activity) it finished within ~2 min.
15:02:32Z green (G-CP-CORRELATE-MIN + reviewer ACCEPT). Reviewer verdict: "both polarities falsified RED→GREEN on real code defects; bridge schema-validated + capped inferred (I2/§2.5), Seam A binds real collectors (no shadow), I5 shape correct; builder stayed in dispatch/, tests/gate untouched." (gap #3 anti-shadow gate held.)

### unit 5 — cp.verdict-registry-adopt — STOPPED (parked, not failed)
15:02:32Z build started. **15:04:44Z owner is travelling → fleet stopped by request.** Killed orchestrator + builder, then `reset cp.verdict-registry-adopt -> todo` so it resumes clean (not stuck half-built in `building`). Any partial files the killed builder left in `dispatch/`/`verdict/` will be overwritten by the fresh attempt on resume — do not trust them.

---

## PARKED STATE (2026-07-05 15:04Z) — how to resume

**State:** 4 green (frontdoor, inventory, dispatch, correlate) · unit 5 (verdict-registry-adopt) back to `todo` · 7 more todo · php/rust/acceptance blocked. No fleet/builder processes running.

**To resume the fleet (picks up at unit 5 automatically; deps satisfied by the 4 greens):**
```
.venv/bin/python harness/orchestrate.py run --execute --concurrency 1
```
**Before/while resuming — keep the Mac awake or it re-freezes:** plug in + `caffeinate -dimsu` in a terminal. That was the sole throughput problem overnight; awake, each unit takes ~10 min.

**Do NOT** run `cp.acceptance` (needs Neo4j+Joern+`SENTRY_ACCEPT_REPO`) and do NOT approve anything — those are owner acts on return.

---

## RUN COMPLETE — 2026-07-05 18:18:52Z — 12/12 GREEN, HALTED AT STOP-POINT

All 12 control-plane units green; orchestrator exited cleanly at the `cp.acceptance` `blocked` stop-point. STATUS: approved 43 · blocked 3 (php, rust, acceptance) · green 12. No fake-green, no self-approval.

Unit build order + gates (all builder→gate→independent-reviewer ACCEPT):
1 scan-frontdoor · 2 inventory-min · 3 dispatch-min (1 API-drop retry) · 4 correlate-min (sleep-frozen ~10h) · 5 verdict-registry-adopt · 6 sink-catalog · 7 verdict-driver · 8 scan-e2e (NORTH STAR) · 9 inventory-full · 10 dispatch-full · 11 degrade-graceful · 12 invariants-anyrepo.

Discipline held: both-polarity RED→GREEN falsification on each gate; gap #1 (13 driver-sharing regressions pass on unit 12); gap #3 (Seam A binds real collectors, no shadow — unit 4 verdict); builders never touched tests/gate_registry/schema.

**NOT YET DONE — this is 12 no-DB fixture greens (gap #2), NOT live proof.** Remaining = `cp.acceptance` (owner act): bring up Neo4j + Joern, `reset cp.acceptance -> todo`, set `SENTRY_ACCEPT_REPO`, run live `sentry scan` (must extract >=1 finding), robustness loop closes any failures with GENERALIZING fixes, then the single human batch-approval. Monitor did NOT run acceptance or approve anything.

## Standing note for the owner (morning)

- **"green" ≠ verified.** The whole build is no-DB (gap #2). These greens are gate + reviewer passes on fixtures, NOT proof the pipeline runs. The real proof is the `cp.acceptance` live run (Neo4j + Joern + your `SENTRY_ACCEPT_REPO`), which is deliberately `blocked` so the fleet stops there for your single batch-approval.
- Nothing here has been approved. Approval is yours.
