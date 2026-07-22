# BUILD_STATE/ — shared ground-truth substrate for the build fleet

This directory is the **single source of coordination** for the multi-agent harness
that builds the universal collector layer (Doc 21). It is specified by
**Doc 22 — Build Orchestration Harness**. Every agent reads the relevant slice here
before acting and writes its own artifact + one `EVENTS.log` line after. This is
Doc 13's L3 compaction (externalize objective state to files, not to one long
transcript) scaled to a fleet — it is what keeps context from bloating no matter how
many agents run.

## The files

| File | Single writer | What it is |
|---|---|---|
| `SPEC.md` | Lead Manager | pointer to the frozen sources of truth (Docs 21/22, `schema/schema.json`, `gate_registry.yaml`, `CLAUDE.md`) |
| `BACKLOG.yaml` | Lead Manager | the full-surface work matrix + status of every unit |
| `INTERFACES.md` | Lead Manager | frozen inter-layer contracts so parallel agents don't drift |
| `EVENTS.log` | append-only (all) | the event stream; any agent reconstructs current state from it |
| `units/<id>.md` | that unit's builder (+ reviewer appends verdict) | per-unit state: what's built, gate output, review verdict, debug log |

## The rules (Doc 22)

1. **The gate is ground truth.** A unit is "green" only when its both-polarity gate
   passes with pasted output AND a *different* agent (the Reviewer) has falsified the
   fixture (RED→GREEN). No agent decides correctness by feel.
2. **Peer-review, never self-review.** Reviewer ≠ Builder (ideally a different model).
3. **The gate is immutable to code-writers.** Builders/Debuggers write code only.
   `gate_registry.yaml`, `tests/`, fixtures, and schema invariants are read-only to
   them. Making a test pass by weakening it is a failed build.
4. **Single-writer-per-artifact; append-only events.** Never edit another agent's
   file; append to `EVENTS.log` instead. The Lead Manager is the only writer of
   `BACKLOG.yaml` status.
5. **Human disposes.** Units reach `green` autonomously; only the human moves a unit
   to `approved`.

## `EVENTS.log` line format

```
ISO8601 | actor | unit-id | transition | detail
```
e.g. `2026-07-01T18:40:12Z | builder/opus-3 | lang.go | building->review | gate G-FIXTURE-POLARITY green, both polarities`
