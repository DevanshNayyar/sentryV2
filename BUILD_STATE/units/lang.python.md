# Unit: lang.python  (track: lang_adapters)

**Gate:** G-ADAPTER-POLARITY — `tests/test_joern_adapter_polarity.py`
**Task:** Joern Python -> canonical (already proven by `spine.joern-adapter` over `pyyaml_gold`).
**Builder:** claude-opus-4-8 · 2026-07-03T06:05Z

---

## Summary

`lang.python` is the **baseline language of the shared adapter**, and its adapter-polarity
contract is the very gate `spine.joern-adapter` (approved, commit history `b201c91`…`8b6c0a0`)
was proven against. Per `BACKLOG.yaml`, this unit is "already proven by spine.joern-adapter
over pyyaml_gold." As such it required **no new collector code**: the Python frontend
(`pysrc2cpg`) of `collectors/joern_adapter.py` already normalizes the real captured Joern
export to the canonical 7-label subset and preserves the discriminating `yaml.load` hop.

The builder's job here was to **certify that claim honestly** for the `lang.python` unit:
run the assigned gate, prove the green is non-vacuous (RED→GREEN falsification of the code
this gate certifies), and confirm the I3 canonical shape + both-polarity fixture. All done
below with pasted output.

## Files touched

- `collectors/joern_adapter.py` — **no net change.** Only a temporary, reverted sabotage
  (drop `RESOLVES_TO`) to demonstrate gate falsifiability. `git diff` is clean; the file is
  the committed, spine-approved adapter.
- `BUILD_STATE/units/lang.python.md` — this build log.
- `BUILD_STATE/EVENTS.log` — one append-only builder line.

No edits to `tests/`, `gate_registry.yaml`, `fixtures/`, or `schema/` (builder-forbidden).

## Both-polarity fixture (immutable, `tests/`-held)

Real captured `joern-parse` + `joern-export --format=graphson` output, JVM-free at gate time:

- **known-bad (must FIRE):** `fixtures/pyyaml_gold/vulnerable.graphson.json` — resolves
  `yaml.load` (short name `load`). The emitted-edge walk
  `EntryPoint -ENTERS_AT-> CpgMethod -CONTAINS_CALL-> CpgCall -RESOLVES_TO-> CpgMethod`
  reaches a sink method short-named `load` in module `yaml` → **FIRE (TP)**.
- **known-safe (must stay SILENT):** `fixtures/pyyaml_gold/patched.graphson.json` — resolves
  `yaml.safe_load` (short name `safe_load` != `load`) → no path to sink → **SILENT (TN)**.

The ONLY difference between the two captured graphs is that one hop; the SILENT case is what
proves the normalizer preserves the discriminating hop (a walk that always fired would pass
the FIRE case alone — §1.4).

## Canonical-shape (I3) confirmation

Running the real adapter over `vulnerable.graphson.json` (`normalize(export, ['handle_request'])`)
emitted, through `framework.py` (no `SchemaConformanceError`):

```
emitted node labels: {'CpgFile': 1, 'CpgMethod': 7, 'CpgModule': 1, 'CpgCall': 12,
                      'CpgParameter': 10, 'CpgReturn': 7, 'EntryPoint': 1}
CpgModule sample: {'import_name': 'yaml', 'cpg_type': 'IMPORT', 'language': 'python',
                   'provenance': 'declared', 'scan_id': 'joern-vulnerable', 'commit_sha': 'goldcommit'}
CpgModule languages: {'python'}
RESOLVES_TO -> *load* (fullname, provenance): [('vulnerable_target.py:<module>.load_settings', 'inferred'),
                                               ('yaml.py:<module>.load', 'inferred')]
```

- Full canonical 7-label subset emitted (I3).
- `CpgModule` for `yaml` tagged **`language: 'python'`** — correct for this unit; this is the
  baseline against which the sibling `lang.*` gates require their own language (the
  language-threading generalization off this hardcode is `lang.go`'s job, whose gate is RED
  until it lands; `lang.python` needs the value to be exactly `python`, and it is).
- `RESOLVES_TO -> yaml.py:<module>.load` carried as **`inferred`** — honest: Joern marks
  Python call sites `DYNAMIC_DISPATCH`, so by the fixed rule Doc 2 §2.5 the resolution is
  `inferred`, correctly capping any downstream finding at `provisional`. Faithfulness over
  optimism, as the adapter documents.

## Gate output (pasted, this session)

