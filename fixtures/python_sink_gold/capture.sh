#!/usr/bin/env bash
# Capture tiny both-polarity Python CPG exports for the catalog-breadth SINK gates
# (G-CATALOG-PY-SINK). Mirrors fixtures/python_taint_gold/capture.sh (--language pythonsrc).
# Sink-catalog classes are single-call arg/symbol predicates (reachable_dangerous_sink) — no taint
# flow needed — but --repr=all + the shared prune are reused unchanged. Heavy (JVM per dir); run once.
set -euo pipefail
JP="${JOERN_PARSE:-$HOME/joern/joern-cli/joern-parse}"
JE="${JOERN_EXPORT:-$HOME/joern/joern-cli/joern-export}"
HERE="$(cd "$(dirname "$0")" && pwd)"
PRUNE="$HERE/../docling_cpg/prune_graphson.py"
JVM="-J-XX:+UseG1GC"
WORK="$(mktemp -d)"

capture() {
  local name="$1"
  local src="$HERE/$name" cpg="$WORK/$name.cpg.bin" exp="$WORK/exp_$name"
  rm -rf "$exp"
  "$JP" $JVM "$src" --language pythonsrc --output "$cpg" >/dev/null
  "$JE" $JVM --repr=all --format=graphson --out "$exp" "$cpg" >/dev/null
  python3 "$PRUNE" "$exp/export.json" "$HERE/$name.graphson.json"
  echo "wrote $HERE/$name.graphson.json"
}

for d in crypto_vulnerable crypto_safe; do
  capture "$d"
done
echo "python_sink_gold capture complete."
