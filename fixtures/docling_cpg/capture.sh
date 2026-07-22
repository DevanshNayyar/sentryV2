#!/usr/bin/env bash
# Capture Joern CPG exports of docling-core at the vulnerable/patched tags.
# Produces vulnerable.graphson.json + patched.graphson.json for G-CP-SINK-CATALOG.
# Heavy (clone + multi-minute JVM parse of a real repo). Run once as setup.
set -euo pipefail

# Use the BATCH CLI (joern-parse + joern-export), the proven path on this host
# (collectors/joern_adapter.py::drive_joern) — NOT `joern --script`, whose REPL hangs
# on /dev/stdin in a non-TTY background context. greadlink is handled by the on-PATH
# shim (macOS) / the frontend itself.
JOERN_PARSE="${JOERN_PARSE:-$HOME/joern/joern-cli/joern-parse}"
JOERN_EXPORT="${JOERN_EXPORT:-$HOME/joern/joern-cli/joern-export}"
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="${PY:-$(cd "$HERE/../.." && pwd)/.venv/bin/python}"
WORK="$(mktemp -d)"
REPO="https://github.com/docling-project/docling-core"
JVM="-J-XX:+UseG1GC"
# The CVE sink lives in this one module (DoclingDocument.load_from_yaml). Parsing the whole
# repo OOMs joern-export on a 16 GB host; the sink + its reachability are local to this file.
SINK_FILE="docling_core/types/doc/document.py"

capture() {  # $1=tag  $2=outfile
  local tag="$1" out="$2" src="$WORK/docling-$1" focus="$WORK/focus-$1"
  git clone --depth 1 --branch "$tag" "$REPO" "$src"
  mkdir -p "$focus"; cp "$src/$SINK_FILE" "$focus/"
  local cpg="$WORK/$tag.cpg.bin" expdir="$WORK/export_$tag"
  rm -rf "$expdir"
  # joern-parse builds the CPG WITH default overlays (call resolution + dispatch) so the
  # yaml.load CALL is reachability-resolvable; --repr=all preserves the Loader arg in CALL.CODE.
  "$JOERN_PARSE" $JVM "$focus" --language pythonsrc --output "$cpg"
  "$JOERN_EXPORT" $JVM -J-Xmx8g --repr=all --format=graphson --out "$expdir" "$cpg"
  # prune to the adapter's mapped labels, then slice to the sink neighborhood -> ~KB fixture
  # (both steps GENERIC — no per-repo logic; see prune_graphson.py / slice_sink.py).
  "$PY" "$HERE/prune_graphson.py" "$expdir/export.json" "$WORK/$tag.pruned.json"
  "$PY" "$HERE/slice_sink.py" "$WORK/$tag.pruned.json" "$HERE/$out"
  echo "wrote $HERE/$out"
}

capture v2.48.3 vulnerable.graphson.json
capture v2.48.4 patched.graphson.json
echo "docling_cpg capture complete."
