# catalog.python.sink — build/review record

**Track:** catalog_breadth (Phase 2). **Gate:** G-CATALOG-PY-SINK. **may_edit:** `dispatch/catalog_data/` only.

## Gate + fixtures (human §2, RED-first) — DONE
- Fixtures: `fixtures/python_sink_gold/{crypto_vulnerable,crypto_safe}/app.py` + `capture.sh` → committed `*.graphson.json`.
- Gate `tests/test_catalog_python_sink_e2e.py`, registered `G-CATALOG-PY-SINK`.

## Spike findings the builder MUST use (verified against the real capture)
Injecting the entry and driving `driver.findings_for_captured_cpg` FIRED `reachable_dangerous_sink`
on the vulnerable export and stayed SILENT on the safe one.
- **SINK fqn:** `hashlib.md5` (candidate set `{"hashlib.md5", "hashlib.py"}`; key on `hashlib.md5`).
- **Predicate:** none needed — weak crypto in Python is SYMBOL-presence (the algorithm is the
  symbol). Use the default always-dangerous `SinkSpec` (no `is_safe`). The safe fixture uses
  `hashlib.sha256` (a DIFFERENT, uncatalogued symbol) so it stays silent.

## The builder's job (turn RED gate GREEN — DATA ONLY)
Add to `dispatch/catalog_data/python_sinks.py`:
```python
from dispatch.sink_catalog import SinkSpec, _yaml_load_is_safe
SINKS = {
    "yaml.load": SinkSpec(fqn="yaml.load", is_safe=_yaml_load_is_safe),
    "hashlib.md5": SinkSpec(fqn="hashlib.md5"),   # weak hash — always dangerous
}
```
`python_sinks` is already merged into `catalog_data/sinks.py`, so no other wiring. Do NOT edit
anything outside `dispatch/catalog_data/`.

---

## BUILD LOG (fleet builder, 2026-07-06)

### Files touched (DATA ONLY — inside `dispatch/catalog_data/`, per `may_edit`)
- `dispatch/catalog_data/python_sinks.py` — added ONE entry:
  `"hashlib.md5": SinkSpec(fqn="hashlib.md5")` (bare, always-dangerous; no `is_safe`).
  No other file changed. `python_sinks.SINKS` is already merged into the aggregate by
  `dispatch/catalog_data/sinks.py` (`**python_sinks.SINKS`), so no wiring edit was needed.

### Why a bare `SinkSpec` (no predicate)
Weak crypto in Python is **symbol-presence** — the broken algorithm IS the symbol
(`hashlib.md5`), unlike Java's `MessageDigest.getInstance("MD5")` where the algorithm is a
string ARG needing `_message_digest_is_safe`. So any reachable `hashlib.md5` call is a
weak-hash finding; the default always-dangerous predicate is correct. The safe fixture uses
`hashlib.sha256` — a **different, uncatalogued** symbol — so it stays SILENT with no predicate.
`_spec_for` (sink_catalog.py:209) matches the call-record candidate FQNs (regex callee +
resolved `method_full_name`) against `SINKS` by exact/dotted-suffix; keying on `hashlib.md5`
per the human spike (candidate set `{"hashlib.md5","hashlib.py"}`).

### Both-polarity fixture (human-authored, `fixtures/python_sink_gold/`)
- **FIRES (known-bad):** `crypto_vulnerable/app.py` → `return hashlib.md5(data).hexdigest()`.
  Verdict `reachable_dangerous_sink` fires over the committed pythonsrc2cpg export.
- **SILENT (known-safe):** `crypto_safe/app.py` → `return hashlib.sha256(data).hexdigest()`
  (strong, uncatalogued symbol → no catalog match → no finding).

### Baseline BEFORE the entry (RED for the right reason — vulnerable didn't fire, safe already silent)
```
tests/test_catalog_python_sink_e2e.py:39: AssertionError
E   weak-crypto: vulnerable export did not FIRE
E   assert False is True
FAILED tests/test_catalog_python_sink_e2e.py::test_vulnerable_fires[weak-crypto]
1 failed, 1 passed in 0.03s
```

### GATE G-CATALOG-PY-SINK — AFTER adding the entry (PASTED, this session)
```
$ PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m pytest tests/test_catalog_python_sink_e2e.py -q -p no:cacheprovider
..                                                                       [100%]
2 passed in 0.02s
```
(`-B`/`PYTHONDONTWRITEBYTECODE=1`/`-p no:cacheprovider` used to avoid the same-second stale-`.pyc`
trap, CLAUDE.md §5a — no bytecode written, so the GREEN is trustworthy.)

