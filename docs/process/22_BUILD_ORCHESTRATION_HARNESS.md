# Doc 22 — Build Orchestration Harness

| Field | Value |
|---|---|
| **Document** | 22 — Build Orchestration Harness |
| **Tier** | 4 — Execution (sibling of Doc 13 Loop Engineering) |
| **Status** | DRAFT FOR REVIEW |
| **Conforms upward to** | CLAUDE.md (§0 Wall, §1 build-loop), Doc 12 (gates), Doc 13 (loop engineering), Doc 21 (what is built) |
| **Companion files** | `BUILD_STATE/` (shared state substrate), `harness/prompts/` (role prompts) |
| **Verified** | **NOT YET.** Design draft + substrate scaffolding. No fleet launched. |
| **Built in** | The universal-collector track (post-P6) |
| **Repo path** | `docs/process/22_BUILD_ORCHESTRATION_HARNESS.md` |

> **How Claude Code must use this document.** This specifies the **multi-agent harness that BUILDS the universal collector layer (Doc 21)**. It is build machinery, **not the product** — it never runs at scan time and never touches a verdict. Two invariants dominate: **(1)** the deterministic gate (Doc 12 pytest + both-polarity fixtures) is the objective definition of "done" — AI peer-review accelerates and filters, it does not replace the gate; **(2)** the gate/fixtures/schema-invariants are **immutable to the agents that write code** — an agent may never make a test pass by weakening it (CLAUDE.md §1.5). This is the Wall applied to the factory: the *build's* ground truth is the gate, the same way the *product's* ground truth is deterministic Cypher.

---

## 1. Principles

1. **The gate is ground truth, not a manager's opinion.** Correctness of a built unit = its both-polarity gate is GREEN with pasted output. A manager *runs* the gate and reads the objective result; it does not judge code by feel. This is your own Tier 3 pattern (Doc 11: generator/verifier + objective anchor + consensus-as-confidence), scaled to the build.
2. **Peer-review, never self-review.** A unit is checked by a *different* agent (ideally a different model) than the one that built it. Self-review is structurally weak; cross-agent review is mandatory.
3. **Fresh sessions, no bloat.** Each unit iteration runs in a short-lived session (Doc 13, not `--resume`). Shared state lives in `BUILD_STATE/` files, read on demand — never accumulated in one long transcript. Managers stay thin.
4. **Single-writer state.** Every shared artifact has exactly one writer; the event log is append-only. Parallel agents never clobber shared state.
5. **Immutable gate boundary.** Builders/Debuggers write *code* only. Gate files, fixtures, and schema invariants are read-only to them; changing a gate is a human-authored, reviewed act.
6. **Broad backlog, template-first throughput.** The full surface is enumerated from day one (`BACKLOG.yaml`). To keep a large fleet from mass-producing the same bug, the **spine** (one vertical slice) is proven first *in parallel with* fleet scaffolding, so the fleet replicates a known-good template.
7. **Human disposes.** No unit is "approved" without human sign-off at the capability-green boundary. Agents never self-approve.

## 2. Roles

| Role | Owns | May write | May NOT |
|---|---|---|---|
| **Lead Manager** | global spec, interface contracts, `BACKLOG.yaml` status, human interface, full-gate integration | `BACKLOG.yaml`, `EVENTS.log`, human reports | decide a unit correct by feel; approve on the human's behalf |
| **Sub-Manager** (per track) | one track's units, builder↔reviewer pairing, escalation | its track's unit files, `EVENTS.log` | edit gates/fixtures; change `BACKLOG` status (asks Lead Manager) |
| **Builder** | one unit's code | the unit's source + its both-polarity fixture; `units/<id>.md`; `EVENTS.log` | edit any gate; weaken a fixture; review its own unit |
| **Reviewer** (≠ builder) | independent verification of one unit | a review verdict in `units/<id>.md`; `EVENTS.log` | edit the unit's code; build |
| **Debugger** | fixing a stuck unit | the unit's source (not its gate); `units/<id>.md`; `EVENTS.log` | weaken a gate/fixture; fake green |
| **Integrator** | continuous merge + full-gate run | merge results, `EVENTS.log` | change unit code (files bugs back instead) |

The fleet is **two-tier**: one Lead Manager for global truth + integration; a Sub-Manager per track (`spine`, `lang_adapters`, `route_detectors`, `cross_service`, `deps_container_iac`, `breadth_net`, `verdict_shapes`) each driving a squad of Builders/Reviewers/Debuggers. Builder and Reviewer should run on **different models** so the cross-check is independent, not an echo.

## 3. The `BUILD_STATE/` substrate

| File | Writer | Purpose |
|---|---|---|
| `BUILD_STATE/README.md` | human/Lead | how the substrate works (this §, expanded) |
| `BUILD_STATE/BACKLOG.yaml` | **Lead Manager only** | the full-surface work matrix + status of every unit |
| `BUILD_STATE/INTERFACES.md` | **Lead Manager only** | frozen inter-layer contracts so parallel agents don't drift |
| `BUILD_STATE/EVENTS.log` | **append-only, all** | the event stream; any agent reconstructs state from it |
| `BUILD_STATE/units/<id>.md` | **its owner builder** (+ reviewer appends verdict) | per-unit state: what's built, gate output, review verdict, debug log |
| `BUILD_STATE/SPEC.md` | **Lead Manager only** | pointer to the frozen sources of truth (Docs 21/22, schema, gates, CLAUDE.md) |

