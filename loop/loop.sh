#!/bin/bash
# Doc 13 companion — the build loop harness.
# Fresh headless iteration (L1) -> deterministic gate (L2) -> externalize state
# (L3), bounded, with dual-exit (green | budget guard). Never weakens the gate.
#
# Usage:
#   ./loop.sh "<phase objective>" "<gate selector>" [max_iterations] [max_budget_usd]
# Example:
#   ./loop.sh "Phase 2: CPG adapter normalizes Joern output to canonical schema" \
#             'tests/ -m "phase_2 and not neo4j"' 25 5.00
set -uo pipefail

OBJECTIVE="${1:?phase objective required}"
GATE_SELECTOR="${2:?pytest gate selector required}"
MAX_ITERS="${3:-25}"
MAX_BUDGET="${4:-5.00}"

PROGRESS="PROGRESS.md"
FAILURES="FAILURES.md"
[ -f "$PROGRESS" ] || cp PROGRESS.template.md "$PROGRESS"
[ -f "$FAILURES" ] || cp FAILURES.template.md "$FAILURES"

run_gate() {            # L2: the fixed gate. exit 0 = pass.
  pytest $GATE_SELECTOR -q
}

iter=0
while [ "$iter" -lt "$MAX_ITERS" ]; do
  iter=$((iter + 1))
  echo "=================== L1 generate — iteration ${iter}/${MAX_ITERS} ==================="

  # Fresh session each iteration (NOT --resume): CLAUDE.md + skills auto-load,
  # state comes from PROGRESS.md/FAILURES.md. No --bare (it would strip those).
  PROMPT="Do ONE unit of work toward this phase gate, then stop.
Phase objective: ${OBJECTIVE}
Read PROGRESS.md (done so far) and FAILURES.md (last failing gate output) first.
Change CODE to make the gate pass. Do NOT edit the gate, the fixtures, or any
contract/invariant. Obey CLAUDE.md (the Wall, schema conformance, provenance)."

  RESULT_JSON=$(claude -p "$PROMPT" \
      --output-format json \
      --permission-mode acceptEdits \
      --allowedTools "Read,Edit,Write,Bash" \
      --max-turns 30 \
      --max-budget-usd "$MAX_BUDGET")
  ITER_EXIT=$?

  COST=$(echo "$RESULT_JSON" | jq -r '.total_cost_usd // "?"' 2>/dev/null)
  TURNS=$(echo "$RESULT_JSON" | jq -r '.num_turns // "?"' 2>/dev/null)
  echo "iteration ${iter}: exit=${ITER_EXIT} turns=${TURNS} cost_usd=${COST}"

  echo "=================== L2 verify — running the fixed gate ==================="
  GATE_OUTPUT=$(run_gate 2>&1)
  GATE_EXIT=$?
  echo "$GATE_OUTPUT"

  echo "=================== L3 compact — externalizing objective state ==================="
  if [ "$GATE_EXIT" -eq 0 ]; then
    {
      echo ""
      echo "## $(date -u +%FT%TZ) — iteration ${iter}: GATE GREEN"
      echo "objective: ${OBJECTIVE}"
      echo "gate: ${GATE_SELECTOR}"
      echo '```'
      echo "$GATE_OUTPUT" | tail -n 15
      echo '```'
    } >> "$PROGRESS"
    echo ""
    echo ">>> SUCCESS: gate green for this phase. Stopping. Await human approval (L0)."
    echo ">>> Per CLAUDE.md the loop does NOT auto-advance to the next phase."
    exit 0
  else
    {
      echo ""
      echo "## $(date -u +%FT%TZ) — iteration ${iter}: GATE RED (objective output, no narrative)"
      echo "gate: ${GATE_SELECTOR}"
      echo '```'
      echo "$GATE_OUTPUT" | tail -n 40
      echo '```'
    } >> "$FAILURES"
  fi

  # dual-exit guard: the iteration itself hit the turn/budget limit (non-zero)
  if [ "$ITER_EXIT" -ne 0 ]; then
    echo ">>> STOP: iteration hit --max-turns/--max-budget-usd guard (exit ${ITER_EXIT})."
    echo ">>> Latest failing gate output is in ${FAILURES}. Await human inspection."
    exit "$ITER_EXIT"
  fi
done

echo ">>> STOP: reached MAX_ITERS=${MAX_ITERS} without a green gate."
echo ">>> Latest failing gate output is in ${FAILURES}. Await human inspection."
exit 1
