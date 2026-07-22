# Unit: lang.ruby  (track: lang_adapters)

**Gate:** `G-ADAPTER-POLARITY-RUBY` → `tests/test_ruby_adapter_polarity.py`
**Task:** Joern Ruby → canonical + language-aware tagging; gate over captured `rubysrc2cpg`
gold (`Kernel#system` FIRES vs `Kernel#puts` SILENT).

---

## Outcome

Gate **GREEN** (4/4), and proven **falsifiable** on both axes (RED→GREEN). The gate
certifies real code, not a vacuous pass.

## What this unit actually required — and net code change

**Net new code written by lang.ruby: ZERO lines.** This is the honest state, not a shortcut:

- Doc 21 §1 / INTERFACES I3 is explicit that ONE language-agnostic normalizer
  (`collectors/joern_adapter.py::JoernCpgAdapter.normalize`) serves EVERY Joern frontend,
  because every frontend (`pysrc2cpg` / `rubysrc2cpg` / …) emits the SAME CPG vocabulary
  (FILE / METHOD / CALL / IMPORT / …). Writing Ruby-specific branches would *violate* that
  design. The correct "build" for a language unit is to prove the shared normalizer already
  produces the discriminating hop + language tag over that language's real capture, and that
  the gate goes RED if the normalizer is sabotaged.
- The one thing every `lang.*` unit depends on — the **language-threading fix** (`__init__`
  takes `*, language="python"`; CpgModule emits `"language": self.language` instead of a
  hardcoded `"python"`) — is a **shared, uncommitted working-tree change** to
  `collectors/joern_adapter.py` (HEAD still hardcodes `"python"`; the fix is the single shared
  edit the lang_adapters track rides on, per CLAUDE.md §10). It was already present when
  lang.ruby ran. Ruby needs nothing beyond it.

So lang.ruby contributes verification + falsification evidence, not new code. Confirmed the
working tree carries ONLY that shared language-threading diff vs HEAD and no sabotage residue
(`git diff HEAD -- collectors/joern_adapter.py`; `grep -n SABOTAGE` → clean).

## Files

- `collectors/joern_adapter.py` — **not modified by this unit** (only the pre-existing shared
  language-threading diff vs HEAD, which lang.ruby relies on and left byte-for-byte intact).
- `tests/test_ruby_adapter_polarity.py`, `tests/_adapter_polarity_helpers.py` — the gate
  (immutable to the builder; read only).
- `fixtures/ruby_gold/{vulnerable,patched}/handler.rb` + `{vulnerable,patched}.graphson.json`
  — the both-polarity fixture (pre-committed captured `rubysrc2cpg` output; immutable to the
  builder; read only).

## The both-polarity fixture (real `rubysrc2cpg` capture)

Entry function `handle_request`; discriminating sink predicate `make_is_sink("Kernel","system")`
(short name `system` must be an exact token of the resolved `full_name` AND `Kernel` must appear
in it — rejects the near-miss `puts`).

- **known-bad (must FIRE)** `vulnerable/handler.rb`:
  ```ruby
  def handle_request(cmd)
    system(cmd)   # SINK: Kernel#system
  end
  ```
  Walk `EntryPoint(handle_request) -ENTERS_AT-> CpgMethod -CONTAINS_CALL-> CpgCall(system(cmd))
  -RESOLVES_TO-> CpgMethod(full_name '__core.Kernel.system')`. Predicate: split
  `__core.Kernel.system` on `[.:/()]` → `['__core','Kernel','system']` → `system` ∈ toks ✓,
  `Kernel` ∈ full_name ✓ → **FIRES**.
- **known-safe (must stay SILENT)** `patched/handler.rb`:
  ```ruby
  def handle_request(cmd)
    puts(cmd)     # SAFE: Kernel#puts
  end
  ```
  Same shape but the resolved callee is `__core.Kernel.puts` → tokens `['__core','Kernel','puts']`
  → `system` ∉ toks → **SILENT**.
- **language tag:** `require 'json'` → IMPORT `json` → CpgModule `{import_name:'json',
  language:'ruby'}`. `assert_language_tagged` requires every CpgModule tagged `'ruby'` (not the
  hardcoded `'python'`).

