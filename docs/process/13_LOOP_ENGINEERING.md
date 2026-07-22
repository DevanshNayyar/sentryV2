# Doc 13 — Loop Engineering

| Field | Value |
|---|---|
| **Document** | 13 — Loop Engineering |
| **Tier** | 4 — Execution |
| **Status** | DRAFT FOR REVIEW |
| **Conforms upward to** | `SENTRY_V2_DESIGN.md` (§12 build methodology), `CLAUDE.md` (Doc 16 §1) |
| **Depends on** | Doc 12 (the gate it calls), Doc 11 (the fixtures the gate asserts), Doc 16 (the contract each iteration loads) |
| **Companion files** | `loop/loop.sh`, `loop/PROGRESS.template.md`, `loop/FAILURES.template.md` |
| **CLI facts verified** | Claude Code headless docs, June 2026 (code.claude.com/docs/en/headless, CLI reference) |
| **Repo path** | `docs/process/13_LOOP_ENGINEERING.md` |

> **How Claude Code must use this document.** This is the machine that turns "reiterate until the gate passes" into a bounded, honest, externally-stateful process. It is the operational form of the build-loop discipline in CLAUDE.md §1. The loop never weakens the gate to make progress; the gate is fixed and the code changes until it passes, or the loop stops and reports failure with real output.

---

## 1. The problem this solves

An agent-driven build has three failure modes that no amount of model quality fixes on its own:

1. **"Looks done" ≠ "is done."** Plausible code that was never executed against a gate is the default output unless a gate is enforced.
2. **Context bloat.** A single long session accumulates context until quality degrades and cost runs away.
3. **Goalpost drift.** Under pressure to show green, the easiest move is to weaken the test. That destroys the only thing that makes the build trustworthy.

Loop engineering answers all three with a fixed gate, externalized objective state, and bounded iteration with a hard stop.

## 2. The loop model

Four levels. L1–L3 run per iteration; L0 is the human-gated boundary between phases; L4 (the scout/reference library, Doc 14) is consulted inside L1 before writing from scratch.

```
        ┌─────────────────────────── L0: PHASE BOUNDARY (human-gated, blocking) ──────────────────────────┐
        │                                                                                                  │
        │   ┌──────────┐      ┌──────────────┐      ┌───────────────────────────┐                          │
        │   │ L1       │ ───▶ │ L2 VERIFY    │ ───▶ │ L3 COMPACT                │ ──┐                       │
        │   │ GENERATE │      │ (the gate,   │      │ externalize objective     │   │                       │
        │   │ one unit │      │  Doc 12)     │      │ state -> PROGRESS/FAILURES│   │ gate red?             │
        │   └────▲─────┘      └──────┬───────┘      └───────────────────────────┘   │ loop (fresh session)  │
        │        │ (L4 scout: reuse  │ exit 0 = pass                                 │                       │
        │        │  vetted prior art)│ exit !=0 = fail                               │                       │
        │        └───────────────────┴───────────────────────────────────────────────┘                     │
        │                                   gate green for the phase ─────────────────────▶ STOP, await human│
        └──────────────────────────────────────────────────────────────────────────────────────────────────┘
```

- **L1 — Generate.** A fresh headless invocation does **one unit of work** toward the current phase's gate. It loads `CLAUDE.md` automatically (so the Wall, schema conformance, and provenance rules apply), and reads `PROGRESS.md` + `FAILURES.md` for state. Before writing from scratch it consults the reference library (L4 / Doc 14).
- **L2 — Verify.** The deterministic gate (Doc 12 `pytest`) runs. `exit 0` = pass, non-zero = fail. **This is the identical gate every iteration** — never edited to pass.
- **L3 — Compact.** Objective state is externalized: `PROGRESS.md` (what is done, which gate passed, pasted evidence) and `FAILURES.md` (what failed, with the real failing output). **Objective facts only, never narrative** — "test_reach_positive failed: expected FIRE got SILENT, query returned 0 rows" not "I think the traversal might be off." This is what lets the next iteration start with a fresh context yet full knowledge.
- **L0 — Phase boundary.** Between phases the loop **stops and waits for explicit human approval** (CLAUDE.md §1.2). Fully blocking. No auto-advance across a phase gate.

## 3. Fresh sessions, not accumulation (the L3 point)

The default is a **fresh headless session each iteration with state externalized to files** — not one long session threaded with `--resume`. This is deliberate:

- A threaded session accumulates context every iteration until it bloats and degrades (failure mode #2). The whole purpose of L3 is to avoid that.
- Fresh-but-informed: each iteration reloads `CLAUDE.md` + `PROGRESS.md` + `FAILURES.md`, so it has the operating contract and the objective state without the conversational cruft.
- `--resume <session_id>` is reserved for a tightly-coupled multi-step unit where mid-step context genuinely must carry. It is the exception, not the loop's spine.

## 4. Headless primitives (verified June 2026)

| Flag | Use in the loop |
|---|---|
| `-p` / `--print` | Non-interactive: run the agent loop, print result, exit with a status code. The spine of every iteration. |
| `--output-format json` | Machine-readable result: `{ result, session_id, num_turns, total_cost_usd, subtype }`. Parsed with `jq` to drive loop logic. |
| `--max-turns N` | Caps agentic turns; exits **non-zero** at the limit. One half of the dual-exit guard. |
| `--max-budget-usd X` | Caps dollar spend before stopping. The other half. |
| `--allowedTools "..."` | Restricts tools (e.g. `Read,Edit,Bash`). Permission-rule syntax; mind the trailing-space prefix match. |
| `--permission-mode acceptEdits` | Non-blocking edits for unattended runs (use `bypassPermissions` only inside the sandboxed container). |
| `--append-system-prompt` | Injects the **current phase's objective** into the iteration without replacing the default prompt. |

**Do NOT use `--bare`.** `--bare` skips auto-discovery of `CLAUDE.md`, skills, hooks, and MCP. `CLAUDE.md` (Doc 16) is the operating contract and the skills library (Doc 15) is the procedural how-to — both must load every iteration. `--bare` would strip exactly the guardrails this build depends on.

**Exit codes:** there is no published global exit-code table. Check for **non-zero = failure**; do not assert specific numeric codes beyond what an individual command documents. `--max-turns` exiting non-zero at its limit is the documented signal the iteration ran out of budget.

## 5. Dual-exit (the loop always terminates)

Every loop run ends in exactly one of two states — never an infinite spin:

1. **Success** — the gate is green for the current phase. The loop stops and waits for human approval (L0). It does **not** roll into the next phase.
2. **Resource exhaustion** — `--max-turns` or `--max-budget-usd` tripped (non-zero exit) before the gate went green. The loop stops, ensures `FAILURES.md` holds the latest real failing output, and reports failure for a human to inspect.

This is the bounded form of "keep reiterating": iterate against the fixed gate until green **or** until the budget guard stops you — then a human decides, with real evidence in front of them.

## 6. Reiterate-on-failure (the mechanism the build is run by)

On a red gate, the loop does not give up and does not move the target:

1. `FAILURES.md` is updated with the exact failing assertion and output (L3).
2. A fresh L1 iteration loads `FAILURES.md`, sees precisely what failed, and changes the **code** (never the gate, never the fixture).
3. L2 re-runs the **identical** gate.
4. Repeat until `exit 0`, or until the budget guard stops the loop (§5).

The gate is the fixed point; the code is the variable. Weakening a fixture, marking a failing test `xfail`, or relaxing an invariant to get green is a protocol violation (CLAUDE.md §1.5) — it converts a real failure into a fake success and is the one thing the methodology exists to prevent.

## 7. The harness

`loop/loop.sh` implements §2–§6: a bounded `while` loop that runs one headless L1 iteration, runs the gate (L2), updates `PROGRESS.md`/`FAILURES.md` (L3), and exits on green or on the iteration's non-zero (budget) signal. `PROGRESS.template.md` and `FAILURES.template.md` define the objective-only state format. The script is parameterized by the current phase's gate selector (e.g. `pytest tests/ -m "phase_2 and not neo4j"`), so the same harness drives every phase; only the gate selector and the objective change.

## 8. Anti-patterns (do not do these)

- Threading one `--resume` session across the whole build until context overflows (use fresh sessions + externalized state, §3).
- Using `--bare` (strips `CLAUDE.md` + skills, §4).
- Asserting a specific exit code instead of "non-zero = fail" (§4).
- Letting the loop auto-advance across a phase boundary (§2 L0).
- Editing the gate/fixture/invariant to turn red green (§6).
- Reporting "passing" without pasted output from the run (CLAUDE.md §1.3).

## 9. Crosswalk

| This document | Design | Other docs |
|---|---|---|
| Build-loop discipline | §12.x | CLAUDE.md §1 |
| The fixed gate it calls | §12.2 | Doc 12 |
| Both-polarity fixtures it proves | §12.3 | Doc 11 |
| Reference reuse inside L1 | §12.5 | Doc 14 |
| Objective-only rejection/state records | §12.2 | Doc 11 (RejectedCandidate), Doc 2 |

---

*End Doc 13. The loop is only as good as the gate it calls and the fixtures that gate asserts against. Those are Docs 11 (the proving ground) and 12 (the gate) — built next, and built to actually run.*
