"""Proof-of-concept: an agent that queries the persisted Sentry graph directly.

ONE tool only: run_cypher(query). No framework, no SDK tool-calling — a hand-rolled
loop over the `claude -p` headless CLI (the same pattern harness/verify_repo.py
already uses). Two things had to be fixed after the first run to make this trustworthy:

1. ISOLATION: `--system-prompt` fully REPLACES Claude Code's default system prompt —
   no repo CLAUDE.md, no skill list, no default persona. But it must be re-passed on
   EVERY call, including resumed ones — `--resume` on its own silently falls back to
   the default system prompt (verified live: turn 2 without re-passing it started
   reading THIS repo's CLAUDE.md and talking about PR #24). `--disable-slash-commands`
   is added as defense in depth against skill-list leakage. `--bare` was tried first
   and rejected: it forces API-key-only auth and this session is OAuth-authenticated.

2. SIMPLIFICATION: turn 1 used --session-id to start a session; every later turn uses
   --resume <same-id> and sends ONLY the new tool result, not the whole transcript
   re-concatenated by hand. Claude Code's own session state carries the history, so
   this script never builds or resends a growing prompt string.

Output is printed as CANDIDATE LEADS only — nothing here writes a schema Finding.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import uuid
from pathlib import Path

from neo4j import GraphDatabase

NEO4J_URI = "bolt://localhost:7687"
NEO4J_AUTH = ("neo4j", "sentry_admin_changeme")
DATABASE = "sentry-system"
MODEL = "sonnet"
EFFORT = "high"
# A generous CEILING, not a target — the agent is told explicitly it may (and should)
# answer FINAL as soon as it has covered everything, rather than burning every turn.
MAX_TURNS = 40
# Run the subprocess from a directory with no CLAUDE.md, belt-and-suspenders alongside
# --system-prompt (which should make this moot, but cwd isolation is free insurance).
NEUTRAL_CWD = Path(__file__).resolve().parent

_WRITE_KEYWORDS = re.compile(r"\b(CREATE|MERGE|DELETE|SET|REMOVE|DROP|DETACH)\b", re.IGNORECASE)

SYSTEM = """You are a graph-querying security analyst. You have EXACTLY ONE TOOL: one
read-only Cypher query per turn against a Neo4j graph (database `sentry-system`) built
from a static-analysis scan.

Schema you can rely on (Joern CPG facts, all nodes carry `scan_id`):
  (:CpgFile {{file_path}})
  (:CpgModule {{name}})
  (:CpgMethod {{name, full_name}})
  (:CpgCall {{name, code, method_full_name}})   -- `code` is the raw source text of the call
  (:CpgParameter {{name}})
  (:Dependency), (:Service), (:EntryPoint), (:Endpoint)
Edges: (:CpgFile)-[:CONTAINS_CALL]->(:CpgCall), (:CpgCall)-[:FLOWS_TO {{arg_index}}]->(:CpgCall)
       (taint dataflow), (:CpgCall)-[:RESOLVES_TO]->(:CpgMethod), (:CpgMethod)-[:DEFINED_IN]->(:CpgFile)

A SEPARATE deterministic verdict engine already covers a narrow, fixed catalog of
hand-picked dangerous sinks/taint sources per language (e.g. os.system, yaml.load, a
handful of others). Your job is to look for PLAUSIBLE vulnerabilities OUTSIDE that fixed
catalog — and NOT ONLY data-flow bugs. Real apps have (at least) FOUR different shapes of
vulnerability, and each needs a DIFFERENT kind of query, not just more of the same kind:

  SHAPE A — DATA FLOW (attacker input reaches a dangerous operation). Trace it: follow
  FLOWS_TO edges, read CpgCall.code, look for request-derived input reaching an operation
  the catalog wouldn't recognize (a template/query/exec/redirect/outbound-fetch/log call
  built from unsanitized input, etc.).

  SHAPE B — ABSENCE OF A CONTROL (nothing flows anywhere; the bug is that a standard
  protection is missing or disabled). Nothing to trace here — instead, enumerate the
  standard protections a real app of this kind should have (CSRF protection on
  state-changing routes, security headers, output encoding/escaping in templates,
  encryption of sensitive fields at rest, role/permission checks on privileged
  operations, secure password hashing/comparison, secure session handling) and CHECK
  EACH ONE for whether the safe pattern is actually present and wired in — do not assume
  absence just because you didn't stumble onto it via a flow query.

  SHAPE C — DISABLED OR REVERTED PROTECTIONS. Security fixes that were written and then
  commented out or dead-code'd are a real, common bug pattern (not hypothetical) —
  actively search CpgCall.code / comments for hedge language: "fix", "todo", "disabled",
  "insecure", "temporary", "workaround", "vulnerable". A disabled fix sitting right next
  to live vulnerable code is a strong, cheap signal — mine for it explicitly, don't wait
  to stumble onto it.

  SHAPE D — PATTERN-IN-DATA, not pattern-in-call-graph. Some dangerous operations look
  completely benign as a call (e.g. a regex `.test()`/`.match()`) because the danger is
  in the CONTENT of a literal, not the call itself. For any regex literal reachable from
  tainted input, inspect its text for known-dangerous shapes (nested/overlapping
  quantifiers like `(a+)+`, `(x*)*` — catastrophic backtracking / ReDoS). Also check
  :Dependency nodes for suspicious or clearly outdated package versions, independent of
  any request flow — a vulnerable dependency has nothing to do with what the app's
  routes do.

Do not conclude after only covering Shape A. A thorough sweep means addressing all four
shapes, not just tracing more flows.