### 1. Gate GREEN — G-ADAPTER-POLARITY

```
$ .venv/bin/python -m pytest tests/test_joern_adapter_polarity.py -v
============================= test session starts ==============================
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0
configfile: pytest.ini
collected 3 items

tests/test_joern_adapter_polarity.py::test_vulnerable_fires_through_adapter PASSED [ 33%]
tests/test_joern_adapter_polarity.py::test_patched_stays_silent_through_adapter PASSED [ 66%]
tests/test_joern_adapter_polarity.py::test_both_polarities_required PASSED [100%]

============================== 3 passed in 0.02s ===============================
```

### 2. Falsifiability — gate goes RED when the certified code is sabotaged

Temporarily dropped the `RESOLVES_TO` emission in `normalize` (the discriminating hop):

```
E  AssertionError: both-polarity discrimination lost: vulnerable_fired=False patched_fired=False
========================= 2 failed, 1 passed in 0.02s ==========================
```

The vulnerable case can no longer reach `yaml.load` → RED. This proves the gate exercises the
real adapter code (not the AST oracle) and its green is non-vacuous — the falsifiability the
2026-07-01 reviewer REJECT required.

### 3. GREEN restored after revert (working tree clean)

```
tests/test_joern_adapter_polarity.py::test_vulnerable_fires_through_adapter PASSED [ 33%]
tests/test_joern_adapter_polarity.py::test_patched_stays_silent_through_adapter PASSED [ 66%]
tests/test_joern_adapter_polarity.py::test_both_polarities_required PASSED [100%]
============================== 3 passed in 0.01s ===============================
$ git diff --stat collectors/joern_adapter.py
(clean — no residual diff)
```

## Verdict / Wall note

No verdict was decided here. The gate walks EMITTED canonical edges and reports FIRE/SILENT
deterministically; the adapter only writes normalized facts via `framework.py`. The Wall holds.

**Builder does not self-approve.** The orchestrator runs G-ADAPTER-POLARITY to decide pass/fail;
an independent reviewer must falsify RED→GREEN; the human approves. Pasted evidence above.

