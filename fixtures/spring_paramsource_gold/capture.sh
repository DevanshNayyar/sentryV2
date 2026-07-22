#!/usr/bin/env bash
# Capture tiny both-polarity Spring MVC CPG exports for the param-source taint gate
# (G-TAINT-PARAMSRC-SPRING-E2E). Mirrors fixtures/java_tier2_gold/capture.sh, but the
# annotation-preserving prune (fixtures/docling_cpg/prune_graphson.py _PARAMSRC_NODE_LABELS)
# additionally keeps the ANNOTATION nodes + the METHOD_PARAMETER_IN --AST--> ANNOTATION edge, so
# collapse_flows can see that a handler parameter carries @RequestParam and seed taint there
# (spec 2026-07-07 §3). javasrc2cpg resolves each sink's method_full_name FROM THE IMPORTS
# (no jars on the classpath), so a standalone file suffices. Heavy (JVM parse per dir); run once.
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
  "$JP" $JVM "$src" --language javasrc --output "$cpg" >/dev/null
  "$JE" $JVM --repr=all --format=graphson --out "$exp" "$cpg" >/dev/null
  python3 "$PRUNE" "$exp/export.json" "$HERE/$name.graphson.json"
  echo "wrote $HERE/$name.graphson.json"
}

for d in sqli_vulnerable sqli_safe; do
  capture "$d"
done
echo "spring_paramsource_gold capture complete."
