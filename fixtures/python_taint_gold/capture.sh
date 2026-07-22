#!/usr/bin/env bash
# Capture tiny both-polarity Python CPG exports for the catalog-breadth taint gates
# (G-CATALOG-PY-*). Mirrors fixtures/java_tier2_gold/capture.sh exactly except --language pythonsrc
# and the source dirs. Keeps the DDG (REACHING_DEF + ARGUMENT edges) so the FLOWS_TO collapse
# (collectors/joern_adapter.collapse_flows) survives pruning and the gate replays it with no JVM.
# Heavy (JVM parse per dir); run once. pythonsrc is DYNAMIC_DISPATCH, so sink/source matching
# leans on the call-site-regex callee, not a resolved method_full_name (blueprint §4/§5a).
set -euo pipefail
JP="${JOERN_PARSE:-$HOME/joern/joern-cli/joern-parse}"
JE="${JOERN_EXPORT:-$HOME/joern/joern-cli/joern-export}"
HERE="$(cd "$(dirname "$0")" && pwd)"
PRUNE="$HERE/../docling_cpg/prune_graphson.py"
JVM="-J-XX:+UseG1GC"
WORK="$(mktemp -d)"

capture() {  # $1 = source dir name (also fixture basename)
  local name="$1"
  local src="$HERE/$name" cpg="$WORK/$name.cpg.bin" exp="$WORK/exp_$name"
  rm -rf "$exp"
  "$JP" $JVM "$src" --language pythonsrc --output "$cpg" >/dev/null
  "$JE" $JVM --repr=all --format=graphson --out "$exp" "$cpg" >/dev/null
  python3 "$PRUNE" "$exp/export.json" "$HERE/$name.graphson.json"
  echo "wrote $HERE/$name.graphson.json"
}

# Extend this list as breadth classes are added (sqli/path/redirect/xss share this dir).
for d in cmdi_vulnerable cmdi_safe; do
  capture "$d"
done
echo "python_taint_gold capture complete."
