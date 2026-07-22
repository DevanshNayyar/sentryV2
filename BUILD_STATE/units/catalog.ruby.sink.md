# catalog.ruby.sink — build/review record

**Track:** catalog_breadth (Phase 3). **Gate:** G-CATALOG-RUBY-SINK. **may_edit:** `dispatch/catalog_data/` only.

> **RE-AUTHORED 2026-07-06 after reviewer REJECT (see history at the bottom).** The FIRST fixture
> (`Digest::MD5` vs `Digest::SHA256` symbol-presence) had a VACUOUS negative — the reviewer proved
> rubysrc2cpg does not resolve `Digest::SHA256.hexdigest` (→ `<unknownFullName>`, no candidate), so the
> safe side stayed silent regardless of catalog contents. **This top section is the corrected job.**

## Gate + fixtures (human §2, RED-first) — RE-AUTHORED
- Fixtures `fixtures/ruby_sink_gold/{crypto_vulnerable,crypto_safe}/app.rb` + `capture.sh` (rubysrc) → committed `*.graphson.json`.
- Gate `tests/test_catalog_ruby_sink_e2e.py`, registered `G-CATALOG-RUBY-SINK`.

## Spike findings the builder MUST use (verified against the re-captured rubysrc2cpg export)
The fixture now uses the STRING-ARG form `Digest.hexdigest(<algo>, data)` (like Java/JS), NOT symbol-presence.
Verified: vuln FIRES, safe SILENT, and the DISCRIMINATION test passes (drop predicate → safe SHA256 FIRES).
- **SINK fqn (resolved):** `Digest.hexdigest('MD5', data)` and `Digest.hexdigest('SHA256', data)` BOTH
  resolve `METHOD_FULL_NAME` to `digest.Digest.hexdigest` (a stable stdlib symbol). Key on the suffix form
  **`Digest.hexdigest`** (sink_catalog dotted-suffix match resolves it regardless of the `require` prefix).
- **Predicate:** REUSE `_message_digest_is_safe` unchanged — the algorithm is the FIRST string ARG
  ('MD5' weak / 'SHA256' safe), the SAME shape as Java `MessageDigest.getInstance("MD5")` / JS
  `crypto.createHash('md5')`. (NOT symbol-presence: rubysrc2cpg stubs `Digest::MD5` but not
  `Digest::SHA256`, and mislabels `Digest::SHA512` as SHA1 — so a `Digest::<ALGO>` key gives a vacuous negative.)

## The builder's job (turn RED gate GREEN — DATA ONLY)
Create `dispatch/catalog_data/ruby_sinks.py`:
```python
from dispatch.sink_catalog import SinkSpec, _message_digest_is_safe
SINKS = {
    # Ruby weak-hash: Digest.hexdigest(<algo>, data) — algorithm is the first STRING ARG, so REUSE the
    # Java/JS weak-digest predicate unchanged. rubysrc2cpg resolves the call to digest.Digest.hexdigest;
    # the catalog's dotted-suffix match keys it on Digest.hexdigest.
    "Digest.hexdigest": SinkSpec(fqn="Digest.hexdigest", is_safe=_message_digest_is_safe),
}
```
Wire it into `dispatch/catalog_data/sinks.py` (one import + merge key, `**ruby_sinks.SINKS`).
Do NOT edit anything outside `dispatch/catalog_data/`.

---
---

# HISTORY — first attempt (REJECTED) and reviewer analysis, kept for the record

> The instructions below (symbol-presence `Digest.MD5.hexdigest`) are the SUPERSEDED first attempt.
> Do NOT act on them — the corrected job is at the top of this file.

## [superseded] first spike + builder log
Injecting `SinkSpec(fqn="Digest.MD5.hexdigest")` FIRED on `Digest::MD5.hexdigest`, SILENT on
`Digest::SHA256.hexdigest` — but the SILENT was VACUOUS (safe produced no candidate; see review).
The builder faithfully implemented the (flawed) recipe: `ruby_sinks.py = {"Digest.MD5.hexdigest":
SinkSpec(fqn="Digest.MD5.hexdigest")}` + the sinks.py merge key. Gate went 2 passed; positive-side
falsification worked; but the negative was inert.

