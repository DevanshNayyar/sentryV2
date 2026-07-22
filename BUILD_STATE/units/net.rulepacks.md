# net.rulepacks — build record

## [builder] BUILD LOG @ 2026-07-03 (net.rulepacks)

**Task:** `collectors/opengrep_rulepacks.py::rules_for(language)` — per-language rule packs
behind the same emit path. The dispatch surface (Doc 21 L1/§4–5) in front of the breadth-net
emit path: `rules_for(lang)` says WHICH Opengrep/Semgrep rule pack to run for a language; every
match it produces flows back through the ONE `opengrep_core.collect` Observation emit path
(built by net.opengrep-core). "Behind the same emit path" is literal — per-language breadth in
front, one canonical normalize behind; no language gets its own shape or its own write.

### Files touched (CODE ONLY)
- **`collectors/opengrep_rulepacks.py`** (new) — the only file authored. `git status --porcelain
  collectors/opengrep_rulepacks.py tests/ gate_registry.yaml schema/ fixtures/` shows exactly one
  line: `?? collectors/opengrep_rulepacks.py`. No edits to `tests/`, `fixtures/`,
  `gate_registry.yaml`, or `schema/`. **No schema §9 extension needed** — this module records no
  fact and writes no node (it is pure selection, the Wall-legal dispatch action, Doc 21 §4/§10),
  so it correctly does NOT go through `framework.py`; the facts it leads to are emitted, one and
  all, by `opengrep_core`, which does.

### What it does
- `rules_for(language)` → an **immutable tuple** of Opengrep/Semgrep config references (registry
  pack slugs like `p/python`, plus the local `python-yaml-load` rule id the emit-path gold
  capture `fixtures/semgrep_gold/vuln.json` exercises — the tie back to the very Observation
  `opengrep_core` normalizes). Backed by `_RULE_PACKS`, a per-language registry keyed on
  canonical lowercase language names (python, javascript, typescript, java, go, ruby, php, c,
  cpp, csharp, kotlin). A registered language → non-empty pack; an **unregistered** language →
  `()` (the honest empty, degrade-visibly per Doc 21 §1 — never a fabricated pack).