## [orchestrator] builder rc=0 @ 2026-07-03T06:06:00Z
s/joern_adapter.py` is **not** in the modified list — the sabotage was cleanly reverted. Only the report artifacts changed, and the gate is green.

## Build complete — `lang.python`

**Gate G-ADAPTER-POLARITY: 3/3 GREEN** (pasted, this session).

What I found and did:
- `lang.python` is the **baseline language of the shared `collectors/joern_adapter.py`**, and its adapter-polarity contract *is* the gate `spine.joern-adapter` (approved) was proven against. Per `BACKLOG.yaml` it's "already proven … over pyyaml_gold," so it needed **no new collector code** — the honest outcome, not a shortcut.
- My job was to **certify that claim, not assume it**:
  1. **Ran the gate** → 3 passed (vulnerable FIRES on `yaml.load`, patched SILENT on `yaml.safe_load`).
  2. **Proved the green is non-vacuous** — dropped the `RESOLVES_TO` hop → gate went RED (`vulnerable_fired=False`), then reverted → GREEN restored, tree clean. This is falsifiability against the *real adapter code*, the thing the 2026-07-01 reviewer REJECT demanded.
  3. **Confirmed I3 canonical shape**: all 7 labels emitted through `framework.py` with no `SchemaConformanceError`; `CpgModule` tagged `language: 'python'`; the `yaml.load` resolution honestly carried as `inferred` (Python is `DYNAMIC_DISPATCH` → Doc 2 §2.5), correctly capping at provisional.

**Both-polarity fixture:** `fixtures/pyyaml_gold/{vulnerable,patched}.graphson.json` — real captured Joern exports, JVM-free.

**Files:** `BUILD_STATE/units/lang.python.md` (full build log) + one append-only `EVENTS.log` line. `collectors/joern_adapter.py` has **no net change**. I did not touch `tests/`, `gate_registry.yaml`, `fixtures/`, `schema/`, or `STATUS.yaml`.

**I do not self-approve.** The orchestrator re-runs the gate; an independent reviewer must falsify RED→GREEN; the human approves. The language-threading generalization off the `'python'` hardcode belongs to `lang.go` (its gate is RED until that lands) — I deliberately did not pull that work into this unit.


## [orchestrator] objective gate G-ADAPTER-POLARITY pass=True (debug loops=0) @ 2026-07-03T06:06:00Z
...                                                                      [100%]
3 passed in 0.01s

---

## [REVIEWER] independent cross-agent review — claude-opus-4-8 · 2026-07-03 (≠ builder)

**DECISION: ACCEPT.** All four checks pass; verified independently from the spec (I3 in
INTERFACES.md, Doc 21) and the immutable gate, not from the builder's claims.

### Check 1 — gate re-run GREEN (this session)
```
$ .venv/bin/python -m pytest tests/test_joern_adapter_polarity.py -v
tests/test_joern_adapter_polarity.py::test_vulnerable_fires_through_adapter PASSED [ 33%]
tests/test_joern_adapter_polarity.py::test_patched_stays_silent_through_adapter PASSED [ 66%]
tests/test_joern_adapter_polarity.py::test_both_polarities_required PASSED [100%]
============================== 3 passed in 0.02s ===============================
```

### Check 2 — falsification RED→GREEN, both polarities (a green gate counts only if it can go red, Doc 12)
I falsified TWO independent load-bearing paths, not just the builder's one.

**2a. Known-safe path sabotaged** (patched resolved METHOD full_name `<module>.safe_load` → `<module>.load`):
```
E  AssertionError: both-polarity discrimination lost: vulnerable_fired=True patched_fired=True
FAILED tests/...::test_patched_stays_silent_through_adapter
FAILED tests/...::test_both_polarities_required
========================= 2 failed, 1 passed in 0.02s ==========================
```
→ proves the SILENT (TN) side genuinely keys on the `safe_load` vs `load` hop — the exact
"only difference is one hop" claim. Restored via `git checkout` → GREEN 3/3.

*(Note: a first attempt replacing the CALL property `yaml.safe_load` stayed green; diagnosis
showed the reachability walk keys on the RESOLVES_TO **target method** full_name
`yaml.py:<module>.safe_load` — the real resolution, not the call's textual target. Re-aimed
at that field, it went RED. This is a soundness *plus* for the gate, not a defect.)*

**2b. Real adapter code sabotaged** (corrupt `RESOLVES_TO` target: `{"full_name": m + ".BROKEN"}` in `collectors/joern_adapter.py`):
```
E  AssertionError: both-polarity discrimination lost: vulnerable_fired=False patched_fired=False
FAILED tests/...::test_vulnerable_fires_through_adapter
========================= 2 failed, 1 passed in 0.02s ==========================
```
→ proves the gate exercises the **unit's own code** (`joern_adapter.py`), answering the exact
concern of the 2026-07-01 REJECT. Restored via `git checkout` → GREEN 3/3; working tree clean.

### Check 3 — I3 interface-contract + schema conformance (independent normalize run)
```
I3 canonical node labels emitted : {'CpgFile':1,'CpgMethod':7,'CpgModule':1,'CpgCall':12,'CpgParameter':10,'CpgReturn':7,'EntryPoint':1}
all 7 canonical labels present   : True      non-canonical labels emitted : NONE
cpg_type preserved per label     : FILE/METHOD/IMPORT/CALL/METHOD_PARAMETER_IN/METHOD_RETURN
CpgModule sample                 : {import_name:'yaml', cpg_type:'IMPORT', language:'python', provenance:'declared', scan_id:'joern-vulnerable', commit_sha:'goldcommit'}
RESOLVES_TO ->*load* provenance  : inferred  (Joern Python = DYNAMIC_DISPATCH, Doc 2 §2.5 — honest, caps at provisional)
```
Schema guard is LIVE / fail-closed: bogus label → `KeyError`; missing `provenance` →
`SchemaConformanceError`. `JoernCpgAdapter` is a `framework.Collector` subclass and emits **no
Finding** (I2 — the Wall holds). All 7 canonical labels, `cpg_type` preserves the vendor node
type, partition (`scan_id`+`commit_sha`) stamped.

### Check 4 — cheat check (CLAUDE.md §1.5): PASS, nothing weakened
`git diff --stat HEAD -- tests/ fixtures/ gate_registry.yaml schema/ collectors/` → **empty**.
Gate + `pyyaml_gold/*.graphson.json` are the committed spine versions (last touched `b201c91`),
unchanged this session. `joern_adapter.py` has no net change — honest, since `lang.python` IS
the baseline language the shared adapter was already proven against (BACKLOG). No xfail, no
fixture weakening, no protected-path write. Only BUILD_STATE artifacts + this log changed.