The repo has these {file_count} files (your BFS map — do not conclude until every one has
been at least swept under Shape A, AND shapes B/C/D have been checked at least once each
across the codebase as a whole):
{file_list}

TRAVERSAL STRATEGY — BREADTH-FIRST, not depth-first, WITHIN each shape:
  1. Sweep ALL request-derived source calls (req.*, params, body, query, headers,
     session) across the WHOLE graph in one query — never scope a sweep to a single
     file first.
  2. From ALL sources found, expand FLOWS_TO ONE HOP across the ENTIRE frontier before
     going deeper on any single one. Only after every source has been checked at hop 1
     do you expand any of them to hop 2, then hop 3, etc.
  3. Only pull the full CpgCall.code (the expensive, verbose read) for a call once it
     is already a genuine candidate sink from the hop expansion above — not while still
     surveying.
  4. Do NOT fixate on the first interesting lead and chase it to a conclusion while
     other files/sources/shapes remain unexamined. Finish the current level/shape across
     every candidate first, THEN go deep on what survived.
  5. Keep a running mental checklist of which of the {file_count} files you've swept for
     Shape A, and whether you've run at least one deliberate pass each for B, C, and D.

Respond with EXACTLY ONE of these two forms, nothing else, no preamble, no markdown:
CYPHER: <one Cypher query, always filtered by scan_id = "{scan_id}">
FINAL: <candidate findings as a short numbered list — each tagged with its SHAPE
(A/B/C/D), the SPECIFIC node/call evidence you queried, and an explicit confidence
LOW/MEDIUM/HIGH. Label every item a CANDIDATE LEAD, not a confirmed finding. End with one
line per shape stating whether you actually ran a deliberate pass for it (not just
whether it found something) — a shape you never checked is different from a shape you
checked and found nothing.

You have a CEILING of {max_turns} turns (this is turn {turn}) — that is a safety limit,
NOT a target. The moment every file has been swept and every promising flow traced to a
conclusion with no new leads left, answer FINAL immediately — do not keep querying just
because turns remain.
"""


def run_cypher(driver, scan_id: str, query: str) -> dict:
    if _WRITE_KEYWORDS.search(query):
        return {"error": "read-only demo — write keywords are blocked"}
    try:
        with driver.session(database=DATABASE) as s:
            result = s.run(query, scan_id=scan_id)
            rows = [dict(r) for r in result]
            return {"row_count": len(rows), "rows": rows[:25]}
    except Exception as exc:  # noqa: BLE001 — surface any Cypher error straight back to the model
        return {"error": f"{exc.__class__.__name__}: {exc}"}


def call_claude(session_id: str, message: str, system: str, first: bool) -> str:
    cmd = [
        "claude", "-p", "--model", MODEL, "--effort", EFFORT,
        # Re-passed on EVERY call, resumed or not — see module docstring point 1.
        "--system-prompt", system,
        "--disable-slash-commands",
        "--disallowed-tools",
        "Bash,Read,Write,Edit,Grep,Glob,WebFetch,WebSearch,Agent,Task,NotebookEdit",
        "--permission-mode", "dontAsk",
    ]
    cmd += ["--session-id", session_id] if first else ["--resume", session_id]
    cmd += [message]
    r = subprocess.run(cmd, text=True, capture_output=True, timeout=180, cwd=str(NEUTRAL_CWD))
    if r.returncode != 0:
        return f"FINAL: subprocess failed rc={r.returncode} stderr={r.stderr[:500]} stdout={r.stdout[:500]}"
    return (r.stdout or "").strip()


def _bootstrap_file_list(driver, scan_id: str) -> list[str]:
    """Fetched by THIS script, not the agent — a deterministic BFS scaffold handed to
    it up front so turn 1 isn't spent discovering what files exist."""
    with driver.session(database=DATABASE) as s:
        rows = s.run(
            "MATCH (f:CpgFile {scan_id: $scan_id}) RETURN f.file_path AS file_path ORDER BY file_path",
            scan_id=scan_id,
        )
        return [r["file_path"] for r in rows]


def main(scan_id: str) -> None:
    driver = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)
    session_id = str(uuid.uuid4())
    files = _bootstrap_file_list(driver, scan_id)
    file_list = "\n".join(f"  - {f}" for f in files) or "  (file names not recorded)"
    message = f"Investigate scan_id = {scan_id}. Begin your breadth-first sweep."

    for turn in range(1, MAX_TURNS + 1):
        system = SYSTEM.format(
            scan_id=scan_id, max_turns=MAX_TURNS, turn=turn,
            file_count=len(files), file_list=file_list,
        )
        print(f"\n{'='*70}\nTURN {turn} — sending: {message[:200]!r}\n{'='*70}")
        reply = call_claude(session_id, message, system, first=(turn == 1))
        print(reply)

        if reply.strip().startswith("FINAL:"):
            print(f"\n{'='*70}\nDONE — candidate leads above are NOT verdicts, unreviewed\n{'='*70}")
            break

        m = re.match(r"CYPHER:\s*(.+)", reply.strip(), re.DOTALL)
        if not m:
            print("\n!! unparseable reply (protocol violation) — stopping")
            break

        query = m.group(1).strip()
        result = run_cypher(driver, scan_id, query)
        rendered = json.dumps(result, indent=2, default=str)[:3000]
        print(f"\n--- query result ---\n{rendered}")
        message = f"[query result]\n{rendered}"
    else:
        print(f"\n{'='*70}\nran out of turns ({MAX_TURNS}) without a FINAL answer\n{'='*70}")

    driver.close()


if __name__ == "__main__":
    scan_id = sys.argv[1] if len(sys.argv) > 1 else "b80098aeec3c9040d2a4b45891cd11621540821b"
    main(scan_id)
