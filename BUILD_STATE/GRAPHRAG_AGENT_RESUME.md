# GraphRAG Agent (hybrid detection) — RESUME (start here)

**Status: OWNER DECISION (2026-07-10) — this hybrid direction is now the PRIMARY track going
forward.** The owner will build around it and test whether it improves the system. **Be precise
about what that means: only the PoC script + its two validation runs are actually BUILT right now.
The 4-stage hybrid architecture below (MCP-backed discovery, independent verification, gated
promotion) is the DECIDED DIRECTION, not built code — nothing past the PoC exists yet.** This track
still operates OUTSIDE §0/the Wall as of today (owner-directed) — no verdict, schema, or gate has
been changed. Code lives at `docs/research/graphrag_agent/graph_agent_poc.py` (not `harness/`,
deliberately — not yet part of the sanctioned Wall-compliant fleet machinery; if/when a stage
graduates into the real system it re-enters through the normal §1/§2 gate-first discipline).

## Why this track exists
Live-scanning `OWASP/NodeGoat` (a real, deliberately-vulnerable app) with the production `sentry
scan` pipeline returned **0 findings** despite the app having ~15 real, documented vulnerabilities.
Root cause (verified, not assumed): the sink/taint catalog is narrow by construction (13 sink
entries + a handful of taint sources across 7 languages, `dispatch/catalog_data/`) and the taint
engine (`collectors/joern_adapter.collapse_flows`) only resolves single-flat-call sources
(`req.get(...)`), never a chained accessor (`req.body.x`, `request.args.get(...)`) — see
`sentry_pipeline_architecture` artifact from this session for the full stage-by-stage audit.
Owner's question: can an LLM agent with direct, read-only graph query access close that coverage
gap faster than hand-authoring catalog entries one at a time?