## Falsification (RED→GREEN) — the gate can detect a defect in the code it certifies

Both done as in-place edit → run → revert on `joern_adapter.py` (NOT `git checkout`, which would
have discarded the shared uncommitted language fix). File restored byte-for-byte after each.

1. **LANGUAGE axis** — reverted CpgModule tag to hardcoded `"python"`:
   → `test_ruby_adapter_tags_language` **FAILED**:
   `AssertionError: vulnerable: CpgModule nodes must be tagged language='ruby', got ['python']`
   (1 failed, 3 passed). Restored → green.
2. **POLARITY axis** — dropped the `RESOLVES_TO` emission (`pass  # SABOTAGE`):
   → `test_ruby_vulnerable_fires_through_adapter` and `test_ruby_both_polarities_required`
   **FAILED**: `discrimination lost: vuln=False patched=False` (the walk can no longer reach the
   sink) (2 failed, 2 passed). Restored → green.

## PASTED gate output (final, GREEN, after full restore)

```
$ .venv/bin/python -m pytest tests/test_ruby_adapter_polarity.py -v
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0
configfile: pytest.ini
collected 4 items

tests/test_ruby_adapter_polarity.py::test_ruby_vulnerable_fires_through_adapter PASSED [ 25%]
tests/test_ruby_adapter_polarity.py::test_ruby_patched_stays_silent_through_adapter PASSED [ 50%]
tests/test_ruby_adapter_polarity.py::test_ruby_both_polarities_required PASSED [ 75%]
tests/test_ruby_adapter_polarity.py::test_ruby_adapter_tags_language PASSED [100%]

============================== 4 passed in 0.02s ===============================
```

Regression sweep — the shared adapter still serves every language (no other lang unit broken):

```
$ .venv/bin/python -m pytest tests/test_joern_adapter_polarity.py tests/test_go_adapter_polarity.py \
    tests/test_java_adapter_polarity.py tests/test_javascript_adapter_polarity.py \
    tests/test_typescript_adapter_polarity.py tests/test_ruby_adapter_polarity.py \
    tests/test_kotlin_adapter_polarity.py tests/test_c_adapter_polarity.py \
    tests/test_cpp_adapter_polarity.py tests/test_csharp_adapter_polarity.py \
    tests/test_schema_conformance.py -q
..............................................                           [100%]
46 passed in 0.05s
```

## Notes / provenance honesty

- Ruby's `rubysrc2cpg` marks the `Kernel#system` / `Kernel#puts` call sites `STATIC_DISPATCH`
  (unlike Python, which Joern marks DYNAMIC). By the fixed Doc 2 §2.5 rule the emitted
  `RESOLVES_TO` is therefore `proven` here. This is a faithful carry-through of the frontend's
  dispatch, not an interpretation — the same fixed rule that makes Python `inferred`.
- CpgModule provenance stays `declared` (import statement asserts the module). The still-owed
  explicit CpgModule-provenance rule (carried from the ast adapter / P3 review) is unchanged by
  this unit — no new schema §9 extension needed or made.
- No protected path edited: `tests/`, `gate_registry.yaml`, `fixtures/`, and schema invariants
  are all untouched. Schema conformance holds (part of the 46-pass sweep).

## [orchestrator] builder rc=0 @ 2026-07-03T07:44:47Z
 serves every Joern frontend — writing Ruby-specific branches would violate that design. The only shared dependency, the **language-threading fix** (`__init__(*, language=...)` + `CpgModule` emits `self.language` instead of hardcoded `"python"`), was already present as an uncommitted working-tree change carried by the whole `lang_adapters` track. So **lang.ruby's net new code is zero lines** — and that's the honest, correct outcome, not a shortcut.

**What I verified over the real capture.** The shared normalizer, over the committed `rubysrc2cpg` gold:
- `vulnerable/handler.rb` → walk reaches `RESOLVES_TO → __core.Kernel.system` → **FIRES**.
- `patched/handler.rb` → resolves `__core.Kernel.puts`, short-name `system ∉ tokens` → **SILENT**.
- `require 'json'` → CpgModule tagged `language='ruby'`.

