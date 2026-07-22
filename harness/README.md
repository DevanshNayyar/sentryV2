# harness/ — the build fleet launcher

Turns `BUILD_STATE/BACKLOG.yaml` + the role prompts into real, headless `claude -p`
sessions that build the universal collector layer (Doc 21), coordinated per Doc 22.

- `orchestrate.py` — the deterministic Lead Manager (scheduler + gate verifier + status).
- `orchestrate.sh` — venv wrapper: `./harness/orchestrate.sh <cmd> [args]`.
- `prompts/STARTER_PROMPT.md` — the interactive Lead-Manager prompt (alternative path).
- `prompts/roles/*.tmpl.md` — machine-fillable Builder / Reviewer / Debugger prompts.

## What the orchestrator guarantees (Doc 22)
- **The gate is ground truth.** After a builder runs, the orchestrator runs the unit's
  gate ITSELF (pytest) — it does not trust the agent's self-report. A unit goes `green`
  only if the gate passes AND a different-model Reviewer writes `ACCEPT`.
- **The immutable-gate boundary is mechanically enforced.** After each builder, a
  `git status` diff is checked against `PROTECTED` paths (`gate_registry.yaml`,
  `tests/`, `fixtures/`, `schema/schema.json`). Touching them without a unit `may_edit`
  grant → auto-escalate. Builders cannot weaken a gate to pass.
- **No bloat.** One fresh headless session per unit; state lives in `BUILD_STATE/`.
- **Never fakes green, never auto-approves.** Units reach `green`; only you `approve`.

## Prerequisites
1. `claude` CLI on PATH (the orchestrator shells out to it).
2. The Python venv (pyyaml + pytest): the wrapper sources `.venv`.
3. For graph gates (P3+/cross-service): infra up — `docker compose -f infra/docker-compose.yml up -d` — and pass `--neo4j`. Without it, graph-gated units escalate to you (never faked).

## Step by step — initiate the build

```bash
# 0. See what would run (DRY RUN — no side effects, no tokens spent)
./harness/orchestrate.sh plan

# 1. Prove the SPINE template first, sequentially (safe: shared tree, one at a time).
#    This drives spine.schema-seams -> ... -> template-fixture to green.
./harness/orchestrate.sh run --execute \
    --pause-after-track spine \
    --builder-model sonnet --reviewer-model opus

# 2. Watch it
./harness/orchestrate.sh status            # status summary + recent events
tail -f BUILD_STATE/EVENTS.log             # live event stream

# 3. When the spine units are GREEN, review them, then approve:
./harness/orchestrate.sh approve spine     # approve the whole spine track
#    (or: approve <unit-id>, or approve --all)

# 4. Fan the fleet out across ALL tracks in parallel (isolated worktrees).
#    Different model for review keeps the cross-check independent.
./harness/orchestrate.sh run --execute \
    --isolation worktree --auto-merge --concurrency 6 \
    --pause-after-track "" \
    --builder-model sonnet --reviewer-model opus --neo4j

# 5. Approve per track as they green; retry anything escalated:
./harness/orchestrate.sh status
./harness/orchestrate.sh approve lang_adapters
./harness/orchestrate.sh reset <unit-id>   # send a stuck unit back to todo
```

## Full autonomy note (permissions)
`--permission-mode acceptEdits` (default) lets agents edit files but Bash commands
(pytest, joern) may still block in headless mode. For unattended runs use
`--permission-mode bypassPermissions` — and run it on a branch / in the worktree mode
so an autonomous fleet can't touch anything you didn't intend. You are on `phase/p6-breadth`;
consider a dedicated `universal-collectors` branch first.

## Reading the state
- `BUILD_STATE/STATUS.yaml` — live status (orchestrator-owned).
- `BUILD_STATE/units/<id>.md` — per-unit build log + pasted gate output + review verdict.
- `BUILD_STATE/units/<id>.verdict` — the reviewer's ACCEPT/REJECT.
- `BUILD_STATE/EVENTS.log` — the append-only event stream.