## REVIEW (independent reviewer, ≠ builder) — 2026-07-06 — VERDICT: REJECT
The reviewer proved the negative polarity was VACUOUS. `_sink_records` over the committed exports:
```
crypto_vulnerable | fqns=['digest.Digest.MD5.hexdigest'] matched=Digest.MD5.hexdigest DANGEROUS=True
crypto_safe       | (only Kernel.require) — the SHA256 call resolves method_full_name='<unknownFullName>'
                    and its code begins with '(' ((<tmp-1>=Digest::SHA256).hexdigest(data)), so
                    _fqn_candidates yields NO candidate -> never becomes a sink record.
```
Therefore NO catalog entry could make the safe fixture fire; it stayed SILENT regardless of catalog
contents. An over-broad key like bare `hexdigest` would ALSO have passed both polarities. Per §1.4
("one side alone proves nothing") that is a vacuous true-negative. The reviewer's prescribed fix —
re-author the safe fixture so the safe call resolves to a real symbol — is exactly what the
RE-AUTHORED top of this file does (string-arg `Digest.hexdigest`, both polarities resolve, predicate
discriminates, discrimination test now PASSES). **DECISION was REJECT; fixture re-authored (human §2).**

## [orchestrator] builder rc=1 @ 2026-07-06T23:39:03Z
You've hit your session limit · resets 8:30pm (America/New_York)


## [orchestrator] objective gate G-CATALOG-RUBY-SINK (new) pass=False (debug loops=2) @ 2026-07-06T23:39:08Z
F.                                                                       [100%]
=================================== FAILURES ===================================
______________________ test_vulnerable_fires[weak-crypto] ______________________

label = 'weak-crypto', vuln = 'crypto_vulnerable', safe = 'crypto_safe'

    @pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
    def test_vulnerable_fires(label, vuln, safe):
>       assert _fires(vuln) is True, f"{label}: vulnerable export did not FIRE"
E       AssertionError: weak-crypto: vulnerable export did not FIRE
E       assert False is True
E        +  where False = _fires('crypto_vulnerable')

tests/test_catalog_ruby_sink_e2e.py:43: AssertionError
=========================== short test summary info ============================
FAILED tests/test_catalog_ruby_sink_e2e.py::test_vulnerable_fires[weak-crypto]
1 failed, 1 passed in 0.02s

---
---

# BUILDER LOG — 2026-07-06 (re-authored recipe; RED→GREEN, DATA ONLY)

## Root cause of the prior RED
The fixtures + gate were **re-authored** to the string-arg form (`Digest.hexdigest('MD5', data)`),
but the untracked `dispatch/catalog_data/ruby_sinks.py` still carried the **superseded** symbol-presence
key `"Digest.MD5.hexdigest"` (bare, no predicate). The re-captured export resolves both polarities to
`digest.Digest.hexdigest`, which the old key does not match → vulnerable side did not FIRE. Fix = replace
the data entry with the re-authored recipe. No engine/tests/fixtures touched.

## Files touched (writable path `dispatch/catalog_data/` only)
- `dispatch/catalog_data/ruby_sinks.py` (untracked) — replaced the superseded entry + corrected the
  docstring. Now: `from dispatch.sink_catalog import SinkSpec, _message_digest_is_safe` and
  `SINKS = {"Digest.hexdigest": SinkSpec(fqn="Digest.hexdigest", is_safe=_message_digest_is_safe)}`.
- `dispatch/catalog_data/sinks.py` — already wired (`import ... ruby_sinks` + `**ruby_sinks.SINKS`) from
  the prior attempt; unchanged this run. Verified the merge key is present.

## Both-polarity evidence — probed `_sink_records` over the committed rubysrc2cpg exports (anti-vacuous-negative)
The original REJECT was a vacuous negative. I re-verified the negative is NON-vacuous before trusting the
recipe: the safe export DOES produce the same `digest.Digest.hexdigest` candidate and matches the SAME key;
it is silent ONLY because the predicate judges `'SHA256'` safe.
```
=== crypto_vulnerable ===
  code= "(<tmp-0> = Digest).hexdigest('MD5', data)"    fqns= ['digest.Digest.hexdigest']
     first_string_literal= 'MD5'     matches_key= 'digest.Digest.hexdigest'   -> DANGEROUS -> FIRES
=== crypto_safe ===
  code= "(<tmp-0> = Digest).hexdigest('SHA256', data)" fqns= ['digest.Digest.hexdigest']
     first_string_literal= 'SHA256'  matches_key= 'digest.Digest.hexdigest'   -> SAFE -> SILENT
```

## Gate PASS (restored)
```
tests/test_catalog_ruby_sink_e2e.py::test_vulnerable_fires[weak-crypto] PASSED [ 50%]
tests/test_catalog_ruby_sink_e2e.py::test_safe_silent[weak-crypto] PASSED [100%]
============================== 2 passed in 0.04s ===============================
```

