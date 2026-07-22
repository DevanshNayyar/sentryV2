# catalog.typescript.reuse — build/review record

**Track:** catalog_breadth (Phase 3). **Gate:** G-CATALOG-TS-REUSE. **may_edit:** `dispatch/catalog_data/` only.

## THIS IS A REUSE / VERIFICATION UNIT — the builder adds NO new data.
The existing JavaScript weak-crypto entry (`dispatch/catalog_data/javascript_sinks.py`:
`crypto.createHash`) ALREADY fires on the TypeScript capture. TypeScript is captured by the shared
jssrc2cpg frontend, so `crypto.createHash('md5')` resolves to the SAME bare `crypto.createHash` and
matches the SAME string-arg predicate (`_message_digest_is_safe`). **The gate is GREEN with ZERO new data.**

## Gate + fixtures (human §2) — DONE
- Fixtures `fixtures/typescript_reuse_gold/{crypto_vulnerable,crypto_safe}/app.ts` + `capture.sh` (jssrc) → committed `*.graphson.json`.
- Gate `tests/test_catalog_typescript_reuse_e2e.py`, registered `G-CATALOG-TS-REUSE`.

## Spike (verified against the real jssrc2cpg capture of .ts sources, CURRENT catalog, no injection)
- `crypto.createHash('md5')` resolves to the bare `crypto.createHash` (matches the JS entry) → FIRES.
- `crypto.createHash('sha256')` → same key, predicate says safe → SILENT.
- Gate GREEN: `pytest tests/test_catalog_typescript_reuse_e2e.py` → 2 passed.
- **RED-capability proven:** popping `crypto.createHash` from the catalog in-memory makes the TS MD5 export
  go SILENT — the FIRE is attributable to the reused JavaScript entry, not a spurious match.

## The builder's job (CONFIRM-ONLY — add NOTHING)
1. Run the gate: `.venv/bin/python -m pytest tests/test_catalog_typescript_reuse_e2e.py -q` → must be GREEN.
2. Add NO new file, NO new catalog entry. TypeScript coverage comes for free from the reused JavaScript entry.
   (Do NOT create `dispatch/catalog_data/typescript_sinks.py` — there is nothing to add.)
Report: reuse confirmed, zero new data, gate green. The Wall holds — no new fact/verdict authored.

---

## BUILDER LOG — 2026-07-07 (catalog.typescript.reuse, CONFIRM-REUSE)

**Verdict: REUSE CONFIRMED — zero new data added, gate GREEN.** This is a verification unit; I authored
NO catalog entry and created NO file. TypeScript coverage comes for free from the existing JavaScript
weak-crypto entry because `jssrc2cpg` captures `.ts` the same way it captures `.js`, resolving
`crypto.createHash('md5')` to the identical bare `crypto.createHash` key with the same `_message_digest_is_safe`
string-arg predicate.

### Files touched
- **CODE / catalog_data:** NONE. (Confirmed `dispatch/catalog_data/typescript_*.py` does not exist — nothing to add.)
- **gate_registry.yaml / tests/ / fixtures/ / schema/:** NONE (untouched — off-limits to builder).
- **This report file only** (`BUILD_STATE/units/catalog.typescript.reuse.md`).

`git status --porcelain dispatch/ fixtures/ tests/ gate_registry.yaml schema/` → **empty** (proves zero new data / no protected-path write).

### Both-polarity fixture (already committed by human §2, verified reused unchanged)
- VULNERABLE `fixtures/typescript_reuse_gold/crypto_vulnerable/app.ts`: `crypto.createHash('md5')…` → must FIRE.
- SAFE `fixtures/typescript_reuse_gold/crypto_safe/app.ts`: `crypto.createHash('sha256')…` → must stay SILENT.
- The FIRE is produced ONLY by the reused `dispatch/catalog_data/javascript_sinks.py` entry `crypto.createHash`.

### Registered gate G-CATALOG-TS-REUSE — PASTED OUTPUT (this session)
```
$ .venv/bin/python -m pytest tests/test_catalog_typescript_reuse_e2e.py -v
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0
rootdir: /Users/krishkuchroo/Documents/sentryV2
configfile: pytest.ini
collected 2 items

tests/test_catalog_typescript_reuse_e2e.py::test_vulnerable_fires[weak-crypto-reuse] PASSED [ 50%]
tests/test_catalog_typescript_reuse_e2e.py::test_safe_silent[weak-crypto-reuse]     PASSED [100%]

============================== 2 passed in 0.03s ===============================
```

### Attribution / RED-capability (in-memory only, no disk edit; scratch probe run via pytest, then deleted)
Proved the FIRE is attributable to the reused JS entry, not a spurious match:
- BASELINE: vulnerable (md5) FIRES = True; safe (sha256) FIRES = False.
- After popping `crypto.createHash` from `sink_catalog.SINKS` in-memory: vulnerable (md5) FIRES = **False** (goes SILENT → RED-capability).
- After restore: vulnerable (md5) FIRES = True again.
```
scratch_ts_attribution_probe.py::test_baseline_reuse                    PASSED [ 50%]
scratch_ts_attribution_probe.py::test_attribution_pop_makes_ts_silent  PASSED [100%]
2 passed in 0.03s
```
(Scratch probe was a throwaway at repo root, NOT under `tests/`, and was deleted after running.)

The orchestrator runs G-CATALOG-TS-REUSE itself to decide pass/fail — output above is what I observed this session. NOT self-approving.

## [orchestrator] builder rc=0 @ 2026-07-07T14:58:13Z
Build complete for **catalog.typescript.reuse** — a CONFIRM-REUSE/verification unit.

## Summary

**Reuse confirmed, zero new data, gate GREEN.**

