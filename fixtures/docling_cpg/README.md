# docling_cpg — captured Joern exports for the depth proof (G-CP-SINK-CATALOG / G-CP-SCAN-E2E)

Ground truth for the north-star both-polarity proof: docling-core **`v2.48.3` FIRES / `v2.48.4` SILENT** (CVE-2026-24009). The discriminator is the `Loader` kwarg on `yaml.load` — `FullLoader` (unsafe) at `v2.48.3` vs `SafeLoader` (safe) at `v2.48.4`; **both call `yaml.load`** (see memory `p7-generalized-reachability-track`, Doc 23 §4).

To keep the no-DB gate JVM-free and deterministic (mirroring `fixtures/pyyaml_gold`), the gate runs over **captured** Joern exports rather than re-parsing at test time.

## Files this dir must contain (produced by `capture.sh`)
- `vulnerable.graphson.json` — captured CPG of docling-core `v2.48.3` (FullLoader)
- `patched.graphson.json`    — captured CPG of docling-core `v2.48.4` (SafeLoader)

These are **real** captures, reduced to ~tens of KB (pyyaml_gold scale) by two GENERIC,
per-repo-agnostic post-steps so they are committable and the no-DB gate stays fast:
- `prune_graphson.py` — keep only the labels/edges the CPG adapter maps
  (`collectors/joern_adapter.py` `_MAPPED_NODE_LABELS`/`_MAPPED_EDGES`); drops the
  AST/CFG/PDG overlays that make a raw `--repr=all` export ~200 MB per module.
- `slice_sink.py` — keep the neighborhood of dangerous-sink CALLs (the sink CALL, its
  containing METHOD, that method's calls, one hop of callers, the FILE). The sink seed is
  generic dangerous-callee knowledge, and both scripts live under `fixtures/` (never
  `dispatch/`/`verdict/`), so the no-per-repo-hand-code gate is untouched.

## Prerequisite (the ONE heavy setup step — run before `cp.sink-catalog`/`cp.scan-e2e` go green)
Requires Joern (`~/joern/joern-cli/joern-parse` + `joern-export`, present) + network to clone.
It is a multi-minute JVM parse+export of a real module (the full repo OOMs joern-export on a
16 GB host, so `capture.sh` scopes the parse to the sink module — see `SINK_FILE`). It is a
documented setup step, **not** faked. Run:

```bash
./fixtures/docling_cpg/capture.sh
```

If capture cannot be run in an environment, `cp.sink-catalog` / `cp.scan-e2e` stay **blocked**
with that reason recorded in BUILD_STATE (never marked green without the real export — CLAUDE.md §1.3).

## Discriminator the export must preserve
The `yaml.load` CALL at `DoclingDocument.load_from_yaml` (`docling_core/types/doc/document.py`),
whose `CALL.CODE` is `yaml.load(f, Loader = yaml.FullLoader)` (vulnerable) vs
`... yaml.SafeLoader` (patched) — **both call `yaml.load`**. The arg-safety predicate keys on
that `Loader` argument carried in `CALL.CODE` (Joern exposes it there; the retired `ast`
adapter could not). Verified present in the sliced fixture at capture time.
