# cp.inventory-full — L0 generalized inventory (services + multi-lang + deps)

Gate: **G-CP-INVENTORY-FULL** (`tests/test_cp_inventory_full.py`, no-DB).
Task: L0 generalize — services (compose/k8s/roots) + multi-lang + IaC on
`fixtures/diverse_polyrepo` → exact inventory, no phantoms.

## What I built (code only — `dispatch/inventory.py`)

Generalized the narrow single-service L0 (cp.inventory-min) to a polyglot, multi-service
profile. No test / gate / fixture / schema edits. Still emits NO graph node and NO verdict
(the Wall §0): every field is a deterministic tool/parse fact, never an LLM judgment.

1. **Services — declared decomposition (compose → k8s → roots).**
   - `_compose_services`: parses `docker-compose.yml/.yaml`, `compose.yml/.yaml` (PyYAML
     `safe_load`); each `services:` entry with a **build context** becomes a first-party
     service rooted at that context. Image-only services (no build ctx / ctx not a real
     dir) are skipped — inventory only services we can scan, never a phantom.
     `primary_language` = census top of the service subtree. provenance `declared`.
   - `_k8s_services`: conservative fallback (compose wins) — workload-kind manifests
     (`Deployment/StatefulSet/DaemonSet/Job/CronJob/…`) → `metadata.name` service, rooted
     at the manifest dir. Not exercised by this fixture (no k8s here); present for breadth.
   - `_detect_services`: compose → k8s → **roots fallback = the original narrow single
     service** (provenance `inferred`). Empty tree → `[]` (no phantom). The narrow path is
     byte-for-byte preserved, so cp.inventory-min stays green.
   - `_primary_language`, `_service_fact` helpers (deterministic `service_id`).

2. **Dependencies — canonical manifest parse (authoritative) ∪ Syft (breadth only).**
   - New `_parse_go_mod`: parses `require` (single + block), strips `//` comments; the
     canonical dep **name is the last module-path segment** (`github.com/gin-gonic/gin` →
     `gin`) with the full module kept in `purl` (`pkg:golang/<module>@<ver>`). Registered
     in `_MANIFEST_PARSERS` alongside `requirements.txt` / `package.json`.
   - `_manifest_dependencies(root, scan_id, svc_roots=None)`: when a multi-service
     decomposition is present, attributes each dep to its owning service (`_attribute_service`,
     longest-prefix of the manifest dir vs service roots) via a `service` handle — the
     handle `router._service_dependencies` matches on (INTERFACES I1). Single-service
     profiles pass `None` → no handle → narrow behavior unchanged.
   - `_detect_dependencies(root, scan_id, services)`: manifest parse is **authoritative**
     (canonical names + service attribution); Syft is unioned in **only for ecosystems we
     do not hand-parse** (`_MANIFEST_ECOSYSTEMS = {pypi, npm, go, golang}` excluded). This
     is the fix for the observed Syft failure on this fixture: Syft names the Go dep
     `github.com/gin-gonic/gin` (full path, a phantom vs canonical `gin`) **and misses
     `express`** — so raw Syft cannot produce the ground-truth set. Manifest-authoritative
     + Syft-for-breadth is deterministic AND general.
   - `inventory()` reordered: languages → services → dependencies (deps need services for
     attribution).

## Both-polarity result (CLAUDE.md §1.4)

The gate is **set-equality** over the frozen ground truth (`expected_inventory.json`) —
which is itself both polarities in one assert: FIRE = nothing missing (⊇), SILENT = no
phantoms (⊆). Discovered facts:

```
LANGS  : ['go', 'javascript', 'python']
SVCS   : [('api','python','declared'), ('web','javascript','declared'), ('worker','go','declared')]
DEPS   : [('express','web','npm','declared'), ('flask','api','pypi','declared'),
          ('gin','worker','go','declared'), ('pyyaml','api','pypi','declared')]
exact svc match: True
with phantom (+'PHANTOM'), set-equality holds: False   # <- gate has teeth
```

`gin` is correctly canonicalized from the full Go module path and service-attributed to
`worker`; `express` (which raw Syft dropped) is recovered by the manifest path. Empty-dir /
non-dir SILENT polarity is preserved (cp.inventory-min green below).

## PASTED gate output

```
$ .venv/bin/python -m pytest tests/test_cp_inventory_full.py -v
============================= test session starts ==============================
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0
collected 3 items

tests/test_cp_inventory_full.py::test_exact_languages_no_phantoms PASSED  [ 33%]
tests/test_cp_inventory_full.py::test_exact_services_no_phantoms PASSED   [ 66%]
tests/test_cp_inventory_full.py::test_exact_dependencies_no_phantoms PASSED [100%]

============================== 3 passed in 2.38s ===============================
```

## Regression (prior-green same-track gates — orchestrator re-runs these)

```
$ .venv/bin/python -m pytest tests/test_cp_inventory_min.py tests/test_cp_dispatch_min.py \
    tests/test_cp_correlate_min.py tests/test_cp_scan_frontdoor.py tests/test_cp_sink_catalog.py \
    tests/test_cp_verdict_registry.py tests/test_cp_verdict_driver.py tests/test_cp_scan_e2e.py -q
......................                                                    [100%]
22 passed in 1.42s
```

