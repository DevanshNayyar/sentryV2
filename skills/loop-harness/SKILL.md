# SKILL: loop-harness

**When to use:** running a phase as a bounded, externally-stateful build loop (Doc 13): a fresh headless iteration generates ONE unit of work, the fixed gate verifies, state is externalized to `PROGRESS.md`/`FAILURES.md`, with a dual exit (green | budget guard). Use it to drive a phase to its gate without the agent accumulating context across iterations.

**Gate it must pass:** whatever G-* gate the phase targets (the `gate_selector` arg) — e.g. G-FIXTURE-POLARITY for a collector phase. `loop.sh` exits 0 ONLY when `pytest <selector>` is green; it never weakens the gate.

**References:** `loop/loop.sh`, `loop/PROGRESS.template.md`, `loop/FAILURES.template.md`, Doc 13. `build_plan.yaml` `gate_to_loop` maps each phase to its selector. See also [[dataplane-collector-verification]], [[docker-graph-env]].

## Procedure
1. Invoke: `./loop/loop.sh "<phase objective>" "<gate selector>" [max_iters] [max_budget_usd]` (e.g. selector `'tests/ -m "phase_2 and not neo4j"'`).
2. Each iteration spawns a FRESH `claude -p` session (NOT `--resume`, NOT `--bare`): `CLAUDE.md` + skills auto-load; objective state comes only from `PROGRESS.md` (done) and `FAILURES.md` (last failing gate output). The prompt forbids editing the gate, fixtures, or any contract/invariant.
3. L2 runs the fixed gate; L3 appends the result — GREEN block to `PROGRESS.md`, RED tail to `FAILURES.md`.
4. Dual exit: stop on the FIRST green gate (await human approval — the loop does NOT auto-advance the phase), or on the `--max-turns`/`--max-budget-usd` guard, or at `MAX_ITERS`.
5. On a budget/iteration stop, the latest failing gate output is in `FAILURES.md` for human inspection.

## Pitfalls
- Running with `--bare` or `--resume` — strips the auto-loaded `CLAUDE.md`/skills or smears context across iterations; the harness depends on fresh + externalized state.
- Letting the loop auto-advance to the next phase on green — phases are fully blocking; green awaits human approval (L0).
- Moving the goalposts when red (editing the gate/fixture to pass) — the gate is fixed; the code changes until it passes.
- No budget/iteration guard — an unbounded loop can burn turns without converging.
