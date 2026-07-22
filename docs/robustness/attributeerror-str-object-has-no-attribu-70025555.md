# Postmortem — `AttributeError: 'str' object has no attribute 'read_text'`

- **Slug:** `attributeerror-str-object-has-no-attribu-70025555`
- **Surfaced by:** a live `sentry scan` of the owner repo (acceptance run, `SENTRY_ACCEPT_REPO`).
- **Stage:** scan → L4 collect (`dispatch/driver.collect_and_correlate` → `_run_task` → dependency step).

## What happened

The scan front door dispatches a `dependency_collector` task whenever the L0 inventory
attributes dependencies to a service (`dispatch/router.route`). The driver's `_run_task`
resolves the SBOM path via `_resolve_sbom(ctx, args)`, which returns

```python
args.get("sbom_path") or os.path.join(ctx.root, "sbom.json")   # a plain str
```

and passes that **`str`** straight to `DependencyCollector.collect(...)`, whose body did:

```python
sbom = json.loads(sbom_path.read_text())     # str has no .read_text()
```

A `str` has no `.read_text()` — hence `AttributeError: 'str' object has no attribute
'read_text'`. Every *peer* collector (syft, trivy, osv, grype, checkov, opengrep) already
wraps `Path(x).read_text()`; `dependency_collector` was the odd one out that trusted its
caller to hand it a `Path`.

Fixing only the `str`/`Path` mismatch then revealed the **next crash from the same defect
surface**: the owner repo ships no `sbom.json`, so `Path(".../sbom.json").read_text()`
raised `FileNotFoundError`. The conventional `<root>/sbom.json` path is *synthesized* by
the dispatch seam and is expected-absent on the large majority of repos — an SBOM is an
optional artifact, not a guaranteed one.

## Root cause (the CLASS, not the repo)

The dependency step consumed an **optional, caller-synthesized file path unconditionally**,
with two latent assumptions that fail on ordinary inputs:

1. the argument is a `Path` (it is a `str` at the dispatch seam), and
2. the file exists (a conventional SBOM path usually does not).

The same `str`-path assumption existed in two more collectors that take a file-path entry
point and call `Path`-only methods on it: `cpg_adapter.CpgAdapter.normalize` and
`secret_config.{Secret,Config}Collector.collect`.

## The generalizing fix (no per-repo literal, path, or branch)

Edited only allowed paths (`collectors/`, `dispatch/` was reverted to unchanged):

1. **`collectors/dependency_collector.py`** — coerce to `Path` at the boundary
   (`sbom_path = Path(sbom_path)`), the idiom every peer collector uses, so the entry
   point accepts `str` **or** `Path` from any caller. Then treat an **absent** SBOM as
   **honest absence** (`if not sbom_path.is_file(): return self.batch()` → empty facts, no
   bridge — the SILENT polarity `correlate()` already documents), never a fatal crash. A
   present-but-**corrupt** SBOM still fails closed at `json.loads` (fail-closed on bad
   input is preserved; only genuine *absence* degrades gracefully).
2. **`collectors/cpg_adapter.py`** and **`collectors/secret_config.py`** — same boundary
   coercion (`source_path = Path(source_path)`) so the whole class (a `str` filepath
   reaching a collector's `Path`-method entry point) cannot recur across the collector
   surface.

The absence-tolerance lives in the **collector**, not in `_run_task`: the Seam-A gate
`G-CP-CORRELATE-MIN` requires that a dispatch plan containing a dependency task actually
*invokes* `DependencyCollector.collect` (it spies it). A dispatch-level "skip if no file"
guard would defeat that binding proof, so the collector is always invoked and simply
yields nothing when there is nothing to read.

## Proposed gate (inert — a human registers it, CLAUDE.md §2)

`docs/robustness/proposed_gates/attributeerror-str-object-has-no-attribu-70025555.py`,
both polarities over `dependency_collector` and `secret_config` (two instances of the
class), each fed a file it writes to `tmp_path`:

- **KNOWN-BAD input that FIRES on the defect:** a **`str`** path (the exact crash input).
  Pre-fix `collect(str(path))` raised `AttributeError: 'str' object has no attribute
  'read_text'`; the fix accepts it and yields the facts. Reverting the `Path(...)`
  coercion turns this RED (verified — see the ledger).
- **KNOWN-SAFE input that stays SILENT:** a proper **`Path`** object always worked and
  must keep working *identically* (`str`-output == `Path`-output), proving the fix did not
  buy `str`-tolerance by dropping facts.

## Verification

- Proposed gate GREEN on the fixed code; RED (`AttributeError: 'str' object has no
  attribute 'read_text'`) on a temporarily-reverted coercion, while the still-fixed
  `secret_config` case stayed green → the gate discriminates the class.
- `.venv/bin/python -m pytest tests/ -m "not neo4j" -q` → **239 passed, 19 deselected**.
- The live acceptance scan (`SENTRY_ACCEPT_REPO`) now completes: `G-CP-ACCEPTANCE` and the
  live-owner-repo invariant both PASS — the scan extracts something and every invariant
  holds; the original `AttributeError` no longer reproduces.

## Forward note

`_resolve_sbom` synthesizing a conventional `<root>/sbom.json` while `router.route` already
carries the discovered dependency *names* in the task args (`args["dependencies"]`) is a
latent redundancy: the driver re-reads an SBOM file rather than using the names the
inventory found. Out of scope for this class fix (the front door still needs a real
SBOM/purl source to build the flagship bridge), but worth a future control-plane unit.
