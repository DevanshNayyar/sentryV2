#!/usr/bin/env bash
# Capture tiny both-polarity Java CPG exports for the Tier-2 taint captured-CPG gates
# (G-TAINT-*-E2E). Mirrors fixtures/java_tier1_gold/capture.sh but keeps the DDG: the
# Tier-2 prune retains REACHING_DEF + ARGUMENT edges + IDENTIFIER/LITERAL nodes so the
# FLOWS_TO collapse (collectors/joern_adapter.collapse_flows) survives pruning and the gates
# replay it with no JVM. javasrc2cpg resolves each sink's method_full_name FROM THE IMPORTS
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

# Tier-2 both-polarity source dirs (each vuln + safe). Extend as breadth classes are added.
for d in sqli_vulnerable sqli_safe \
         cmdi_vulnerable cmdi_safe \
         path_vulnerable path_safe \
         redirect_vulnerable redirect_safe \
         xss_vulnerable xss_safe \
         ldap_vulnerable ldap_safe \
         interproc_vulnerable interproc_safe; do
  capture "$d"
done
echo "java_tier2_gold capture complete."