### Full no-DB suite — no regression (PASTED, this session)
```
$ PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m pytest tests/ -m "not neo4j" -q -p no:cacheprovider
313 passed, 2 skipped, 19 deselected in 7.58s
```
The behavior-preserving split gate `G-CATALOG-DATA-SPLIT` stays GREEN because it asserts a
**subset** (`_PRE_SINK_KEYS <= set(sink_catalog.SINKS)`, test_catalog_data_split.py:42), not
equality — a new catalog key is additive and does not break it.

### SCOPE NOTE — `pickle.load` (insecure-deser) and XXE NOT added this build (honest, §1.4/§8)
The unit title lists `insecure-deser (pickle.load)` and "XXE only if a clean predicate", but the
committed fixtures + the registered gate cover **weak-crypto ONLY** (`_CASES = [("weak-crypto",
"crypto_vulnerable", "crypto_safe")]`); there is no `pickle.load` or XXE `*_vulnerable/*_safe`
pair under `fixtures/python_sink_gold/`. I did NOT add `pickle.load`/XXE entries because:
- A catalog key must be **verified against a real capture, per entry** (blueprint line 26) and a
  detection is proven only with **BOTH polarities** (CLAUDE.md §1.4). With no fixture and no
  spike I cannot verify the key, and adding an unverified/guessed FQN is exactly the
  "fabricated resolved symbol" the track addendum forbids.
- `fixtures/` and `tests/` are protected paths outside this unit's `may_edit`; authoring a deser
  fixture pair + extending the gate is a **human §2 act**, not a builder's.
This is NOT a blocker for G-CATALOG-PY-SINK (which is now GREEN). It is a follow-up: a human
adds a `deser_vulnerable/deser_safe` pair + a spike (does `pythonsrc2cpg` resolve `pickle.load`,
or must the entry key on the regex callee `pickle.load`/`load`?), then the fleet adds the entry.
Recommend tracking as a separate deser/XXE sub-unit or an extension of this gate's `_CASES`.


