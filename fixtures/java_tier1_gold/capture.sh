#!/usr/bin/env bash
# Capture tiny both-polarity Java CPG exports for the Java Tier-1 captured-CPG e2e gate
# (G-JAVA-T1-E2E). Mirrors fixtures/java_gold + fixtures/docling_cpg/capture.sh: a minimal
# synthetic source per polarity -> joern-parse (javasrc) -> joern-export graphson -> committed
# fixture. GENERIC: javasrc2cpg resolves each sink's method_full_name FROM THE IMPORTS (no jars
# on the classpath needed), so a standalone file suffices. Heavy (JVM parse per dir); run once.
set -euo pipefail
JP="${JOERN_PARSE:-$HOME/joern/joern-cli/joern-parse}"
JE="${JOERN_EXPORT:-$HOME/joern/joern-cli/joern-export}"
HERE="$(cd "$(dirname "$0")" && pwd)"
JVM="-J-XX:+UseG1GC"
WORK="$(mktemp -d)"

capture() {  # $1 = source dir name (also fixture basename)
  local name="$1"
  local src="$HERE/$name" cpg="$WORK/$name.cpg.bin" exp="$WORK/exp_$name"
  rm -rf "$exp"
  "$JP" $JVM "$src" --language javasrc --output "$cpg" >/dev/null
  "$JE" $JVM --repr=all --format=graphson --out "$exp" "$cpg" >/dev/null
  cp "$exp/export.json" "$HERE/$name.graphson.json"
  echo "wrote $HERE/$name.graphson.json"
}

for d in crypto_vulnerable crypto_safe xxe_vulnerable xxe_safe deser_vulnerable deser_safe; do
  capture "$d"
done
echo "java_tier1_gold capture complete."