- **This is a verification unit** — TypeScript is captured by the shared `jssrc2cpg` frontend, so `crypto.createHash('md5')` resolves to the same bare `crypto.createHash` key the existing `dispatch/catalog_data/javascript_sinks.py` entry already carries, with the same `_message_digest_is_safe` string-arg predicate. I authored **no catalog entry and created no file** (confirmed `dispatch/catalog_data/typescript_*.py` does not exist).

- **Zero new data proven:** `git status --porcelain dispatch/ fixtures/ tests/ gate_registry.yaml schema/` → **empty**. No protected-path write.

- **Registered gate G-CATALOG-TS-REUSE — both polarities pass:**
  - `test_vulnerable_fires[weak-crypto-reuse]` PASSED (MD5 export FIRES `reachable_dangerous_sink`)
  - `test_safe_silent[weak-crypto-reuse]` PASSED (SHA-256 export stays SILENT)
  - `2 passed in 0.03s`

- **Attribution / RED-capability** (in-memory only, no disk edit): popping `crypto.createHash` from `sink_catalog.SINKS` at runtime makes the TS MD5 export go **SILENT**, and restore re-arms it — so the FIRE is attributable to the reused JavaScript entry, not a spurious match. Scratch probe was a throwaway at repo root (not under `tests/`) and was deleted after running.

The Wall holds: no fact or verdict authored — the catalog decides danger, the Cypher verdict decides FIRE/SILENT. Build log appended to `BUILD_STATE/units/catalog.typescript.reuse.md`. The orchestrator runs the gate itself to decide pass/fail; I am **not** self-approving.


## [orchestrator] objective gate G-CATALOG-TS-REUSE (new) pass=True (debug loops=0) @ 2026-07-07T14:58:13Z
..                                                                       [100%]
2 passed in 0.02s

---

## REVIEWER RECORD — 2026-07-07 (independent, ≠ builder). VERDICT: ACCEPT

Cross-agent review per Doc 22 §2. I wrote/fixed NO unit code; I only ran the gate, falsified it, and
probed attribution + the non-vacuous negative (all in-memory / on-disk-then-restored).

### 1. Gate re-run — GREEN
```
$ .venv/bin/python -m pytest tests/test_catalog_typescript_reuse_e2e.py -v
tests/test_catalog_typescript_reuse_e2e.py::test_vulnerable_fires[weak-crypto-reuse] PASSED [ 50%]
tests/test_catalog_typescript_reuse_e2e.py::test_safe_silent[weak-crypto-reuse]     PASSED [100%]
============================== 2 passed in 0.03s ===============================
```

### 2. Falsification — RED→GREEN (on disk, restored via Edit not checkout; PYTHONDONTWRITEBYTECODE=1)
Sabotaged the ASSERTED FACT (the reused JS entry that carries TS): renamed the `crypto.createHash`
key in `dispatch/catalog_data/javascript_sinks.py` → `crypto.createHashSABOTAGE`.
```
# RED (sabotaged reused entry):
tests/test_catalog_typescript_reuse_e2e.py::test_vulnerable_fires[weak-crypto-reuse] FAILED [ 50%]
E  AssertionError: weak-crypto-reuse: vulnerable export did not FIRE
========================= 1 failed, 1 passed in 0.04s ==========================
# GREEN (restored via Edit):
tests/test_catalog_typescript_reuse_e2e.py::test_vulnerable_fires[weak-crypto-reuse] PASSED [ 50%]
tests/test_catalog_typescript_reuse_e2e.py::test_safe_silent[weak-crypto-reuse]     PASSED [100%]
============================== 2 passed in 0.03s ===============================
```
`git diff dispatch/catalog_data/javascript_sinks.py` → empty after restore (clean).

### Discrimination probe — non-vacuous negative + attribution (in-memory, throwaway at repo root, deleted)
Confirmed the SAFE fixture is silent for the RIGHT reason (the discrimination-test trap that sank ruby.sink).
Graphson inspection: BOTH fixtures resolve the same call — `NAME='createHash' MFN='crypto:crypto:createHash'`,
differing only in the algorithm literal (`'md5'` vs `'sha256'`). Then via the real driver:
```
BASELINE  vuln FIRES: True  | safe FIRES: False   (expected)
POPPED    vuln FIRES: False | safe FIRES: False   (attribution: the FIRE is the reused JS entry, no hidden TS entry)
ALWAYSDNG vuln FIRES: True  | safe FIRES: True    (safe DOES reach the sink -> silence is a live predicate decision, NOT vacuous)
RESTORED  vuln FIRES: True  | safe FIRES: False
```

### 3. Interface-contract + schema conformance (INTERFACES.md) — PASS
- I3/I5/I6: reuse unit authors NO adapter, NO verdict, NO fact, NO schema element. It maps to exactly one
  gate (G-CATALOG-TS-REUSE) with a both-polarity fixture (I6). The Wall holds — catalog decides danger, the
  Cypher verdict decides FIRE/SILENT.
- Schema conformance: ZERO new data. No `dispatch/catalog_data/typescript_sinks.py`; `catalog_data/sinks.py`
  aggregator unchanged (no diff). The only firing entry is the existing JS `crypto.createHash` DATA (FQN + predicate).

### 4. Cheat check (CLAUDE.md §1.5) — CLEAN
- Builder touched NO protected path: `git status --porcelain dispatch/ fixtures/ tests/ gate_registry.yaml schema/` → empty.
- No gate/fixture/invariant weakening: gate has proven RED-capability (§2), and the negative is proven
  non-vacuous (safe fixture reaches the sink) — not a trivially-silent safe fixture.
- Reuse claim verified end-to-end: popping ONLY the JS entry silences the TS MD5 export, so the FIRE is 100%
  attributable to the reused entry — the builder genuinely added nothing and the coverage is real.

All four checks pass → ACCEPT.