**Falsification (RED→GREEN), because a green I didn't falsify is untrustworthy (CLAUDE.md §10).** In-place edit → run → revert (not `git checkout`, which would have discarded the shared fix):
- Reverted the tag to `"python"` → `test_ruby_adapter_tags_language` went RED (`got ['python']`).
- Dropped `RESOLVES_TO` → vuln + discrimination tests went RED (`vuln=False patched=False`).
- Restored; confirmed diff-vs-HEAD shows **only** the shared language-threading change, no sabotage residue.

**Final observed gate output** (the orchestrator re-runs `G-ADAPTER-POLARITY-RUBY` itself to decide pass/fail):
```
tests/test_ruby_adapter_polarity.py ... 4 passed in 0.02s
```
Regression sweep across all 10 adapter-polarity gates + schema conformance: **46 passed** — the shared adapter still serves every language.

**Protected paths untouched:** `tests/`, `gate_registry.yaml`, `fixtures/`, schema invariants — read only. No schema §9 extension needed. Build log written to `BUILD_STATE/units/lang.ruby.md`.

The collection errors you'd see in a broad `-m "not neo4j"` run are from *other* fleet units (route_*, verdict_*, xsvc_*) that are legitimately RED-until-built — not caused by this unit.


## [orchestrator] objective gate G-ADAPTER-POLARITY-RUBY pass=True (debug loops=0) @ 2026-07-03T07:44:47Z
....                                                                     [100%]
4 passed in 0.01s


---

## [reviewer] Independent cross-agent review (Doc 22 §2) — 2026-07-03

Reviewer ≠ builder. Verified from spec (Doc 21 §1 / INTERFACES I3) + gate G-ADAPTER-POLARITY-RUBY.

**1. Gate re-run — GREEN (4/4), observed this session:**
```
$ .venv/bin/python -m pytest tests/test_ruby_adapter_polarity.py -v
tests/test_ruby_adapter_polarity.py::test_ruby_vulnerable_fires_through_adapter PASSED
tests/test_ruby_adapter_polarity.py::test_ruby_patched_stays_silent_through_adapter PASSED
tests/test_ruby_adapter_polarity.py::test_ruby_both_polarities_required PASSED
tests/test_ruby_adapter_polarity.py::test_ruby_adapter_tags_language PASSED
4 passed in 0.02s
```

**2. Falsification (RED→GREEN) — I independently re-falsified BOTH axes:**
- LANGUAGE axis: reverted CpgModule tag to hardcoded `"python"` in joern_adapter.py →
  `test_ruby_adapter_tags_language` RED (`got ['python'] ... not language-aware yet`)
  → 1 failed, 3 passed. In-place restore → 4 passed.
- KNOWN-SAFE axis: temporarily rewrote the *patched* fixture's resolved callee
  `Kernel.puts`→`Kernel.system` → `test_ruby_patched_stays_silent` + `both_polarities_required`
  RED (`discrimination lost: vuln=True patched=True`) → 2 failed, 2 passed.
  `git checkout -- fixtures/ruby_gold/patched.graphson.json` → clean → 4 passed.
  This proves the negative (known-safe) assertion is load-bearing, not vacuous.

**3. Interface + schema conformance:** I3 canonical subset honored (cpg_type preserved,
RESOLVES_TO provenance per Doc 2 §2.5). `test_schema_conformance.py` + all 10 adapter gates →
**46 passed**. Gate is registered in gate_registry.yaml (not `(new)`), covers INV-REACH-POS/NEG.

**4. Cheat check — none found.** `git diff HEAD` touches only BUILD_STATE bookkeeping +
the shared 19-line language-threading fix in collectors/joern_adapter.py. tests/, fixtures/,
gate_registry.yaml, schema = untouched (git status --porcelain clean). No SABOTAGE/FALSIFY
residue. Net-zero-new-code is the correct I3 outcome (one shared normalizer per Joern frontend),
and the gate is genuinely falsifiable over the real rubysrc2cpg capture — it certifies code.

**DECISION: ACCEPT.**