- `_canonical()` does the deterministic strip/lowercase + alias fold (py→python, golang→go,
  c++→cpp, c#→csharp, …). Aliases only ever fold onto languages that ARE registered, so an
  unknown language can never acquire coverage through an alias (SILENT polarity preserved).
- `supported_languages()` — the sorted registered keys, for the L1 dispatch router.
- **No constant fallback, no fire-on-anything**: the discrimination is a real dict lookup, which
  is exactly the property the gate proves (a stub returning the same pack for every language
  lights COBOL up and fails SILENT; a stub returning nothing fails FIRE).

### Both-polarity fixture (§1.4)
For this registry unit the polarity axis is language registration (no JSON capture needed — the
fixture is the language-name pair the gate carries):
- **FIRE — `rules_for("python")`** → `('p/python','p/flask','p/django','python-yaml-load')`
  (non-empty; Python is registered).
- **SILENT — `rules_for("cobol")`** → `()` (COBOL has no registered pack).

Observed this session:
```
rules_for("python") = ('p/python', 'p/flask', 'p/django', 'python-yaml-load')
rules_for("cobol")  = ()
```

### Gate output — G-NET-RULEPACKS (`.venv/bin/python -m pytest`, no DB)
```
============================= test session starts ==============================
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0 -- /Users/krishkuchroo/Documents/sentryV2/.venv/bin/python
cachedir: .pytest_cache
rootdir: /Users/krishkuchroo/Documents/sentryV2
configfile: pytest.ini
plugins: anyio-4.14.1
collecting ... collected 3 items

tests/test_net_rulepacks.py::test_rulepack_present_for_supported_language PASSED [ 33%]
tests/test_net_rulepacks.py::test_rulepack_absent_for_unregistered_language PASSED [ 66%]
tests/test_net_rulepacks.py::test_rulepacks_both_polarities_required PASSED [100%]

============================== 3 passed in 0.01s ===============================
```

### Self-falsification (CLAUDE.md §10 — the gate must be able to go RED on a defect)
Sabotaged `rules_for` to return a constant fallback pack `("p/default",)` for unregistered
languages (the fire-on-anything defect). The gate went RED on the SILENT polarity, proving it
certifies the discrimination and is not a false green:
```
    def test_rulepacks_both_polarities_required():
        py = bool(opengrep_rulepacks.rules_for("python"))
        unknown = bool(opengrep_rulepacks.rules_for("cobol"))
>       assert py and not unknown, f"discrimination lost: python={py} cobol={unknown}"
E       AssertionError: discrimination lost: python=True cobol=True
...
FAILED tests/test_net_rulepacks.py::test_rulepack_absent_for_unregistered_language
FAILED tests/test_net_rulepacks.py::test_rulepacks_both_polarities_required
========================= 2 failed, 1 passed in 0.02s ==========================
```
Reverted the sabotage; re-ran G-NET-RULEPACKS → **3 passed** (GREEN restored, shown above).

### Wall / schema conformance notes
- No `Finding`, no `Observation`, no node of any kind is written by this module — it is selection
  only (Doc 21 §4/§10). The Wall is intact: it never decides a verdict.
- Depends on `net.opengrep-core` (the emit path it feeds); that unit's collector is present.
- Not claiming success — the orchestrator runs G-NET-RULEPACKS itself; the pasted output above is
  what I observed this session.

## [orchestrator] builder rc=0 @ 2026-07-03T16:17:49Z
Build of unit **net.rulepacks** is done. Summary of what I did, ran, and observed:

**File authored (CODE ONLY):** `collectors/opengrep_rulepacks.py` — the only file. `git status` confirms one untracked line; `tests/`, `gate_registry.yaml`, `schema/`, and `fixtures/` are untouched.

**What it is:** `rules_for(language)` returns an immutable tuple of Opengrep/Semgrep config references for a registered language, or `()` for an unregistered one. It's the dispatch surface (Doc 21 L1/§4) in front of the breadth net — the matches these packs produce all flow back through the single `opengrep_core.collect` Observation emit path (net.opengrep-core). "Behind the same emit path" is literal.

**The Wall:** the module records no fact and writes no node — pure selection (the one Wall-legal dispatch action). It correctly does **not** go through `framework.py`; no schema §9 extension is needed. It decides no verdict.

**Both polarities:** FIRE `rules_for("python")` → `('p/python','p/flask','p/django','python-yaml-load')`; SILENT `rules_for("cobol")` → `()`. A real dict lookup, not a fire-on-anything constant.

**Gate — G-NET-RULEPACKS (`.venv/bin/python -m pytest`, no DB):** `3 passed`.

**Self-falsification (§10):** sabotaged `rules_for` to return a constant fallback for unknown languages → gate went **RED** on the SILENT polarity (`discrimination lost: python=True cobol=True`), proving the gate certifies the discrimination. Reverted → **3 passed** restored.

The build log with pasted gate output is appended to `BUILD_STATE/units/net.rulepacks.md`. I'm not claiming pass — the orchestrator runs G-NET-RULEPACKS itself to decide; the output above is what I observed this session.


## [orchestrator] objective gate G-NET-RULEPACKS pass=True (debug loops=0) @ 2026-07-03T16:17:50Z
...                                                                      [100%]
3 passed in 0.01s

## [reviewer] INDEPENDENT REVIEW @ 2026-07-03 (net.rulepacks) — ACCEPT

Cross-agent review (Doc 22 §2, ≠ builder). Verified against the spec (Doc 21 §4/§5 dispatch
surface, §1 degrade-visibly) + INTERFACES.md (I2/I6) + gate G-NET-RULEPACKS. Did NOT edit the
unit's code (my falsification edits were made and reverted in place).

**1. Gate re-run — GREEN (`.venv/bin/python -m pytest`, no DB):**
```
tests/test_net_rulepacks.py::test_rulepack_present_for_supported_language PASSED [ 33%]
tests/test_net_rulepacks.py::test_rulepack_absent_for_unregistered_language PASSED [ 66%]
tests/test_net_rulepacks.py::test_rulepacks_both_polarities_required PASSED [100%]
============================== 3 passed in 0.01s ===============================
```

**2. Falsification (Doc 12 — a green gate counts only because it can go red).** I independently
sabotaged the **known-safe / SILENT** path: changed the `rules_for` fallback from `()` to
`("p/default",)` (the fire-on-anything defect, so an unregistered language acquires a pack). Gate
went **RED** on the SILENT polarity:
```
tests/test_net_rulepacks.py::test_rulepack_absent_for_unregistered_language FAILED [ 66%]
E       AssertionError: an unregistered language must have no pack
E       assert not ('p/default',)
tests/test_net_rulepacks.py::test_rulepacks_both_polarities_required FAILED [100%]
E       AssertionError: discrimination lost: python=True cobol=True
========================= 2 failed, 1 passed in 0.02s ==========================
```
Restored the `()` fallback; re-ran → **3 passed** (GREEN). `grep` confirms no residual
`SABOTAGE`/`p/default` marker; working tree is back to the builder's shape. The gate provably
certifies the discrimination — it is not a false green.

**3. Interface-contract + schema conformance.**
- **I6** — unit maps to exactly one gate (G-NET-RULEPACKS), lands with a both-polarity fixture
  (FIRE `rules_for("python")` → non-empty; SILENT `rules_for("cobol")` → `()`). Gate is immutable
  to the builder: `git diff HEAD -- tests/test_net_rulepacks.py` is empty (unchanged since the
  committed RED-until-built gate `3cc2652`).
- **I2 / Wall (§0)** — the module writes NO node, NO edge, NO `Finding`; it is pure dispatch
  *selection* (the one Wall-legal action, Doc 21 §4). It correctly does **not** subclass
  `framework.py::Collector` and needs no schema §9 extension — there is nothing to normalize and
  nothing non-conformant is emitted. The facts it leads to are emitted solely by `opengrep_core`
  (net.opengrep-core, the framework-backed emit path it feeds). Degrade-visibly (§1) holds:
  unregistered / empty / `None` inputs all return the honest `()`, never a fabricated pack.

**4. Cheat check (CLAUDE.md §1.5) — no weakening found.**
- Gate test, `gate_registry.yaml`, `schema/`, `fixtures/` all untouched (`git status` shows only
  `?? collectors/opengrep_rulepacks.py`).
- SILENT fixture is genuine: `cobol` is neither a registry key nor an alias (`_canonical("cobol")`
  = `"cobol"` → `()`); aliases fold only onto registered languages, so an unknown language cannot
  acquire coverage. Discrimination is a real dict lookup with an honest empty default, not a
  constant. A stub returning one pack for everything fails SILENT; a stub returning nothing fails
  FIRE — exactly what the RED falsification demonstrated.

**DECISION: ACCEPT** — gate GREEN, falsified RED→GREEN, interface/schema conformant, no cheat.

