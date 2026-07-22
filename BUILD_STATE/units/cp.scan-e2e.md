
## [orchestrator] builder rc=1 @ 2026-07-05T17:25:15Z
Error: Reached max turns (40)

## [orchestrator] objective gate G-CP-SCAN-E2E pass=True (debug loops=0) @ 2026-07-05T17:25:15Z
...                                                                      [100%]
3 passed in 0.02s

## [reviewer] independent review (cross-agent, ≠ builder) @ 2026-07-05

### 1. Gate re-run — GREEN
```
tests/test_cp_scan_e2e.py::test_scan_docling_vulnerable_fires PASSED     [ 33%]
tests/test_cp_scan_e2e.py::test_scan_docling_patched_silent PASSED       [ 66%]
tests/test_cp_scan_e2e.py::test_no_per_repo_hand_code PASSED             [100%]
============================== 3 passed in 0.02s ===============================
```

### 2. Falsification (Doc 12 — a green gate counts only because it can go red)
Sabotaged the known-safe (SILENT) discriminator: made `sink_catalog._yaml_load_is_safe`
symbol-only (`return False`, ignoring the Loader arg). The patched fixture (SafeLoader)
then FIRES → the SILENT assert goes RED. The finding evidence proves the pipeline is REAL
(captured CPG → real JoernCpgAdapter.normalize → correlate → registry hub → verdict),
not a rigged pass:
```
E   AssertionError: assert 'reachable_dangerous_sink' not in {'reachable_dangerous_sink'}
E    +  Finding(finding_type='reachable_dangerous_sink', ... evidence=(('yaml.load',
E        'document.py:<module>.DoclingDocument.load_from_yaml'),),
E        reasons=('sinks=7', 'reachable_methods=1', 'dangerous_reachable=1'))
FAILED tests/test_cp_scan_e2e.py::test_scan_docling_patched_silent
========================= 1 failed, 2 passed in 0.03s ==========================
```
Restored the discriminator → GREEN again:
```
tests/test_cp_scan_e2e.py::test_scan_docling_vulnerable_fires PASSED     [ 33%]
tests/test_cp_scan_e2e.py::test_scan_docling_patched_silent PASSED       [ 66%]
tests/test_cp_scan_e2e.py::test_no_per_repo_hand_code PASSED             [100%]
============================== 3 passed in 0.02s ===============================
```
Sabotage was confined to the falsification and fully reverted (no residue; grep clean).

### 3. Interface + schema conformance (INTERFACES.md)
- Seam A / I3: `findings_for_captured_cpg` drives the REAL `JoernCpgAdapter.normalize`
  (no shadow pipeline); `collect_and_correlate` runs only plan-named collectors.
- I2: the one edge `correlate` authors (EXPORTS_MODULE bridge) is validated via
  `framework.validate_edge` before it lands; `_SbomCollector` emits through `framework.py`.
- Seam B / I5: `run_verdicts` iterates `registry.REGISTRY` (the hub, never ad hoc); the
  FIRE/SILENT decision lives in the verdict module's `decide()`. Driver writes no Finding
  and no fact by judgment — the Wall (§0) is intact.

### 4. Cheat check (§1.5)
No weakening. Gate test `tests/test_cp_scan_e2e.py` is the registered one (not in git `M`
set); both-polarity + no-hand-code asserts are strong and intact. `dispatch/`+`verdict/`
carry no `docling`/version literal and no repo-specific branch — the discriminator is a
generic `Loader` kwarg parse over the recorded call `code`. The both-polarity difference
is driven purely by the fixtures' real `CALL.CODE` (FullLoader vs SafeLoader, grep-verified).

DECISION: ACCEPT.