## What was built
A single-tool (`run_cypher`), hand-rolled loop over the `claude -p` headless CLI — no framework, no
SDK tool schema. ~200 lines, fully readable in one sitting. Mechanism:
1. **Isolation**: `--system-prompt` fully replaces Claude Code's default system prompt (no repo
   CLAUDE.md, no skill list) — must be **re-passed on every call, including `--resume`d ones**
   (verified live: `--resume` alone silently falls back to the default prompt and starts reading
   THIS repo's CLAUDE.md). `--bare` was tried and rejected — forces API-key-only auth, this
   environment is OAuth-authenticated.
2. **Simplification**: turn 1 opens a session (`--session-id`); every later turn uses `--resume
   <id>` and sends ONLY the new query result — no manually re-concatenated growing transcript.
3. **BFS scaffold**: the harness (not the agent) fetches the real file list via Cypher
   (`CpgFile.file_path` — NOT `.name`, a real bug caught and fixed mid-session) and hands it to the
   agent up front so turn 1 isn't spent discovering what exists.
4. **Multi-shape strategy (generic, NOT NodeGoat-tuned — this is standing config for ANY target)**:
   the system prompt requires 4 distinct investigation shapes, not just taint-flow hunting:
   - **Shape A** — data flow (what the deterministic engine already does, just broader).
   - **Shape B** — absence of a control (CSRF/headers/escaping/RBAC/encryption/session security) —
     nothing to trace, has to be checked as presence/absence, not flow.
   - **Shape C** — disabled/reverted protections — mine comments for "fix/disabled/insecure/todo"
     near live code; a cheap, generalizable signal (real codebases have this pattern too).
   - **Shape D** — pattern-in-a-literal (ReDoS-shaped regexes) and dependency-version sweeps
     (`:Dependency` nodes) — neither has anything to do with request flow, so a flow-only sweep
     structurally never finds them.
5. Output is always a `FINAL:` list of **CANDIDATE LEADS** (never a schema `Finding`) — tagged by
   shape + confidence, explicitly not verdicts.

## Live results against NodeGoat (scan_id `b80098aeec3c9040d2a4b45891cd11621540821b`)
- **Ground truth established from NodeGoat's OWN source** (not assumed): its `/tutorial` app
  documents the OWASP Top 10 (2013) + 2 bonus classes (SSRF, ReDoS) = 12 categories, 23
  `// Fix for A...` comment markers, reconciled to **15 distinct exploitable instances**.
- **Run with Shape-A-only prompt (pre-fix), 40-turn ceiling, concluded naturally at turn 23**
  (full transcript: `docs/research/graphrag_agent/run_shapeA_only_6of15.log`): found **6 of 15
  (40%)** — code injection via `eval()`, NoSQL injection via `$where`, IDOR, open redirect, SSRF,
  plaintext password storage — **zero false positives**, but one real mislabel (attributed the
  open-redirect route to the wrong file; the actual vulnerable call has no `CONTAINS_CALL` edge back
  to its file — see collector gap below).
- **Run with the multi-shape (A/B/C/D) prompt, same 40-turn ceiling, concluded naturally at turn
  36** (full transcript: `docs/research/graphrag_agent/run_multishape_13of15.log`): found **13 of 15
  (87%)**, up from 6/15 with Shape-A-only — new hits included Helmet
  security-header removal (A5), SSN/DOB encryption disabled (A6), missing CSRF middleware (A8,
  correctly hedged MEDIUM given it's an absence claim), missing ownership check on the benefits
  endpoint (A7), weak password policy + user-enumeration via distinct error messages (A2), and log
  injection via unsanitized `console.log` (A1-3) — plus a bonus hardcoded session-secret finding not
  in the original 15-item list. **Zero false positives across both runs** — every hit came with
  specific queried evidence; the two non-hits were handled honestly rather than guessed: A9
  (vulnerable dependencies) was reported as genuinely **not checkable** because `:Dependency` nodes
  don't exist for this scan (a real data gap, confirmed by the agent actually running that query and
  getting zero rows — not a skipped shape), and the one XSS-shaped finding it did report was a
  *different* instance than the ground-truth item, self-rated LOW confidence with an explicit caveat
  that auto-escaping might already mitigate it.
- **The open-redirect file mislabel reproduced a THIRD time, with a THIRD different wrong answer**
  (`tutorial.js`, then unset, now `server.js` — real file is `app/routes/index.js`, confirmed
  directly against source each time). This is not noise — it's the same `CONTAINS_CALL` collector
  gap below manifesting consistently: the agent has no reliable file signal for that call, so it
  guesses differently each run. Worth fixing the collector gap before trusting file attribution from
  this pipeline for anything.
- **Harness lesson**: the strict `reply.strip().startswith("FINAL:")` check is too brittle — one run
  ended via the "unparseable reply" fallback path instead of the clean stop, because the model added
  one sentence of preamble before `FINAL:` despite being told not to. Content was complete and
  correct either way, but the harness's own completion-detection should search for `FINAL:` rather
  than require it as the literal first token, before this is trusted for anything unattended.
- **A genuine collector defect surfaced as a side effect, independent of the agent experiment**:
  several real `CpgCall` nodes (the exact `eval(req.body.x)` calls) have **no incoming
  `CONTAINS_CALL` edge from any `CpgFile`** — Joern's collector doesn't wire that edge through calls
  nested inside an arrow function assigned to an object property
  (`this.handler = (req,res) => {...}`). Any query — agent's or a future verdict's — that locates a
  call *by file* will silently miss these, even though `FLOWS_TO` sees them fine. Worth its own fix
  independent of anything else in this track.
- **Separately reconfirmed (not new this track, but re-verified live)**: `sentry-system` has a real
  cross-partition data-integrity bug on `RESOLVES_TO` edges — 90% of one scan's `RESOLVES_TO` edges
  point at nodes from unrelated prior scans (memory `persist-roundtrip-crosspartition-fanout`, bug
  #20). Not caused by this track; just re-surfaced while querying the live DB.

## The hybrid architecture proposed (NOT built — owner is deciding)
Four stages, discussed and design-reviewed this session, not yet scaffolded:
1. **Deterministic pass** (unchanged, runs first) — the trusted floor, stays cheap.
2. **Autonomous discovery** — MCP-backed Cypher tool (real tool-calling, replacing the hand-rolled
   `CYPHER:`/`FINAL:` text protocol used in the PoC) + the multi-shape strategy above. Fed Stage 1's
   Findings as context so it doesn't re-derive what's already certain.
3. **Independent verification** — a SEPARATE, fresh agent (or reuse the existing `fp-check` skill
   already installed in this environment) re-derives each candidate lead from scratch. This is the
   actual trust mechanism that makes "no human per scan" defensible — not the same agent grading its
   own homework.
4. **Promotion, routed by shape**: a verified *repeatable pattern* → proposed catalog
   entry/gate (same inert "proposal in" mechanism the robustness loop already uses, batched for
   owner approval). A verified *one-off instance* → written immediately as a schema `Observation`
   node (distinct label from `Finding` — exists in the schema, barely used), never silently upgraded
   to a trusted `Finding`. Failed verification → logged for calibration, never surfaced.
- **Hard invariant regardless of how much tool-calling gets added**: the agent gets query + propose
  tools, never a tool that writes a trusted `Finding` or schema fact directly. That's what makes
  Stage 3 meaningful.
- **Named cost tradeoff**: today's deterministic-only scan is near-free. This adds a full discovery
  pass (dozens of turns) *plus* one verification pass per lead, per scan — real recurring latency/
  cost, not a one-time build cost. Whether this runs on every scan or is throttled/scheduled is an
  open decision, not yet made.

## NEXT (owner has decided this is the primary track — nothing past the PoC is built yet)
1. **First concrete increment: Stage 2 engineering** — swap the PoC's hand-rolled `CYPHER:`/`FINAL:`
   text protocol for a real MCP Cypher server (a proper tool-schema call instead of a string
   convention I hand-parse), independent of the Stage 3/4 decision. Check whether Neo4j's own
   published MCP server is usable off-the-shelf before hand-rolling one.
2. Then Stage 3 (independent verification — reuse the installed `fp-check` skill rather than
   building a second verifier) and Stage 4 (promotion routed by shape: proposed catalog/gate entry
   vs. schema `Observation` node), in that order — each is its own testable increment, not one big
   build.
3. Two real, separate bugs surfaced along the way that are worth fixing regardless of this track's
   progress: the `CONTAINS_CALL` nested-closure gap, and the `RESOLVES_TO` cross-partition fan-out
   (already tracked, memory `persist-roundtrip-crosspartition-fanout`).
4. `dispatch/cli.py` was also missing its `sys.path` bootstrap (the `./sentry` CLI couldn't run
   standalone) — found and fixed in the same session, unrelated to this track's outcome.

## Discipline reminders
This entire track is explicitly OUTSIDE §0 (owner-directed: "ignore the wall for this"). Nothing
here writes a schema fact, a verdict, or touches `tests/`/`gate_registry.yaml`/`schema/`. If any
part of this graduates into the real system, it re-enters through the normal §1/§2 gate-first
discipline like everything else — this resume doc and the PoC code are not a shortcut around that.
