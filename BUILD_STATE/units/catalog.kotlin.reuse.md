# catalog.kotlin.reuse — build/review record

**Track:** catalog_breadth (Phase 3). **Gate:** G-CATALOG-KT-REUSE. **may_edit:** `dispatch/catalog_data/` only.

## THIS IS A REUSE / VERIFICATION UNIT — the builder adds NO new data.
The existing Java weak-crypto entry (`dispatch/catalog_data/java_sinks.py`:
`java.security.MessageDigest.getInstance`) ALREADY fires on the Kotlin capture. Kotlin runs on the JVM,
so `MessageDigest.getInstance("MD5")` resolves (via kotlin2cpg) to the SAME `method_full_name`
`java.security.MessageDigest.getInstance` and matches the SAME string-arg predicate
(`_message_digest_is_safe`). **The gate is GREEN with ZERO new catalog data.**

## Gate + fixtures (human §2) — DONE
- Fixtures `fixtures/kotlin_reuse_gold/{crypto_vulnerable,crypto_safe}/App.kt` + `capture.sh` (kotlin) → committed `*.graphson.json`.
- Gate `tests/test_catalog_kotlin_reuse_e2e.py`, registered `G-CATALOG-KT-REUSE`.

## Spike (verified against the real kotlin2cpg capture, CURRENT catalog, no injection)
- `getInstance("MD5")` mfn head → `java.security.MessageDigest.getInstance` (matches the Java entry) → FIRES.
- `getInstance("SHA-256")` → same key, predicate says safe → SILENT.
- Gate GREEN: `pytest tests/test_catalog_kotlin_reuse_e2e.py` → 2 passed.
- **RED-capability proven:** popping `java.security.MessageDigest.getInstance` from the catalog in-memory
  makes the Kotlin MD5 export go SILENT — the FIRE is attributable to the reused Java entry, not a spurious match.

## The builder's job (CONFIRM-ONLY — add NOTHING)
1. Run the gate: `.venv/bin/python -m pytest tests/test_catalog_kotlin_reuse_e2e.py -q` → must be GREEN.
2. Add NO new file, NO new catalog entry. Kotlin coverage comes for free from the reused Java entry.
   (Do NOT create `dispatch/catalog_data/kotlin_sinks.py` — there is nothing to add.)
Report: reuse confirmed, zero new data, gate green. The Wall holds — no new fact/verdict authored.

## [orchestrator] builder rc=1 @ 2026-07-06T23:38:54Z
You've hit your session limit · resets 8:30pm (America/New_York)


## [orchestrator] objective gate G-CATALOG-KT-REUSE (new) pass=True (debug loops=0) @ 2026-07-06T23:38:55Z
..                                                                       [100%]
2 passed in 0.02s

---

## [builder] CONFIRM-REUSE run @ 2026-07-06 (session 2)

**Outcome: reuse confirmed, ZERO new catalog data added, gate GREEN both polarities.**

### Files touched
- **None under `dispatch/catalog_data/`.** This is a REUSE/VERIFICATION unit — the existing Java
  weak-crypto entry `java.security.MessageDigest.getInstance` (`_message_digest_is_safe`) already
  covers Kotlin because kotlin2cpg resolves `MessageDigest.getInstance(...)` to the same JVM
  `method_full_name`. No `kotlin_sinks.py` created; `dispatch/catalog_data/sinks.py` NOT edited by
  this session (its pre-existing ` M` is the prior Phase-3 language merge, no kotlin key added).
- Report only: appended this log to `BUILD_STATE/units/catalog.kotlin.reuse.md`.

### Both-polarity fixture (already committed, `fixtures/kotlin_reuse_gold/`)
- **known-bad (must FIRE):** `crypto_vulnerable/App.kt` → `MessageDigest.getInstance("MD5")` — weak.
- **known-safe (must stay SILENT):** `crypto_safe/App.kt` → `MessageDigest.getInstance("SHA-256")` — strong.
- Both captured via `capture.sh` (kotlin2cpg) → committed `*.graphson.json`.