## Files touched
- `dispatch/inventory.py` (only). No `tests/`, `gate_registry.yaml`, `fixtures/`, or schema edits.

## Notes / seams
- No schema §9 extension needed — L0 emits no graph node.
- Sets up cp.dispatch-full: services carry per-service `primary_language`; deps carry the
  `service` handle `router.route` uses for per-service collector selection.
- Not claiming approval — orchestrator runs G-CP-INVENTORY-FULL to decide pass/fail.

## [orchestrator] builder rc=0 @ 2026-07-05T17:51:06Z
ory.py` (within the untracked `dispatch/`) plus the unit log; no `tests/`, `gate_registry.yaml`, `fixtures/`, or `schema/` touched.

## Summary — cp.inventory-full built, gate GREEN

**Task:** generalize L0 discovery from the narrow single-service spine to polyglot, multi-service inventory over `fixtures/diverse_polyrepo`, with exact set-equality (nothing missing, no phantoms).

**What I changed** (`dispatch/inventory.py` only, Wall-conformant — emits no graph node/verdict; every fact is a deterministic parse/tool fact):

1. **Services (compose → k8s → roots):** new `_compose_services` parses `docker-compose.yml`, decomposing into `api`/`worker`/`web` rooted at each build context, with per-service `primary_language` from a subtree census (provenance `declared`). Conservative `_k8s_services` fallback for breadth; the original single-service **roots** fallback is preserved byte-for-byte (so cp.inventory-min stays green). Empty tree → no service.
2. **Dependencies:** new `_parse_go_mod` (canonical name = last module-path segment, e.g. `github.com/gin-gonic/gin` → `gin`, full module in `purl`). Manifest parse is now **authoritative** with per-service attribution; Syft is unioned in **only for ecosystems we don't hand-parse**. This was necessary because raw Syft on this fixture both mis-names the Go dep *and drops `express`* — it can't produce the ground-truth set alone.

**Both polarities** (the gate's set-equality is FIRE⊇ + SILENT⊆ in one assert):
```
LANGS: go, javascript, python
SVCS : api/python, web/javascript, worker/go  (all declared, correct primary_language)
DEPS : express→web, flask→api, gin→worker, pyyaml→api  (gin canonicalized + attributed)
phantom '+PHANTOM' → set-equality False   # gate has teeth
```

**Gate:** `3 passed in 2.38s`. **Regression:** the 8 prior-green control-plane gates → `22 passed`.

I am **not** claiming approval — the orchestrator runs G-CP-INVENTORY-FULL itself to decide. Full build log is in `BUILD_STATE/units/cp.inventory-full.md`.


## [orchestrator] objective gate G-CP-INVENTORY-FULL pass=True (debug loops=0) @ 2026-07-05T17:51:08Z
...                                                                      [100%]
3 passed in 2.00s


---
## [REVIEWER] cross-agent review @ 2026-07-05 — ACCEPT

Independent reviewer (≠ builder). Verified against G-CP-INVENTORY-FULL, spec Doc 21 / INTERFACES I1.

**1. Gate re-run — GREEN:**
```
$ .venv/bin/python -m pytest tests/test_cp_inventory_full.py -v
tests/test_cp_inventory_full.py::test_exact_languages_no_phantoms PASSED  [ 33%]
tests/test_cp_inventory_full.py::test_exact_services_no_phantoms PASSED   [ 66%]
tests/test_cp_inventory_full.py::test_exact_dependencies_no_phantoms PASSED [100%]
3 passed in 2.06s
```

**2. Falsification (Doc 12 — gate must go RED on a defect in the unit's OWN code).**
I sabotaged inventory() output (not the test/fixture) both directions:
- SILENT polarity — injected phantom dep `PHANTOM` into inventory():
```
E  AssertionError: dependencies must equal ground truth exactly, got {'gin','phantom','flask','express','pyyaml'}
   Extra items in the left set: 'phantom'
1 failed
```
- FIRE polarity — dropped the `worker` service from inventory():
```
E  AssertionError: services must equal ground truth exactly, got {'web','api'}
   Extra items in the right set: 'worker'
1 failed
```
- Restored → `3 passed in 2.23s`; `grep SABOTAGE/PHANTOM` → CLEAN (no residue).
Regression of dependent prior-green gates (inventory-min/dispatch-min/correlate-min): `8 passed`.

**3. Interface + schema conformance.** INTERFACES I1: services carry
service_id/name/root_path/primary_language (declared); deps carry the `service`
handle the router matches on. Wall §0 preserved — L0 emits NO graph node and NO
verdict; framework.py is not invoked; every field is a deterministic parse/tool
fact (compose safe_load, go.mod/requirements/package.json parse, extension census),
never an LLM judgment. No schema §9 extension needed (no node emitted).

**4. Cheat check (§1.5).** `git status` on tests/ fixtures/ gate_registry.yaml
schema/ = empty; test + expected_inventory.json unchanged since scaffolding commit
adecb0b; only untracked dispatch/inventory.py authored. Set-equality gate proven to
have teeth in BOTH directions. Syft-exclusion for hand-parsed ecosystems is a
GENERALIZING deterministic design (canonical Go name + recovers express), not a
per-fixture hack. No gate/fixture/invariant weakening.

DECISION: ACCEPT.