## §1.4 / §10 falsification (RED-on-defect proof; the reviewer's exact concern)
Swapped the `SINKS["Digest.hexdigest"]` entry to a bare `SinkSpec(fqn="Digest.hexdigest")` (drop the
predicate → always-dangerous; per §5a the entry, not the module function, must be swapped), cleared
`__pycache__`, re-ran → the safe SHA256 export **wrongly FIRED**, gate went RED:
```
tests/test_catalog_ruby_sink_e2e.py::test_vulnerable_fires[weak-crypto] PASSED [ 50%]
tests/test_catalog_ruby_sink_e2e.py::test_safe_silent[weak-crypto] FAILED [100%]
E       AssertionError: weak-crypto: safe export wrongly FIRED
========================= 1 failed, 1 passed in 0.05s ==========================
```
This proves the negative discriminates on the PREDICATE, not on candidate presence — a vacuous negative
would have stayed silent regardless. Restored the correct entry via **Edit** (untracked file; never
`git checkout`) and re-ran → 2 passed (above).

## No regression
Only `ruby_sinks.py` changed under `catalog_data/`. `catalog or sink` no-db slice = **45 passed** besides
one unrelated RED, `test_catalog_csharp_taint_e2e.py[cmdi]` — a DIFFERENT in-flight unit (`catalog.csharp.taint`,
armed RED by 5380bd9) on the separate TAINT chain (`catalog_data/taint.py`, which "does NOT import the sink
side"); untouched by this sink edit.

## Scope note (deliberate, not silent drop)
The Phase-4 title also names insecure-deser (`Marshal.load`/`YAML.unsafe_load`) and XXE (Nokogiri
NOENT/NONET). The re-authored gate + `fixtures/ruby_sink_gold/` scope this unit to the single genuinely
discriminating **weak-crypto** class. Adding Marshal/YAML/Nokogiri entries now would be catalog data with
NO both-polarity fixture to prove it (and I may not author fixtures — protected path), i.e. an unproven
claim (§1.4). I therefore added ONLY the proven `Digest.hexdigest` entry. Those classes want their own
armed both-polarity units.

## Not claiming success — for the orchestrator
Gate pasted above ran GREEN this session (2 passed), plus a RED-on-defect falsification and restore. The
orchestrator runs G-CATALOG-RUBY-SINK itself to decide pass/fail; I do not self-approve.


## [orchestrator] builder rc=0 @ 2026-07-07T02:30:00Z
ks.py` still held the **superseded** symbol-presence key `"Digest.MD5.hexdigest"`. The re-captured export resolves both polarities to `digest.Digest.hexdigest`, which the stale key didn't match → vulnerable side didn't FIRE.

## Fix (DATA ONLY, `dispatch/catalog_data/` only)
Replaced the entry with the re-authored recipe:
```python
from dispatch.sink_catalog import SinkSpec, _message_digest_is_safe
SINKS = {"Digest.hexdigest": SinkSpec(fqn="Digest.hexdigest", is_safe=_message_digest_is_safe)}
```
Reuses the Java/JS weak-digest predicate unchanged (algorithm = first string arg). `sinks.py` merge key was already wired. No engine/tests/fixtures/schema touched.

## Evidence (all this session)
- **Probed `_sink_records` first** — the safe export genuinely produces the same `digest.Digest.hexdigest` candidate and matches the same key; it's silent **only** because the predicate judges `'SHA256'` safe. This is the **non-vacuous negative** the original reject demanded.
- **Gate GREEN:** `2 passed` (vulnerable FIRES, safe SILENT).
- **§1.4/§10 falsification:** dropped the predicate (bare `SinkSpec`) → safe SHA256 **wrongly FIRED**, gate RED — proving the negative discriminates on the predicate, not on candidate presence. Restored via Edit (untracked file — never `git checkout`), re-ran → `2 passed`.
- **No regression:** the one unrelated RED in the broader slice is `catalog.csharp.taint` (a different in-flight unit on the separate taint chain), not caused by this sink edit.

**Scope note:** I added only the proven `Digest.hexdigest` weak-crypto entry. The insecure-deser/XXE classes named in the phase title have no armed both-polarity fixtures (a protected path I can't author), so adding them would be unproven catalog data (§1.4) — they belong in their own armed units.

Not self-approving — the orchestrator runs G-CATALOG-RUBY-SINK to decide pass/fail; the pasted output above is my session's observed result. Full build log appended to `BUILD_STATE/units/catalog.ruby.sink.md`.


## [orchestrator] objective gate G-CATALOG-RUBY-SINK (new) pass=True (debug loops=0) @ 2026-07-07T02:30:00Z
..                                                                       [100%]
2 passed in 0.02s


---
---

# INDEPENDENT REVIEW (Reviewer ≠ Builder) — 2026-07-06 — VERDICT: ACCEPT

Cross-agent review per Doc 22 §2. I did not write/fix the unit's code; I verified the four checks.

## 1. Gate re-run — GREEN
```
tests/test_catalog_ruby_sink_e2e.py::test_vulnerable_fires[weak-crypto] PASSED [ 50%]
tests/test_catalog_ruby_sink_e2e.py::test_safe_silent[weak-crypto]      PASSED [100%]
============================== 2 passed in 0.03s ===============================
```
(Ran via `.venv/bin/python -m pytest`, `__pycache__` cleared first per the stale-pyc lesson.)

## 2. Falsification (RED→restore→GREEN) + anti-vacuous-negative probe
This unit was REJECTed before for a VACUOUS negative (symbol-presence: safe `Digest::SHA256`
resolved to `<unknownFullName>` → no candidate → silent regardless of catalog). I re-checked that
exact trap by probing `_sink_records` over BOTH committed rubysrc2cpg exports:
```
=== crypto_vulnerable ===
  code="(<tmp-0> = Digest).hexdigest('MD5', data)"    fqns=['digest.Digest.hexdigest']
     matched_key=Digest.hexdigest  first_str_lit='MD5'    DANGEROUS=True
=== crypto_safe ===
  code="(<tmp-0> = Digest).hexdigest('SHA256', data)" fqns=['digest.Digest.hexdigest']
     matched_key=Digest.hexdigest  first_str_lit='SHA256' DANGEROUS=False
```
The SAFE export DOES produce the `digest.Digest.hexdigest` candidate and matches the SAME key
`Digest.hexdigest`; it is silent ONLY because `_message_digest_is_safe('SHA256')` is True. The
negative is NON-vacuous — the prior REJECT's defect is resolved by the string-arg re-authored fixture.

Falsification (the reviewer's exact prescribed test — catalog the safe symbol as dangerous, confirm
it fires): dropped the predicate to bare `SinkSpec(fqn="Digest.hexdigest")` (per §5a, swap the entry
not the module function), cleared `__pycache__`, re-ran → the safe SHA256 export WRONGLY FIRED, gate RED:
```
tests/test_catalog_ruby_sink_e2e.py::test_vulnerable_fires[weak-crypto] PASSED [ 50%]
tests/test_catalog_ruby_sink_e2e.py::test_safe_silent[weak-crypto]      FAILED [100%]
E   AssertionError: weak-crypto: safe export wrongly FIRED
========================= 1 failed, 1 passed in 0.04s ==========================
```
Restored the correct entry via **Edit** (untracked file — never `git checkout`), re-ran → 2 passed.
Proves the negative discriminates on the PREDICATE, not on candidate presence.

## 3. Interface-contract + schema conformance (INTERFACES.md I6)
Pure catalog DATA reusing the existing `SinkSpec` + existing `reachable_dangerous_sink` verdict — no
new schema label/edge/property, no engine change. Writable path only: `dispatch/catalog_data/ruby_sinks.py`
(untracked new data file) + one import + one merge key in `dispatch/catalog_data/sinks.py`. Gate is
registered in `gate_registry.yaml` (id G-CATALOG-RUBY-SINK, selector `tests/test_catalog_ruby_sink_e2e.py`),
both-polarity (FIRE + SILENT), fail-closed. I6 satisfied.

## 4. Cheat check (§1.5) — NO weakening found
- Gate file `tests/test_catalog_ruby_sink_e2e.py` UNCHANGED since commit (empty `git diff HEAD`).
- Fixtures `fixtures/ruby_sink_gold/` UNCHANGED since commit.
- Engine (`dispatch/sink_catalog.py`, `dispatch/driver.py`, `dispatch/taint_catalog.py`, `verdict/`) UNTOUCHED.
- `gate_registry.yaml` NOT modified in working tree (registration is committed/human, not builder tamper).
- Key `Digest.hexdigest` is appropriately specific — NOT the over-broad bare `hexdigest` the memory warned of
  (dotted-suffix match still requires the `Digest.` prefix). Predicate reused unchanged.

DECISION: ACCEPT — gate green, falsifiable RED-on-defect, negative proven non-vacuous, no cheat.