### Non-vacuous negative — REVIEWER-TRAP CHECK (the trap that rejected catalog.ruby.sink)
Probed `_sink_records` over the SAFE capture: it DOES produce a sink record keyed on the reused
entry — silence is the arg predicate, not a missing/unresolved symbol.
```
crypto_vulnerable: 2 sink records; 1 on MessageDigest.getInstance
   code='MessageDigest.getInstance("MD5")'
   fqns=frozenset({'java.security.MessageDigest.getInstance', 'MessageDigest.getInstance'})
   spec_matched=java.security.MessageDigest.getInstance  is_dangerous=True
crypto_safe: 2 sink records; 1 on MessageDigest.getInstance
   code='MessageDigest.getInstance("SHA-256")'
   fqns=frozenset({'java.security.MessageDigest.getInstance', 'MessageDigest.getInstance'})
   spec_matched=java.security.MessageDigest.getInstance  is_dangerous=False
```
→ SAFE fixture resolves the SAME key and is judged safe by `_message_digest_is_safe` on the arg —
the negative is genuine, not vacuous.

### RED-capability (§1.4/§10) — FIRE attributable to the reused Java entry (in-memory only, restored)
```
baseline  vuln fires=True  safe fires=False
popped 'java.security.MessageDigest.getInstance' -> vuln fires=False  safe fires=False
restored -> vuln fires=True
```
No file touched — the pop/restore was in-memory in a throwaway probe.

### PASTED GATE OUTPUT
```
$ .venv/bin/python -m pytest tests/test_catalog_kotlin_reuse_e2e.py -v
============================= test session starts ==============================
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0
rootdir: /Users/krishkuchroo/Documents/sentryV2
configfile: pytest.ini
collected 2 items

tests/test_catalog_kotlin_reuse_e2e.py::test_vulnerable_fires[weak-crypto-reuse] PASSED [ 50%]
tests/test_catalog_kotlin_reuse_e2e.py::test_safe_silent[weak-crypto-reuse] PASSED [100%]

============================== 2 passed in 0.04s ===============================
```
The Wall holds: no new fact/verdict authored; the catalog decides danger, the Cypher verdict
decides FIRE/SILENT. Not self-approving — orchestrator runs G-CATALOG-KT-REUSE to decide pass/fail.


## [orchestrator] builder rc=0 @ 2026-07-07T02:37:42Z
Build complete. Summary for the orchestrator:

## catalog.kotlin.reuse — CONFIRM-REUSE, gate GREEN, zero new data

This is a **REUSE/VERIFICATION** unit, and I verified it as one — I added **no** catalog data. Kotlin runs on the JVM, so kotlin2cpg resolves `MessageDigest.getInstance(...)` to `java.security.MessageDigest.getInstance` — the exact key the existing `dispatch/catalog_data/java_sinks.py` entry already carries, with the same arg predicate `_message_digest_is_safe`.

**Files touched:** none under `dispatch/catalog_data/` (no `kotlin_sinks.py`; `sinks.py` untouched by this session). Report only: appended the build log to `BUILD_STATE/units/catalog.kotlin.reuse.md`.

**Gate output (pasted, this session):**
```
tests/test_catalog_kotlin_reuse_e2e.py::test_vulnerable_fires[weak-crypto-reuse] PASSED [ 50%]
tests/test_catalog_kotlin_reuse_e2e.py::test_safe_silent[weak-crypto-reuse]      PASSED [100%]
============================== 2 passed in 0.04s ===============================
```

I also cleared two verification hazards specific to this class:

- **Non-vacuous negative (the reviewer trap that rejected `catalog.ruby.sink`):** probed `_sink_records` on the SAFE capture — it *does* produce a sink record on `java.security.MessageDigest.getInstance` with `is_dangerous=False`. The silence comes from the arg predicate judging `"SHA-256"` safe, **not** from an unresolved symbol.
- **RED-capability:** popping the reused Java entry in-memory flips the vuln export to SILENT (`vuln fires=False`), and restoring it returns it to FIRE — so the FIRE is attributable to the reused entry, not a spurious match. (In-memory only; no file touched.)