Every agent **reads** the relevant slice before acting and **writes** its own artifact + one `EVENTS.log` line after. Nobody blocks on a shared lock; correctness comes from single-writer-per-artifact + append-only events.

`EVENTS.log` line format: `ISO8601 | actor | unit-id | transition | detail`.

## 4. The unit lifecycle (state machine)

```
 todo ─▶ building ─▶ (self-heal on red, N tries) ─▶ review ─▶ green ─▶ approved
            │                     │                    │
            │                     └─ still red after N ─┤
            ▼                                           ▼
          (owner builder)                            debug ─▶ (bounded loop)
                                                        │
                                          exhausted ────┴──▶ escalate to HUMAN
```

- **todo→building:** Sub-Manager assigns; Builder reads spec + interfaces, writes code + a both-polarity fixture, runs the unit's gate.
- **self-heal:** on red, the *same* Builder iterates against the *same* gate, up to N tries (warm context — cheaper than a cold debugger).
- **building→review:** on green, a **different** Reviewer independently (a) runs the gate, (b) falsifies the fixture (sabotage→RED→restore→GREEN, Doc 12), (c) checks interface-contract + schema conformance, (d) hunts the one cheat — *did the builder weaken the fixture/gate?*
- **review→green:** Reviewer accepts → Integrator merges + runs the **full** gate → Lead Manager marks green.
- **green→approved:** Lead Manager presents to human with pasted gate output; human approves.
- **debug:** on stuck-red or reviewer-reject, a fresh Debugger loops (bounded); if exhausted, escalate to human with a precise failure report — **never fake green**.

## 5. The immutable-gate boundary

The single most important guardrail. Builders and Debuggers write **code only**. These are **read-only** to them:
- `gate_registry.yaml` and every `tests/test_*.py` gate,
- fixtures and their `expected.json`,
- schema **invariants** (a builder may propose a §9 extension, but applying it — editing `schema.json` invariants + adding the matching gate — is a human-reviewed act, per Doc 1 §9).

Changing a gate to go green is the definition of a failed build, not a passed one (CLAUDE.md §1.5). The Reviewer's cheat-check exists to catch exactly this.

## 6. Concurrency & consistency

- **Single-writer-per-artifact** (table in §3) → no clobbering.
- **Append-only `EVENTS.log`** → concurrency-safe state reconstruction.
- **Integrator + full-gate** → catches "green in isolation, broken together" that per-unit gates miss.
- **Frozen `INTERFACES.md`** → parallel agents build against stable contracts; the collector↔graph contract is *already* deterministically enforced by `framework.py` (`SchemaConformanceError`).

## 7. Escalation & termination

- Debugger loop is **bounded** (a max-iteration / max-budget guard, Doc 13 dual-exit). On exhaustion it does **not** loop forever and does **not** fake green — it writes a precise failure report to `units/<id>.md` and escalates to the human via the Lead Manager.
- A unit may be marked `blocked` (dependency not yet green) and re-queued when its `depends_on` clears.

## 8. Mapping to the existing harness

This does not replace Doc 13 — it orchestrates it at fleet scale:
- **Doc 13 `loop/loop.sh`** = how one unit's build session runs (fresh session, dual-exit on green/budget). The harness launches many of these.
- **Doc 12 `gate_registry.yaml`** = the objective oracle every unit is measured against.
- **The `test-runner` subagent** (already defined) = the deterministic verifier a Reviewer/Manager delegates to ("run the gate, falsify the fixture; never weaken a gate, never approve a phase").
- **The Agent tool / subagents** = how Managers spawn Builders/Reviewers/Debuggers.

## 9. How it runs

**One control seat, many disposable sessions.** The human launches/monitors from one place; the actual work runs as many fresh headless sessions (per unit, per iteration) orchestrated by the Lead Manager + `loop.sh`, all coordinating through `BUILD_STATE/`. No single session holds the whole build — that is the anti-bloat design (Doc 13 L3 scaled).

## Downstream / Forward
- **Consumed by (downstream):** the universal-collector build (Doc 21). Once a track is capability-green + approved, the built collectors join the data plane like any Doc 7 collector.
- **Seams kept open (Doc 18):** the harness is v-agnostic — the same fleet builds v3/v4 collectors later; new roles (e.g., a runtime-collector builder) are additive.
- **v2 leaves empty / v3–v4 fills:** more tracks in `BACKLOG.yaml`; the roles, state substrate, and immutable-gate boundary do not change.

---

*End Doc 22. It specifies the multi-agent build harness (Lead/Sub-Managers, Builders, cross-agent Reviewers, Debuggers, Integrator) over a single-writer `BUILD_STATE/` substrate, with the deterministic gate as the objective definition of done and the gate held immutable to the agents that write code. The starter prompt (`harness/prompts/STARTER_PROMPT.md`) boots the Lead Manager against this contract.*
