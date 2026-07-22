#!/usr/bin/env bash
# Capture tiny both-polarity JavaScript CPG exports for G-CATALOG-JS-SINK (--language jssrc).
# Mirrors fixtures/python_sink_gold/capture.sh. Heavy (JVM per dir); run once.
set -euo pipefail
JP="${JOERN_PARSE:-$HOME/joern/joern-cli/joern-parse}"
JE="${JOERN_EXPORT:-$HOME/joern/joern-cli/joern-export}"
HERE="$(cd "$(dirname "$0")" && pwd)"
PRUNE="$HERE/../docling_cpg/prune_graphson.py"
JVM="-J-XX:+UseG1GC"; WORK="$(mktemp -d)"
capture() { local n="$1" s="$HERE/$1" c="$WORK/$1.bin" e="$WORK/exp_$1"
  rm -rf "$e"; "$JP" $JVM "$s" --language jssrc --output "$c" >/dev/null
  "$JE" $JVM --repr=all --format=graphson --out "$e" "$c" >/dev/null
  python3 "$PRUNE" "$e/export.json" "$HERE/$n.graphson.json"; echo "wrote $HERE/$n.graphson.json"; }
for d in crypto_vulnerable crypto_safe; do capture "$d"; done
echo "javascript_sink_gold capture complete."