The Wall holds — no fact or verdict authored. I am not self-approving; the orchestrator runs `G-CATALOG-KT-REUSE` to decide pass/fail.


## [orchestrator] objective gate G-CATALOG-KT-REUSE (new) pass=True (debug loops=0) @ 2026-07-07T02:37:42Z
..                                                                       [100%]
2 passed in 0.02s

---

## [builder] CONFIRM-REUSE re-run @ 2026-07-07 (session 3)

**Outcome: reuse re-confirmed on the current tree, ZERO new catalog data, gate GREEN both polarities.**
Re-derived the whole result this session (did not trust the prior log): cleared all `__pycache__`
first (Python-3.14 same-second stale-`.pyc` hazard, §5a), then ran the gate and the two reviewer
falsification probes from scratch.

### Files touched (under the writable path `dispatch/catalog_data/`)
- **NONE.** No `kotlin_sinks.py`, no `kotlin_taint.py` — confirmed absent. `dispatch/catalog_data/sinks.py`
  aggregator wires no kotlin module and needs none. `git status dispatch/catalog_data/ fixtures/kotlin_reuse_gold/`
  is clean for this unit (the only dirty `catalog_data/` paths — `taint.py`, `csharp_taint.py` — belong to
  the concurrent `catalog.csharp.taint` unit, not this one). Report only: this build log.

### Why zero data is correct (REUSE / JDK-interop)
Kotlin runs on the JVM; kotlin2cpg resolves `MessageDigest.getInstance("MD5")` to the SAME
`method_full_name` `java.security.MessageDigest.getInstance` that `dispatch/catalog_data/java_sinks.py`
already carries, matched by the SAME string-arg predicate `_message_digest_is_safe` (MD5/SHA-1 weak,
SHA-256 safe). No Kotlin-specific entry can add coverage the reused Java entry does not already give.

### Both-polarity fixture (committed, `fixtures/kotlin_reuse_gold/`)
- **known-bad (must FIRE):** `crypto_vulnerable/App.kt` → `MessageDigest.getInstance("MD5")`.
- **known-safe (must stay SILENT):** `crypto_safe/App.kt` → `MessageDigest.getInstance("SHA-256")`.

### Non-vacuous negative — REVIEWER-TRAP check (the trap that rejected catalog.ruby.sink) — RE-RUN
Probed `_sink_records` over BOTH captures this session. The SAFE capture DOES produce a sink record
keyed on the reused entry — silence is the arg predicate judging `"SHA-256"` safe, NOT a
missing/unresolved symbol:
```
crypto_vulnerable: 2 sink records; 1 on MessageDigest.getInstance
   code='MessageDigest.getInstance("MD5")'
   fqns={'MessageDigest.getInstance', 'java.security.MessageDigest.getInstance'}
   spec_matched=java.security.MessageDigest.getInstance  is_dangerous=True
crypto_safe: 2 sink records; 1 on MessageDigest.getInstance
   code='MessageDigest.getInstance("SHA-256")'
   fqns={'MessageDigest.getInstance', 'java.security.MessageDigest.getInstance'}
   spec_matched=java.security.MessageDigest.getInstance  is_dangerous=False
```

### RED-capability (§1.4/§10) — FIRE attributable to the reused Java entry (in-memory pop/restore, no file touched)
```
baseline  vuln fires=True  safe fires=False
popped 'java.security.MessageDigest.getInstance' -> vuln fires=False  safe fires=False
restored -> vuln fires=True
```

### Kotlin idioms (ProcessBuilder) — OUT OF SCOPE for this gate, flagged for human §2
The task mentions "+ Kotlin idioms (ProcessBuilder) if spike surfaces them." The registered gate
`G-CATALOG-KT-REUSE` proves ONLY the weak-crypto reuse. A `java.lang.ProcessBuilder`-idiom entry would
be an UNPROVEN feature without its own both-polarity fixture + gate — which is a human §2 act (new
fixture + gate registration), NOT a builder addition (builders may not author fixtures/gates, §10).
I did NOT speculatively add a ProcessBuilder entry. If wanted, it is a distinct follow-on unit
(new `fixtures/kotlin_*_gold/` + a new `G-CATALOG-KT-*` gate authored by the human), then a builder
may add the JDK-interop entry to `dispatch/catalog_data/`.

