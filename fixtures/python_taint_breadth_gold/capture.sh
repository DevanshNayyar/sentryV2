#!/usr/bin/env bash
# Capture tiny both-polarity Python taint-breadth CPG exports for G-CATALOG-PY-TAINT (--language pythonsrc).
# Classes: SQLi (cursor.execute) + path-traversal (open). Heavy (JVM per dir); run once.
set -euo pipefail
JP="${JOERN_PARSE:-$HOME/joern/joern-cli/joern-parse}"
JE="${JOERN_EXPORT:-$HOME/joern/joern-cli/joern-export}"
HERE="$(cd "$(dirname "$0")" && pwd)"
PRUNE="$HERE/../docling_cpg/prune_graphson.py"
JVM="-J-XX:+UseG1GC"; WORK="$(mktemp -d)"
capture() { local n="$1" s="$HERE/$1" c="$WORK/$1.bin" e="$WORK/exp_$1"
  rm -rf "$e"; "$JP" $JVM "$s" --language pythonsrc --output "$c" >/dev/null
  "$JE" $JVM --repr=all --format=graphson --out "$e" "$c" >/dev/null
  python3 "$PRUNE" "$e/export.json" "$HERE/$n.graphson.json"; echo "wrote $HERE/$n.graphson.json"; }
for d in sqli_vulnerable sqli_safe path_vulnerable path_safe; do capture "$d"; done
echo "python_taint_breadth_gold capture complete."
