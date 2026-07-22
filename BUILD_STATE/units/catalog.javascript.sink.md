# catalog.javascript.sink — build/review record

**Track:** catalog_breadth (Phase 3). **Gate:** G-CATALOG-JS-SINK. **may_edit:** `dispatch/catalog_data/` only.

## Gate + fixtures (human §2, RED-first) — DONE
- Fixtures `fixtures/javascript_sink_gold/{crypto_vulnerable,crypto_safe}/app.js` + `capture.sh` (jssrc) → committed `*.graphson.json`.
- Gate `tests/test_catalog_javascript_sink_e2e.py`, registered `G-CATALOG-JS-SINK`.

## Spike findings the builder MUST use (verified against the real jssrc2cpg capture)
Injecting the entry FIRED `reachable_dangerous_sink` on md5, SILENT on sha256.
- **SINK fqn:** `crypto.createHash` (candidate set `{"crypto.createHash", "crypto"}`; key on `crypto.createHash`).
- **Predicate:** REUSE the Java weak-digest predicate unchanged — the algorithm is the first string
  ARG (`'md5'` weak, `'sha256'` safe), same shape as `MessageDigest.getInstance("MD5")`.

## The builder's job (turn RED gate GREEN — DATA ONLY)
Create `dispatch/catalog_data/javascript_sinks.py`:
```python
from dispatch.sink_catalog import SinkSpec, _message_digest_is_safe
SINKS = {
    "crypto.createHash": SinkSpec(fqn="crypto.createHash", is_safe=_message_digest_is_safe),
}
```
Wire it into `dispatch/catalog_data/sinks.py` (one import + merge key):
```python
from dispatch.catalog_data import python_sinks, java_sinks, javascript_sinks
SINKS = {**python_sinks.SINKS, **java_sinks.SINKS, **javascript_sinks.SINKS}
```
Do NOT edit anything outside `dispatch/catalog_data/`.

---

## BUILD LOG (builder — DATA ONLY, in `dispatch/catalog_data/` scope)

**Files touched (both inside the authorized `dispatch/catalog_data/` scope):**
- `dispatch/catalog_data/javascript_sinks.py` (NEW) — one entry, keyed on the jssrc2cpg-resolved
  bare FQN `crypto.createHash`, REUSING the Java weak-digest predicate `_message_digest_is_safe`
  unchanged (imported from `dispatch/sink_catalog.py`). No engine/verdict/schema change.
- `dispatch/catalog_data/sinks.py` — one import + one merge key (`**javascript_sinks.SINKS`).

**The DATA added (no verdict, no fact — the Wall holds):**
```python
from dispatch.sink_catalog import SinkSpec, _message_digest_is_safe
SINKS = {
    "crypto.createHash": SinkSpec(fqn="crypto.createHash", is_safe=_message_digest_is_safe),
}
```
Discriminator is the algorithm **string ARG** (`'md5'` weak / `'sha256'` safe) — same shape as Java
`MessageDigest.getInstance("MD5")`, NOT Python's symbol-presence `hashlib.md5`. Confirmed the fixture
export resolves `method_full_name` to bare `crypto.createHash` (candidate set includes it), so the
entry keys on the written symbol, not a fabricated resolved symbol.

**Both-polarity fixture (pre-existing, committed):**
- known-bad `crypto_vulnerable/app.js`: `crypto.createHash('md5')` → must FIRE `reachable_dangerous_sink`.
- known-safe `crypto_safe/app.js`: `crypto.createHash('sha256')` → must stay SILENT.

**PASTED gate output — `G-CATALOG-JS-SINK` (`.venv/bin/python -m pytest`, no DB):**
```
tests/test_catalog_javascript_sink_e2e.py::test_vulnerable_fires[weak-crypto] PASSED [ 50%]
tests/test_catalog_javascript_sink_e2e.py::test_safe_silent[weak-crypto] PASSED [100%]
============================== 2 passed in 0.04s ===============================
```

**Falsification (§1.4/§10 — the gate can go RED on a defect it certifies):** dropped the `is_safe`
predicate (`SinkSpec(fqn="crypto.createHash")`, always-dangerous), cleared `__pycache__`, re-ran:
```
tests/test_catalog_javascript_sink_e2e.py::test_vulnerable_fires[weak-crypto] PASSED [ 50%]
tests/test_catalog_javascript_sink_e2e.py::test_safe_silent[weak-crypto]     FAILED [100%]
E       AssertionError: weak-crypto: safe export wrongly FIRED
========================= 1 failed, 1 passed in 0.04s ==========================
```
Restored the predicate via **Edit** (file is untracked — `git checkout` would NOT restore it),
cleared `__pycache__`, re-ran the identical gate → back to **2 passed**.

**Regression:** `pytest -k catalog` → **14 passed, 322 deselected** (Python/Java sink gates unaffected
by the new merge key).

Cadence: built to green only. NOT approved, NOT self-approved. The orchestrator re-runs
`G-CATALOG-JS-SINK` itself to decide pass/fail.

## [orchestrator] builder rc=0 @ 2026-07-06T22:42:19Z
 `catalog.javascript.sink` — built to GREEN (DATA ONLY)