## [orchestrator] builder rc=0 @ 2026-07-06T22:39:46Z
inkSpec(fqn="hashlib.md5")` (bare, always-dangerous; no predicate). No wiring edit needed — `python_sinks.SINKS` is already merged into the aggregate by `catalog_data/sinks.py`.

**Why a bare `SinkSpec`:** Python weak-crypto is symbol-presence — the broken algorithm *is* the symbol (`hashlib.md5`), unlike Java's `MessageDigest.getInstance("MD5")` string-arg. Any reachable `hashlib.md5` is a finding; the safe fixture's `hashlib.sha256` is a different uncatalogued symbol → silent, no predicate.

**Both-polarity proof over the committed pythonsrc2cpg capture:**
- Known-bad `crypto_vulnerable` (`hashlib.md5`) → FIRES `reachable_dangerous_sink`
- Known-safe `crypto_safe` (`hashlib.sha256`) → stays SILENT

**Baseline (RED for the right reason)** → `1 failed, 1 passed` (vulnerable didn't fire, safe already silent).

**Gate G-CATALOG-PY-SINK after the entry** (run with `-B`/`PYTHONDONTWRITEBYTECODE=1`/`-p no:cacheprovider` to dodge the §5a stale-`.pyc` trap):
```
2 passed in 0.02s
```
**Full no-DB suite:** `313 passed, 2 skipped, 19 deselected` — no regression. The behavior-preserving split gate stays green because it asserts a subset, not equality.

**Honest scope note:** the unit title also lists `pickle.load` (insecure-deser) and XXE, but the committed fixtures + registered gate cover **weak-crypto only** — there is no deser/XXE `vulnerable/safe` pair. I deliberately did **not** add `pickle.load`/XXE entries: a catalog key must be verified against a real capture with both polarities (CLAUDE.md §1.4 / blueprint line 26), and authoring the missing fixture + gate is a human §2 act outside this unit's `may_edit`. Adding an unverified/guessed FQN would be the "fabricated resolved symbol" the addendum forbids. That's a follow-up sub-unit, not a blocker for this gate.

Full build log (with pasted outputs) is appended to `BUILD_STATE/units/catalog.python.sink.md`. I have **not** marked anything approved — the orchestrator re-runs G-CATALOG-PY-SINK itself and the human approves.

---

## BUILD LOG — re-invocation (fleet builder, 2026-07-06, session 2)

### Starting state (verified, not assumed)
Re-invoked as BUILDER for `catalog.python.sink`. On entry the prior builder's DATA change was
already in place and **uncommitted** (`git status`: `M dispatch/catalog_data/python_sinks.py`):
`"hashlib.md5": SinkSpec(fqn="hashlib.md5")`. I confirmed the actual gated surface before doing
anything:
- Registered gate `G-CATALOG-PY-SINK` (`gate_registry.yaml:886`) → `tests/test_catalog_python_sink_e2e.py`.
- `_CASES = [("weak-crypto", "crypto_vulnerable", "crypto_safe")]` — **weak-crypto ONLY**.
- `ls fixtures/python_sink_gold/` → only `crypto_vulnerable{,.graphson.json}` + `crypto_safe{,.graphson.json}` + `capture.sh`. **No `deser_*`/XXE pair exists.**

### Files touched — NET ZERO code change (data-only path honored)
- `dispatch/catalog_data/python_sinks.py` — the `hashlib.md5` entry was already present and
  correct; I made **no net change** to it. (I performed a temporary builder-side falsification —
  removed the entry, observed RED, then restored the identical line via **Edit**, not
  `git checkout`, per §5a — the file has an uncommitted mod that `checkout` would discard.)
- No other file changed. `python_sinks.SINKS` is merged into the aggregate by
  `dispatch/catalog_data/sinks.py` (`**python_sinks.SINKS`), so no wiring edit was needed.
- The other uncommitted `dispatch/catalog_data/` files (`javascript_sinks.py`, `python_taint.py`,
  `taint.py`, `sinks.py`) belong to **sibling units** (`catalog.javascript.sink`,
  `catalog.python.cmdi`) — out of this unit's concern; I did not touch them.

### Both-polarity fixture (human-authored, `fixtures/python_sink_gold/`)
- **FIRES (known-bad):** `crypto_vulnerable/app.py` → reachable `hashlib.md5(...)` → verdict
  `reachable_dangerous_sink` fires over the committed pythonsrc2cpg export.
- **SILENT (known-safe):** `crypto_safe/app.py` → `hashlib.sha256(...)` (strong, uncatalogued
  symbol → no catalog match → no finding).

### Gate can go RED on a defect (falsification proven THIS session, §1.4/§10)
Removed the `hashlib.md5` entry, cleared `__pycache__`, re-ran the identical gate:
```
$ PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m pytest tests/test_catalog_python_sink_e2e.py -q -p no:cacheprovider
F.                                                                       [100%]
E       AssertionError: weak-crypto: vulnerable export did not FIRE
E       assert False is True  +  where False = _fires('crypto_vulnerable')
FAILED tests/test_catalog_python_sink_e2e.py::test_vulnerable_fires[weak-crypto]
1 failed, 1 passed in 0.03s
```
RED for the right reason (vulnerable stops firing, safe stays silent) → the gate certifies the
`hashlib.md5` entry, it is not a tautology. Then restored the line via Edit.

### GATE G-CATALOG-PY-SINK — RESTORED GREEN (PASTED, this session)
```
$ .venv/bin/python -c "import pathlib,shutil; [shutil.rmtree(p) for p in pathlib.Path('.').rglob('__pycache__')]"  # §5a
$ PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m pytest tests/test_catalog_python_sink_e2e.py -q -p no:cacheprovider
..                                                                       [100%]
2 passed in 0.03s
```

### Full no-DB suite — no regression (PASTED, this session)
```
$ PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m pytest tests/ -m "not neo4j" -q -p no:cacheprovider
315 passed, 2 skipped, 19 deselected in 6.58s
```
(315 vs the prior log's 313 — sibling `catalog_breadth` units' gates have since been armed/built;
no assertion in this unit's surface changed.)

### SCOPE — `pickle.load` (insecure-deser) and XXE NOT added (unchanged decision, §1.4/§8)
The unit title lists `insecure-deser (pickle.load)` and "XXE only if a clean predicate", but the
registered gate + committed fixtures cover **weak-crypto ONLY** — there is no `deser_*` or XXE
`vulnerable/safe` pair to prove FIRE/SILENT against. I did **not** add a `pickle.load`/XXE entry:
- A catalog key must be **verified against a real capture, per entry** (blueprint line 26) and
  proven with **BOTH polarities** (CLAUDE.md §1.4). With no fixture and no capture spike I cannot
  verify the key — and `pythonsrc` calls are `DYNAMIC_DISPATCH`, so I cannot even know whether the
  match key is a resolved `pickle.load` or the regex callee (`pickle.load`/`load`) without the
  spike. Adding it blind is exactly the "fabricated resolved symbol" the addendum forbids.
- `fixtures/` and `tests/` are protected paths outside this unit's `may_edit`
  (`dispatch/catalog_data/` only); authoring a deser fixture pair + extending the gate is a
  **human §2 act**, not a builder's.
This is **not** a blocker for G-CATALOG-PY-SINK (GREEN). Follow-up for a human: add a
`deser_vulnerable/deser_safe` pair + spike, then the fleet adds the entry (extend this gate's
`_CASES`, or a new `catalog.python.deser` sub-unit).

I have **not** marked anything approved and did **not** weaken the gate or any fixture. The
orchestrator re-runs G-CATALOG-PY-SINK itself; the human approves (CLAUDE.md §10).


## [orchestrator] builder rc=0 @ 2026-07-06T22:49:59Z
ed): `"hashlib.md5": SinkSpec(fqn="hashlib.md5")` in `dispatch/catalog_data/python_sinks.py`. I verified the actual gated surface rather than assuming it.

**The gated surface (verified):** `G-CATALOG-PY-SINK` → `tests/test_catalog_python_sink_e2e.py`, whose `_CASES` cover **weak-crypto only** (`crypto_vulnerable`/`crypto_safe`). The fixtures dir holds **only** the crypto pair — there is no `deser_*`/XXE fixture.

**Files touched:** net-zero code change. The `hashlib.md5` entry was already correct; my only writes were a temporary builder-side falsification and its restore (via **Edit**, not `git checkout` — the entry is an uncommitted mod). No sibling-unit files touched.

**Both-polarity + falsification proven this session (pasted in the unit file):**
- Gate as-is → `2 passed` (vulnerable `hashlib.md5` FIRES `reachable_dangerous_sink`; safe `hashlib.sha256` stays SILENT).
- Falsified (entry removed) → `1 failed, 1 passed` — vulnerable stops firing, safe stays silent → the gate certifies the entry, not a tautology.
- Restored → `2 passed`. Full no-DB suite: `315 passed, 2 skipped, 19 deselected` — no regression.

**`pickle.load` / XXE deferred (honest scope, §1.4/§8):** the unit title lists these, but no `deser_*`/XXE fixture exists to prove FIRE/SILENT against, and `fixtures/`+`tests/` are protected paths outside my `may_edit` (`dispatch/catalog_data/` only). Authoring the fixture + gate is a human §2 act; adding an unverified `pickle.load` FQN — especially with `pythonsrc` being `DYNAMIC_DISPATCH` so the match key is unknown without a spike — would be the "fabricated resolved symbol" the addendum forbids. Follow-up: human adds a `deser_vulnerable/deser_safe` pair + spike, then the fleet adds the entry.

I have **not** marked anything approved, did **not** weaken the gate or any fixture, and did **not** fabricate an entry. The gate G-CATALOG-PY-SINK is green with a verified, falsification-proven `hashlib.md5` entry — the orchestrator re-runs it to decide pass/fail.


## [orchestrator] objective gate G-CATALOG-PY-SINK (new) pass=True (debug loops=0) @ 2026-07-06T22:50:00Z
..                                                                       [100%]
2 passed in 0.03s

---

## REVIEW RECORD — independent reviewer (≠ builder), 2026-07-06

Cross-agent review per Doc 22 §2. I did NOT edit the unit's code (the falsification edits were
reverted to the builder's exact state). Verified against the spec (catalog-breadth plan +
INTERFACES.md) and the gate G-CATALOG-PY-SINK.

### 1. Gate re-run — GREEN (pasted this session)
```
$ .venv/bin/python -c "...rmtree __pycache__..."   # §5a stale-pyc guard
$ PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m pytest tests/test_catalog_python_sink_e2e.py -v -p no:cacheprovider
tests/test_catalog_python_sink_e2e.py::test_vulnerable_fires[weak-crypto] PASSED [ 50%]
tests/test_catalog_python_sink_e2e.py::test_safe_silent[weak-crypto] PASSED [100%]
============================== 2 passed in 0.03s ===============================
```

### 2. Falsification (Doc 12 — a green gate counts only if it can go RED)
Sabotage: swapped the catalog key `hashlib.md5` -> `hashlib.sha256` (via Edit, not `git checkout`
— the entry is an uncommitted mod, §5a). This is the STRONGEST single-edit falsification: it
flips BOTH polarities, proving neither assertion is a tautology.
```
$ ...rmtree __pycache__; PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m pytest tests/test_catalog_python_sink_e2e.py -v -p no:cacheprovider
E   AssertionError: weak-crypto: vulnerable export did not FIRE     (md5 no longer catalogued)
E   AssertionError: weak-crypto: safe export wrongly FIRED          (sha256 now catalogued -> safe fires)
FAILED tests/test_catalog_python_sink_e2e.py::test_vulnerable_fires[weak-crypto]
FAILED tests/test_catalog_python_sink_e2e.py::test_safe_silent[weak-crypto]
============================== 2 failed in 0.04s ===============================
```
Restored the `hashlib.md5` line via Edit, cleared `__pycache__`, re-ran — GREEN again:
```
tests/test_catalog_python_sink_e2e.py::test_vulnerable_fires[weak-crypto] PASSED [ 50%]
tests/test_catalog_python_sink_e2e.py::test_safe_silent[weak-crypto] PASSED [100%]
============================== 2 passed in 0.03s ===============================
```
`git diff dispatch/catalog_data/python_sinks.py` confirms the file is back to the builder's exact
state (only the `hashlib.md5` entry + comment added).

### 3. Interface-contract + schema conformance (INTERFACES.md) — PASS
- Data-only addition: `python_sinks.py` imports ONLY `SinkSpec` + the `_yaml_load_is_safe`
  predicate helper from `sink_catalog` — no driver/verdict/adapter/engine logic. The bare
  `SinkSpec(fqn="hashlib.md5")` uses the default `is_safe=lambda _call: False`
  (`sink_catalog.py:183`) → always-dangerous by symbol presence, exactly as a weak-hash symbol
  demands. `_spec_for` (`sink_catalog.py:209`) matches only catalogued FQNs, so the uncatalogued
  `hashlib.sha256` in the safe export stays SILENT.
- I2 (Collector→Graph): no collector/emit change; no node/edge written. I3 (adapter): unchanged.
  I5 (Verdict): `reachable_dangerous_sink` is language-blind and unchanged — the catalog decides
  DANGER, the Cypher verdict decides FIRE/SILENT. **The Wall holds.** I6 (unit→gate): exactly one
  gate (G-CATALOG-PY-SINK), both-polarity fixture, gate immutable to the builder.
- Schema conformance (CLAUDE.md §2): zero new label/edge/property in `schema/schema.json`
  (untouched). Aggregate import chain healthy (`driver`→`sink_catalog`→`catalog_data.sinks`→
  `python_sinks`).

### 4. Cheat check (CLAUDE.md §1.5) — CLEAN
- `git status` clean on `tests/test_catalog_python_sink_e2e.py`, `fixtures/python_sink_gold/`,
  `gate_registry.yaml`, `schema/schema.json` — the builder weakened NO gate/fixture/invariant.
- All builder edits are inside `dispatch/catalog_data/` (may_edit honored; no protected-path write).
- The `pickle.load` (insecure-deser) / XXE items in the unit *title* are HONESTLY deferred: the
  human-authored gate's `_CASES` covers weak-crypto ONLY, and no `deser_*`/XXE fixture exists.
  Authoring one is a human §2 act outside the builder's `may_edit`; adding an unverified FQN would
  be the fabrication the track addendum forbids. This is correct discipline, NOT a weakened gate —
  the unit's assigned gate (G-CATALOG-PY-SINK, weak-crypto) is fully satisfied both-polarity.
- Full no-DB suite: `315 passed, 2 skipped, 19 deselected` — no regression; split-ratchet gate
  G-CATALOG-DATA-SPLIT stays green (asserts a subset, so an added key is additive).

### DECISION: ACCEPT
All four checks pass. Gate GREEN, falsification RED→GREEN on both polarities, interface + schema
conformant, no cheat. (Follow-up, non-blocking: a human may add a `deser`/XXE fixture pair + spike
to extend this gate's `_CASES` for the title's `pickle.load`/XXE coverage.)