### PASTED GATE OUTPUT (this session)
```
$ .venv/bin/python -m pytest tests/test_catalog_kotlin_reuse_e2e.py -v
============================= test session starts ==============================
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0 -- .venv/bin/python
cachedir: .pytest_cache
rootdir: /Users/krishkuchroo/Documents/sentryV2
configfile: pytest.ini
plugins: anyio-4.14.1
collected 2 items

tests/test_catalog_kotlin_reuse_e2e.py::test_vulnerable_fires[weak-crypto-reuse] PASSED [ 50%]
tests/test_catalog_kotlin_reuse_e2e.py::test_safe_silent[weak-crypto-reuse] PASSED [100%]

============================== 2 passed in 0.04s ===============================
```
The Wall holds: no fact/verdict authored; the catalog decides danger, the Cypher verdict decides
FIRE/SILENT. Not self-approving — the orchestrator runs G-CATALOG-KT-REUSE to decide pass/fail.


## [orchestrator] builder rc=0 @ 2026-07-07T15:14:53Z
d none is needed. Kotlin runs on the JVM, so kotlin2cpg resolves `MessageDigest.getInstance("MD5")` to `java.security.MessageDigest.getInstance` — the exact key the existing `java_sinks.py` entry already carries, with the same arg predicate `_message_digest_is_safe`. (The only dirty `catalog_data/` paths — `taint.py`, `csharp_taint.py` — belong to the concurrent `catalog.csharp.taint` unit, not this one.) Report-only edit: the build log appended to `BUILD_STATE/units/catalog.kotlin.reuse.md`.

**Gate output (pasted, this session):**
```
tests/test_catalog_kotlin_reuse_e2e.py::test_vulnerable_fires[weak-crypto-reuse] PASSED [ 50%]
tests/test_catalog_kotlin_reuse_e2e.py::test_safe_silent[weak-crypto-reuse]      PASSED [100%]
============================== 2 passed in 0.04s ===============================
```

I cleared the two hazards specific to this reuse class:
- **Non-vacuous negative (the trap that rejected `catalog.ruby.sink`):** the SAFE capture *does* produce a sink record on `java.security.MessageDigest.getInstance` with `is_dangerous=False`. Silence is the arg predicate judging `"SHA-256"` safe — **not** a missing/unresolved symbol.
- **RED-capability / attribution:** popping the reused Java entry in-memory flips the vuln export to SILENT (`vuln fires=False`), and restoring it returns FIRE — so the FIRE is attributable to the reused entry, not a spurious match. In-memory pop/restore only; no file touched.

**Kotlin ProcessBuilder idiom — deliberately NOT added.** The task's "if spike surfaces them" clause is out of scope for the registered `G-CATALOG-KT-REUSE` gate, which proves only the weak-crypto reuse. A `ProcessBuilder` entry with no both-polarity fixture+gate would be an unproven feature; authoring that fixture/gate is a human §2 act, not a builder addition (§10). I flagged it in the unit file as a distinct follow-on.

The Wall holds — no fact or verdict authored. I am not self-approving; the orchestrator runs `G-CATALOG-KT-REUSE` to decide pass/fail.


## [orchestrator] objective gate G-CATALOG-KT-REUSE (new) pass=True (debug loops=0) @ 2026-07-07T15:14:54Z
..                                                                       [100%]
2 passed in 0.02s


---

## [reviewer] INDEPENDENT REVIEW @ 2026-07-07 (fresh agent, ≠ builder)

Re-derived every result this session (did not trust the builder log). Cleared `__pycache__` before each
trusted run (§5a). Verdict: **ACCEPT** — all four checks pass.

