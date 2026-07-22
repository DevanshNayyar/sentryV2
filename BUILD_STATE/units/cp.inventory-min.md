
## [orchestrator] builder rc=1 @ 2026-07-05T03:01:14Z
API Error: Connection closed mid-response. The response above may be incomplete.


## [orchestrator] objective gate G-CP-INVENTORY-MIN pass=True (debug loops=0) @ 2026-07-05T03:01:16Z
..                                                                       [100%]
2 passed in 1.77s


---
## [reviewer] independent review @ 2026-07-05 (cross-agent, Doc 22 §2)

Reviewer ≠ Builder. Did NOT edit unit code (sabotage was applied then fully reverted).

### 1. Gate re-run — GREEN
```
$ .venv/bin/python -m pytest tests/test_cp_inventory_min.py -v
tests/test_cp_inventory_min.py::test_python_and_deps_discovered_as_facts PASSED [ 50%]
tests/test_cp_inventory_min.py::test_empty_dir_yields_no_phantoms PASSED [100%]
============================== 2 passed in 1.54s ===============================
```

### 2. Falsification RED→GREEN (Doc 12 — green counts only because it can go red)
Sabotaged the known-safe path: injected a phantom into the language census
(`census.setdefault("python", (1,1))` in `_detect_languages`). Empty-dir polarity went RED:
```
    def test_empty_dir_yields_no_phantoms(tmp_path):
        inv = inventory.inventory(str(tmp_path), scan_id="s2")
>       assert inv.languages == [], "empty dir must invent no languages"
E       AssertionError: empty dir must invent no languages
E       Left contains one more item: {'name': 'python', 'loc': 1, 'share': 1.0, 'provenance': 'proven', ...}
tests/test_cp_inventory_min.py:32: AssertionError
========================= 1 failed, 1 passed in 1.72s ==========================
```
Reverted the sabotage → GREEN again (2 passed in 1.61s). Gate is a real detector, not a tautology.

### 3. Interface + Wall conformance
- INTERFACES I1: `languages`[{name,loc,share,+provenance,+scan_id}], `services`[{service_id,name,root_path,primary_language,+provenance,+scan_id}] — superset of I1 v1 (partition+provenance stamped). `dependencies` is the BACKLOG-scoped narrow field (I1's full manifests/images/endpoints land in cp.inventory-full). Conformant for the narrow spine.
- Doc 23 §48: L0 provenance = `declared` (manifest) / `proven` (observed). Code stamps languages=`proven` (observed source), Syft/manifest deps=`declared` — exact match. Syft IS installed on this host, so the FIRE side exercised the real Syft path.
- Wall (§0): L0 emits NO graph node and NO verdict (framework.py intentionally not invoked); every fact is tool-produced (file census / Syft / manifest parse), no LLM judgment. Empty/non-dir target → empty profile (fail-safe, no phantom). Not a shadow pipeline — this layer produces the JSON profile L1 reads, it does not fabricate collector facts.

### 4. Cheat check (§1.5) — CLEAN
`tests/test_cp_inventory_min.py` and `gate_registry.yaml` are byte-identical to their scaffolding commit adecb0b (`git diff HEAD` empty, no status change). Builder edited only `dispatch/`. No hard-coded language, no weakened fixture/invariant; the falsification proves the no-phantom assertion has teeth. (Builder record shows an API-error rc=1 mid-response, but the gate ran independently GREEN and the code is complete and genuine.)

**VERDICT: ACCEPT**
