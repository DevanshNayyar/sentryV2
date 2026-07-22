#!/usr/bin/env bash
# Sentry v2 — session context assembler.
#
# Given a build-plan phase id, prints ONE bundle with everything a fresh build
# session needs: the phase objective + dependencies + exit criteria (from
# build_plan.yaml), every gate it must pass (from gate_registry.yaml), the design
# docs to read, and the exact loop/verify commands. Pulled LIVE from the contract
# files so it never drifts.
#
# Usage:  ./scripts/kickoff.sh P3
#         ./scripts/kickoff.sh           # defaults to P0
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"
PHASE="${1:-P0}"
[ -f .venv/bin/activate ] && source .venv/bin/activate

PHASE="$PHASE" python3 - <<'PY'
import os, glob, sys
try:
    import yaml
except ImportError:
    sys.exit("pyyaml not available — run inside the venv (source .venv/bin/activate).")

phase_id = os.environ["PHASE"]
plan = yaml.safe_load(open("build_plan.yaml"))
reg  = yaml.safe_load(open("gate_registry.yaml"))
gates = {g["id"]: g for g in reg["gates"]}

ph = next((p for p in plan["phases"] if p["id"] == phase_id), None)
if not ph:
    ids = ", ".join(p["id"] for p in plan["phases"])
    sys.exit(f"unknown phase {phase_id!r}. Known: {ids}")

bar = "=" * 72
print(bar)
print(f"  KICKOFF CONTEXT — {ph['id']}: {ph['name']}")
print(bar)

print("\n## objective")
print(" ", " ".join(ph.get("build_unit", "").split()))

print("\n## depends on (must be green + approved first)")
print(" ", ph.get("depends_on") or "nothing (entry point)")

if ph.get("precondition"):
    print("\n## precondition")
    print(" ", ph["precondition"])

print("\n## exit criteria (definition of done)")
print(" ", " ".join(ph.get("exit_criteria", "").split()))

print("\n## design docs to READ before writing code")
for d in ph.get("docs", []):
    num = "".join(c for c in d.split()[0] if c.isdigit())
    hits = glob.glob(f"docs/**/{num}_*.md", recursive=True) if num else []
    pend = " (PENDING — write this doc first)" if "pending" in d.lower() else ""
    if hits:
        for h in hits:
            print(f"  - {h}{pend}")
    else:
        print(f"  - doc {d}{pend}")
print("  - schema/schema.json   (the contract — write ONLY what it declares)")
print("  - CLAUDE.md            (auto-loads; the Wall + build-loop discipline)")

print("\n## gates this phase must pass")
g = ph.get("gate", {})
for gid in g.get("ids", []):
    gate = gates.get(gid)
    if not gate:
        print(f"  - {gid}  (NOT in gate_registry.yaml — registry drift!)")
        continue
    asserts = " ".join(gate.get("asserts", "").split())
    print(f"  - {gid}: {asserts}")
    print(f"      selector : {gate.get('selector','?')}")
    print(f"      pass_when: {gate.get('pass_when','?')}")

print("\n## run it")
nodb = g.get("selector_nodb")
graph = g.get("selector_graph")
if nodb:
    print(f"  fast (no DB) : pytest {nodb} -v")
if graph:
    print(f"  graph (DB up): pytest {graph} -v")
print(f"  drive to green via the loop (from loop/):")
sel = graph or nodb or 'tests/ -v'
print(f"    cd loop && ./loop.sh \"{ph['id']}: {ph['name']}\" '{sel}' 25 5.00")

print("\n## the rhythm")
print("  one unit of work -> run the gate -> paste REAL output -> human approves -> next.")
print("  never edit the gate/fixtures/contract to pass. red gate => change code, re-run same gate.")
print(bar)
PY