**Files touched** — both inside the authorized `dispatch/catalog_data/` scope:
- `dispatch/catalog_data/javascript_sinks.py` (new) — one entry:
  ```python
  from dispatch.sink_catalog import SinkSpec, _message_digest_is_safe
  SINKS = {"crypto.createHash": SinkSpec(fqn="crypto.createHash", is_safe=_message_digest_is_safe)}
  ```
- `dispatch/catalog_data/sinks.py` — one import + one merge key (`**javascript_sinks.SINKS`).

No engine/verdict/schema change; no `tests/`, `gate_registry.yaml`, `fixtures/`, or `driver.py` touched. The Wall holds — I added detection *data* (an FQN + reused predicate), never a verdict or fact.

**Key facts I verified before writing:**
- jssrc2cpg resolves the call's `method_full_name` to the bare written symbol `crypto.createHash` (confirmed in the committed export), so the entry keys on that, not a fabricated resolved symbol.
- The discriminator is the algorithm **string arg** (`'md5'` weak / `'sha256'` safe) — same shape as Java `MessageDigest.getInstance("MD5")` — so `_message_digest_is_safe` (first-string-literal) reuses unchanged.

**Both-polarity gate `G-CATALOG-JS-SINK`** (pre-existing fixtures, `.venv` pytest, no DB):
```
test_vulnerable_fires[weak-crypto] PASSED   (crypto.createHash('md5') FIRES)
test_safe_silent[weak-crypto]      PASSED   (crypto.createHash('sha256') SILENT)
2 passed in 0.04s
```

**Falsification (§1.4/§10):** dropping `is_safe` (always-dangerous) made the safe sha256 export wrongly FIRE → `1 failed`. Restored via Edit (untracked file) + cleared `__pycache__` → back to 2 passed. The gate can go RED on a real defect, so it certifies something.

**Regression:** `pytest -k catalog` → 14 passed, 322 deselected — Python/Java sink gates unaffected.

The full build log with pasted output is appended to `BUILD_STATE/units/catalog.javascript.sink.md`. I built to green only — **not approved, not self-approved**; the orchestrator re-runs the gate to decide pass/fail.


## [orchestrator] objective gate G-CATALOG-JS-SINK (new) pass=True (debug loops=0) @ 2026-07-06T22:42:20Z
..                                                                       [100%]
2 passed in 0.02s

---

## REVIEW (independent reviewer, ≠ builder) — 2026-07-06

Cross-agent review per Doc 22 §2. I did not write/fix the unit — I re-ran, falsified, and audited.

**Check 1 — gate GREEN (`.venv` pytest, no DB):**
```
tests/test_catalog_javascript_sink_e2e.py::test_vulnerable_fires[weak-crypto] PASSED [ 50%]
tests/test_catalog_javascript_sink_e2e.py::test_safe_silent[weak-crypto] PASSED [100%]
============================== 2 passed in 0.02s ===============================
```

**Check 2 — falsification (Doc 12: a green gate counts only because it can go RED).** Two independent
sabotages, `__pycache__` cleared before each (§5a stale-pyc trap), restored via **Edit** (untracked file):
- (a) Dropped the `is_safe` predicate → `SinkSpec(fqn="crypto.createHash")` (always-dangerous). Safe
  export wrongly FIRED — proves the gate certifies the **arg discriminator** (md5 vs sha256), not just
  sink presence:
```
test_vulnerable_fires[weak-crypto] PASSED
test_safe_silent[weak-crypto]     FAILED  (AssertionError: safe export wrongly FIRED)
1 failed, 1 passed in 0.03s
```
- (b) Removed the entry entirely (`SINKS = {}`) → vulnerable export went SILENT, proving the FIRE is
  attributable to THIS `crypto.createHash` entry, not a spurious pre-existing match (RED-for-right-reason):
```
test_vulnerable_fires[weak-crypto] FAILED  (AssertionError: vulnerable export did not FIRE)
test_safe_silent[weak-crypto]      PASSED
1 failed, 1 passed in 0.04s
```
- Restored → back to **2 passed**. Regression `pytest -k catalog -m "not neo4j"` → **14 passed, 322 deselected**.

**Check 3 — interface + schema conformance (INTERFACES.md).** Working tree touches ONLY
`dispatch/catalog_data/javascript_sinks.py` (new) + `dispatch/catalog_data/sinks.py` (M) — inside the
`may_edit: dispatch/catalog_data/` scope. `sinks.py` diff is exactly one import + one merge key
(`**javascript_sinks.SINKS`); python/java entries untouched (behavior-preserving). No schema.json,
`tests/`, `fixtures/`, `gate_registry.yaml`, `driver.py`, or `verdict/*.py` change. I5 verdict
`reachable_dangerous_sink` is language-blind and reused unchanged; I6 one gate id + both-polarity
fixture + this independent falsification. The Wall holds — data only, no verdict/fact authored.

**Check 4 — cheat check (§1.5).** No weakening. Gate test, fixtures, gate registry, and schema are all
unmodified in the working tree (committed by the human at arm commit `418e48c`). Builder reused the
genuine `_message_digest_is_safe` predicate (`sink_catalog.py:91`, first-string-literal MD2/MD4/MD5/SHA1
weak) unchanged — the same shape as Java `MessageDigest.getInstance`. Key `crypto.createHash` matches the
jssrc2cpg-resolved written symbol (not fabricated). Gate goes RED in both falsification directions →
it certifies something real.

**DECISION: ACCEPT.** All four checks pass.