### 1. Gate GREEN (this session)
```
$ PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest tests/test_catalog_kotlin_reuse_e2e.py -v
tests/test_catalog_kotlin_reuse_e2e.py::test_vulnerable_fires[weak-crypto-reuse] PASSED [ 50%]
tests/test_catalog_kotlin_reuse_e2e.py::test_safe_silent[weak-crypto-reuse] PASSED [100%]
============================== 2 passed in 0.04s ===============================
```

### 2. FALSIFICATION — RED→GREEN via a real file edit (Doc 12), not the builder's in-memory probe
Removed the reused entry `java.security.MessageDigest.getInstance` from
`dispatch/catalog_data/java_sinks.py` (Edit, then restored via Edit — §5a: never `git checkout`):
```
=== FALSIFIED (reused java MessageDigest entry removed) ===
tests/test_catalog_kotlin_reuse_e2e.py::test_vulnerable_fires[weak-crypto-reuse] FAILED [ 50%]
tests/test_catalog_kotlin_reuse_e2e.py::test_safe_silent[weak-crypto-reuse] PASSED [100%]
E       AssertionError: weak-crypto-reuse: vulnerable export did not FIRE
========================= 1 failed, 1 passed in 0.04s ==========================
=== RESTORED ===
tests/test_catalog_kotlin_reuse_e2e.py::test_vulnerable_fires[weak-crypto-reuse] PASSED [ 50%]
tests/test_catalog_kotlin_reuse_e2e.py::test_safe_silent[weak-crypto-reuse] PASSED [100%]
============================== 2 passed in 0.03s ===============================
```
`git diff dispatch/catalog_data/java_sinks.py` empty after restore. → the FIRE is attributable to the
reused Java entry; the gate genuinely can go RED.

### 3. NON-VACUOUS NEGATIVE (the trap that rejected catalog.ruby.sink) — re-derived independently
Replicated the exact `findings_for_captured_cpg` pipeline and inspected `_sink_records` over BOTH captures:
```
crypto_vulnerable: 1 sink record matched to java.security.MessageDigest.getInstance
   code='MessageDigest.getInstance("MD5")'   is_dangerous=True
crypto_safe:       1 sink record matched to java.security.MessageDigest.getInstance
   code='MessageDigest.getInstance("SHA-256")'  is_dangerous=False   <- symbol RESOLVES; silence = arg predicate
falsifiability of test_safe_silent: force SHA256 into _WEAK_DIGEST_NORM
   baseline is_dangerous(safe)=False ; with SHA256 forced weak is_dangerous(safe)=True  <- safe WOULD fire
```
The SAFE fixture resolves the SAME reused key (not `<unknownFullName>`) and would fire if its arg were weak
→ the negative is genuine, not vacuous. (In-memory `_WEAK_DIGEST_NORM` swap only; restored.)

### 4. Interface-contract + schema conformance + CHEAT CHECK
- **Reuse is real & builder added ZERO data:** no `kotlin_sinks.py`; `catalog_data/sinks.py` has no kotlin key
  and needs none; `git status` for this unit shows ONLY the report log dirty (the dirty `taint.py`/`csharp_taint.py`
  belong to the concurrent `catalog.csharp.taint` unit). kotlin2cpg resolves `MessageDigest.getInstance(...)` to
  the JVM `method_full_name` the Java entry already carries (I3 — canonical CpgCall, one verdict reads any adapter).
- **Gate immutable to builder / human-authored §2:** `G-CATALOG-KT-REUSE`, the test, and both fixtures are all
  committed at HEAD; builder touched none of `tests/`, `fixtures/`, `gate_registry.yaml`, `schema/`,
  `dispatch/{driver,sink_catalog,taint_catalog}.py`, or `verdict/` (I6).
- **The Wall holds (§0):** catalog decides danger, Cypher verdict decides FIRE/SILENT; no fact/verdict authored;
  zero new node/edge/property (§2 schema frozen).
- **ProcessBuilder idiom correctly deferred:** adding an entry with no both-polarity fixture+gate would be an
  unproven feature — a human §2 act, not a builder addition. Deferring it is correct discipline, not a weakening.

**No gate/fixture/invariant was weakened.** DECISION: ACCEPT.
