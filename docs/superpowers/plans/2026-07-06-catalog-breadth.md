# Catalog-Breadth (Multi-Language Detection Knowledge) Implementation Plan

> **For agentic workers:** This is a **fleet-executed** track (`harness/orchestrate.py`), NOT
> a subagent-driven or inline plan. Each numbered unit below becomes a `BUILD_STATE/BACKLOG.yaml`
> entry the fleet builds: BUILDER (headless) → protected-path guard → its own registered gate →
> independent REVIEWER (re-runs the falsification) → **human `approve`**. Steps use checkbox
> (`- [ ]`) syntax for tracking. The RED-first gates + fixtures for every unit are authored by a
> **human first** (CLAUDE.md §2 — they touch `tests/`, `fixtures/`, `gate_registry.yaml`); the
> fleet builder only adds **data** under `dispatch/catalog_data/`.

**Goal:** Give the 8 wired Joern language adapters beyond Python/Java real detection knowledge — sink/taint catalog entries — so `sentry scan` produces findings for them, reusing the exact engine already proven for Python + Java with zero new verdicts and zero schema changes.

**Architecture:** The catalogs (`dispatch/sink_catalog.py`, `dispatch/taint_catalog.py`) and the two verdicts that consume them (`reachable_dangerous_sink`, `reachable_tainted_sink`) are already 100% language-agnostic (blueprint §1.1/§1.2 — verified `file:line`). Breadth is therefore a **data-volume** problem: split the catalog *data* into per-language files under a new `dispatch/catalog_data/` package (machinery unchanged), then add one fleet unit per (language × detection-axis) that adds that language's FQN entries and is proven by a tiny captured-CPG both-polarity gate cloned from `G-TAINT-BREADTH-E2E`. One optional, human-reviewed engine change threads a `language` scope field to kill cross-language FQN-collision false positives.

**Tech Stack:** Python 3.14, Joern (`joern-parse`/`joern-export --repr=all --format=graphson`, found via `$JOERN_HOME`/`~/joern/joern-cli`), pytest (no DB — gates run `-m "not neo4j"`), the fleet orchestrator (`claude -p` headless builder/reviewer sessions).

## Global Constraints

- **The Wall (CLAUDE.md §0):** catalogs stay inert data + arg-predicate; they decide nothing about reachability. Only entry *quantity* changes. No unit may edit `dispatch/driver.py`, `verdict/*.py`, or `verdict/registry.py` — if a unit seems to need that, STOP: the class does not fit the existing engine and needs a human design decision (blueprint §5).
- **Schema is frozen for this whole track (CLAUDE.md §2):** zero new node/edge/property in `schema/schema.json`. The param-source gap that WOULD need a §9 extension is explicitly **out of scope** — it is a separate plan (blueprint §6 risk 1 / §7 Phase 5).
- **Builders may not touch protected paths** (`orchestrate.py:54` `PROTECTED = gate_registry.yaml, tests/, fixtures/, schema/schema.json`). A unit's `may_edit` is scoped to `dispatch/catalog_data/` only. A builder that writes outside it escalates `needs-human`.
- **Every unit is proven with BOTH polarities** (CLAUDE.md §1.4): a known-bad fixture that FIRES + a known-safe fixture that stays SILENT, and the gate must go RED on a defect (falsification: swap the unit's `dangerous_arg`, or delete its catalog entry).
- **Gate registration is a human §2 act** (`orchestrate.py:106-119` reads the registry at HEAD, never the working tree). Batch registration per language.
- **Frontend-id strings are fixed** by `dispatch/driver.py:137-148` `_JOERN_FRONTEND_ID`: python→`pythonsrc`, javascript/typescript→`jssrc`, java→`javasrc`, go→`gosrc`, c/cpp→`c`, csharp→`csharpsrc`, kotlin→`kotlin`, ruby→`rubysrc`.
- **`php`/`rust` are excluded** — `BUILD_STATE/BACKLOG.yaml:62-63` frontends are blocked upstream; no catalog unit can run against a frontend that emits nothing.
- **Each `dangerous_arg` / catalog key is verified against a real capture, per entry** (`dispatch/taint_catalog.py:29`), never assumed from the Java proof — this is the per-entry spike that makes each unit a real gated deliverable.

---

## File Structure

**New (created by this track):**
- `dispatch/catalog_data/__init__.py` — aggregates per-language dicts into the `SINKS`/`SOURCES` the two catalog modules import. Pure data assembly, no logic, no framework/verdict imports.
- `dispatch/catalog_data/<lang>_sinks.py` — sink-catalog entries (`SinkSpec`) for one language.
- `dispatch/catalog_data/<lang>_taint.py` — taint `SOURCES` + `SINKS` (`TaintSinkSpec`) for one language.
- `fixtures/<lang>_<axis>_gold/{<class>_vulnerable,<class>_safe}/` — tiny standalone source pairs.
- `fixtures/<lang>_<axis>_gold/capture.sh` — clone of `fixtures/java_tier2_gold/capture.sh`, one `--language` string changed.
- `tests/test_catalog_<lang>_<axis>_e2e.py` — fail-closed both-polarity gate, cloned from `tests/test_taint_breadth_e2e.py`.

**Modified (behavior-preserving where noted):**
- `dispatch/sink_catalog.py` — replace the inline `SINKS` dict with `from dispatch.catalog_data import SINKS` (Task 0.1; no behavior change). Add optional `language` field to `SinkSpec` (Task 0.2).
- `dispatch/taint_catalog.py` — same move for `SOURCES`/`SINKS` (Task 0.1). Add optional `language` to `TaintSinkSpec` (Task 0.2).
- `dispatch/driver.py` — thread `language` into the call_record dicts (Task 0.2 only). **No other unit touches this file.**
- `BUILD_STATE/BACKLOG.yaml` — new `catalog_breadth` track (human).
- `harness/orchestrate.py` — add `CATALOG_BREADTH_ADDENDUM` + a `compose()` branch (human, one-time).
- `gate_registry.yaml` — one `G-CATALOG-*` entry per unit (human, batched per language).

**Reused UNCHANGED (do not fork):**
- `fixtures/docling_cpg/prune_graphson.py` — already generic (`fixtures/docling_cpg/prune_graphson.py:16-49` prunes off the adapter's own label sets). Every `capture.sh` points its `PRUNE` at this one file.
- `dispatch/driver.py:884` `findings_for_captured_cpg(graphson_path, sbom=None)` — the whole verdict pipeline over a committed export, no DB, no Joern at gate-time. Every gate calls it.
- `verdict/reachable_tainted_sink.py`, `verdict/reachable_dangerous_sink.py`, `verdict/registry.py` — language-blind (blueprint §1.2); zero changes.

---

## Execution model (how the fleet runs this track)

For every catalog unit, the work splits across two actors:

1. **Human (gate-author, CLAUDE.md §2), BEFORE the fleet runs the unit:**
   - write the tiny `{class}_vulnerable/` + `{class}_safe/` source pair,
   - run `capture.sh` on a Joern host to produce + commit the pruned `*.graphson.json`,
   - write the fail-closed `tests/test_catalog_<lang>_<axis>_e2e.py`,
   - register the `G-CATALOG-*` gate in `gate_registry.yaml`,
   - confirm the gate is **RED for the right reason** (no catalog entry yet → the vulnerable export does not FIRE), and the SAFE export already stays SILENT.
2. **Fleet builder (headless), `may_edit: [dispatch/catalog_data/]`:** add ONLY the language's catalog entries under `dispatch/catalog_data/` until the gate goes GREEN.
3. **Fleet reviewer (fresh session, ≠ builder):** re-run the unit's stated falsification (delete the entry → vulnerable RED; swap `dangerous_arg` → that class RED) before ACCEPT.
4. **Human:** `approve` (batched per phase/language). The fleet NEVER self-approves (CLAUDE.md §10).

This is exactly the control-plane cadence: fleet builds the phase to green in one autonomous run, human batch-approves once (CLAUDE.md §10).

---

# Phase 0 — Foundation (human-gated, done once)

## Task 0.1: Split catalog data into `dispatch/catalog_data/` (behavior-preserving)

**Files:**
- Create: `dispatch/catalog_data/__init__.py`, `dispatch/catalog_data/python_sinks.py`, `dispatch/catalog_data/java_sinks.py`, `dispatch/catalog_data/java_taint.py`
- Modify: `dispatch/sink_catalog.py:190-209` (replace inline `SINKS`), `dispatch/taint_catalog.py:22-43` (replace inline `SOURCES`/`SINKS`)
- Test: `tests/test_catalog_data_split.py` (NEW gate `G-CATALOG-DATA-SPLIT`)

**Interfaces:**
- Produces: `dispatch.catalog_data.SINKS: dict[str, SinkSpec]`, `dispatch.catalog_data.TAINT_SINKS: dict[str, TaintSinkSpec]`, `dispatch.catalog_data.TAINT_SOURCES: frozenset[str]` — the aggregated dicts the two catalog modules import. The `SinkSpec`/`TaintSinkSpec` dataclasses stay defined in `sink_catalog.py`/`taint_catalog.py` and are imported by the data files (data depends on the spec type, never the reverse).

- [ ] **Step 1: Write the failing gate** — assert the aggregated dicts equal the pre-split entries exactly (a behavior-preserving move must not add, drop, or alter a single key/predicate).

```python
# tests/test_catalog_data_split.py
"""G-CATALOG-DATA-SPLIT — the per-language data split is behavior-preserving.
The aggregated catalog_data dicts must contain EXACTLY the entries that were inline
before the split (same keys; same predicate objects), so no scan verdict changes."""
from dispatch import sink_catalog, taint_catalog

# The exact key sets that existed inline before the split (sink_catalog.py:190-209,
# taint_catalog.py:22-43 at HEAD before this task).
_PRE_SINK_KEYS = {
    "yaml.load", "javax.crypto.Cipher.getInstance",
    "java.security.MessageDigest.getInstance", "javax.xml.bind.Unmarshaller.unmarshal",
    "javax.xml.parsers.SAXParser.parse", "javax.xml.parsers.SAXParserFactory.newSAXParser",
    "javax.xml.parsers.DocumentBuilder.parse",
    "com.fasterxml.jackson.databind.ObjectMapper.readValue",
}
_PRE_TAINT_SOURCES = {"java.util.Map.get", "javax.servlet.http.HttpServletRequest.getParameter"}
_PRE_TAINT_SINK_KEYS = {
    "org.springframework.jdbc.core.JdbcTemplate.query", "java.lang.Runtime.exec",
    "java.nio.file.Paths.get", "javax.servlet.http.HttpServletResponse.sendRedirect",
    "java.io.PrintWriter.write", "javax.naming.directory.DirContext.search",
}

def test_sink_keys_unchanged():
    assert set(sink_catalog.SINKS) == _PRE_SINK_KEYS

def test_taint_sources_unchanged():
    assert set(taint_catalog.SOURCES) == _PRE_TAINT_SOURCES

def test_taint_sink_keys_unchanged():
    assert set(taint_catalog.SINKS) == _PRE_TAINT_SINK_KEYS
```

- [ ] **Step 2: Run it — passes today (entries are inline), so it protects the refactor.** This gate is a *ratchet*, not RED-first: it is GREEN before AND after; its job is to fail if the move loses an entry.

Run: `.venv/bin/python -m pytest tests/test_catalog_data_split.py -q`
Expected: `3 passed`

- [ ] **Step 3: Create the data files** — move the entries verbatim (no predicate rewrites; import the predicate helpers from their current module so behavior is byte-identical).

```python
# dispatch/catalog_data/java_sinks.py  — Java Tier-1 sink entries, moved verbatim.
from dispatch.sink_catalog import SinkSpec, _cipher_is_safe, _message_digest_is_safe, \
    _xxe_is_safe, _deser_is_safe

SINKS = {
    "javax.crypto.Cipher.getInstance": SinkSpec(
        fqn="javax.crypto.Cipher.getInstance", is_safe=_cipher_is_safe),
    "java.security.MessageDigest.getInstance": SinkSpec(
        fqn="java.security.MessageDigest.getInstance", is_safe=_message_digest_is_safe),
    "javax.xml.bind.Unmarshaller.unmarshal": SinkSpec(
        fqn="javax.xml.bind.Unmarshaller.unmarshal", is_safe=_xxe_is_safe),
    "javax.xml.parsers.SAXParser.parse": SinkSpec(
        fqn="javax.xml.parsers.SAXParser.parse", is_safe=_xxe_is_safe),
    "javax.xml.parsers.SAXParserFactory.newSAXParser": SinkSpec(
        fqn="javax.xml.parsers.SAXParserFactory.newSAXParser", is_safe=_xxe_is_safe),
    "javax.xml.parsers.DocumentBuilder.parse": SinkSpec(
        fqn="javax.xml.parsers.DocumentBuilder.parse", is_safe=_xxe_is_safe),
    "com.fasterxml.jackson.databind.ObjectMapper.readValue": SinkSpec(
        fqn="com.fasterxml.jackson.databind.ObjectMapper.readValue", is_safe=_deser_is_safe),
}
```

```python
# dispatch/catalog_data/python_sinks.py  — the yaml.load north-star, moved verbatim.
from dispatch.sink_catalog import SinkSpec, _yaml_load_is_safe

SINKS = {"yaml.load": SinkSpec(fqn="yaml.load", is_safe=_yaml_load_is_safe)}
```

```python
# dispatch/catalog_data/java_taint.py  — Java Tier-2 taint, moved verbatim (taint_catalog.py:22-43).
from dispatch.taint_catalog import TaintSinkSpec

SOURCES = frozenset({
    "java.util.Map.get", "javax.servlet.http.HttpServletRequest.getParameter",
})
SINKS = {
    "org.springframework.jdbc.core.JdbcTemplate.query": TaintSinkSpec(dangerous_arg=1),
    "java.lang.Runtime.exec": TaintSinkSpec(dangerous_arg=1),
    "java.nio.file.Paths.get": TaintSinkSpec(dangerous_arg=1),
    "javax.servlet.http.HttpServletResponse.sendRedirect": TaintSinkSpec(dangerous_arg=1),
    "java.io.PrintWriter.write": TaintSinkSpec(dangerous_arg=1),
    "javax.naming.directory.DirContext.search": TaintSinkSpec(dangerous_arg=2),
}
```

```python
# dispatch/catalog_data/__init__.py  — aggregate. Each new-language file is one added line here.
from dispatch.catalog_data import python_sinks, java_sinks, java_taint

SINKS = {**python_sinks.SINKS, **java_sinks.SINKS}
TAINT_SOURCES = frozenset(java_taint.SOURCES)
TAINT_SINKS = {**java_taint.SINKS}
```

- [ ] **Step 4: Rewire the two catalog modules to import the aggregate** (delete the inline dicts).

```python
# dispatch/sink_catalog.py — replace the inline SINKS dict (lines ~190-209) with:
from dispatch.catalog_data import SINKS   # noqa: F401  (aggregated per-language data)
```
```python
# dispatch/taint_catalog.py — replace the inline SOURCES/SINKS (lines ~22-43) with:
from dispatch.catalog_data import TAINT_SOURCES as SOURCES, TAINT_SINKS as SINKS  # noqa: F401
```
> Import placement: the data files import `SinkSpec`/`TaintSinkSpec`/predicate helpers *from* the catalog modules, and the catalog modules import the aggregated dicts *from* `catalog_data`. Put the `from dispatch.catalog_data import ...` line at the **bottom** of each catalog module (after the spec dataclass + predicate `def`s) to avoid a circular-import error at module load.

- [ ] **Step 5: Run the split gate AND the full no-db suite** — the ratchet passes, nothing regresses.

Run: `find . -name __pycache__ -type d -exec rm -rf {} + ; .venv/bin/python -m pytest tests/ -m "not neo4j" -q`
Expected: `308 passed, 2 skipped, ...` (the prior **305** + the 3 new split assertions), 0 failures.

- [ ] **Step 6: Register `G-CATALOG-DATA-SPLIT` (human §2) and commit.**

```yaml
# gate_registry.yaml — new entry
  - id: G-CATALOG-DATA-SPLIT
    selector: 'tests/test_catalog_data_split.py'
    runs_without_db: true
    covers: []
    asserts: >
      The per-language catalog-data split (dispatch/catalog_data/) is behavior-preserving:
      the aggregated SINKS/SOURCES equal the exact pre-split key sets. Falsify: drop a key
      from any *_sinks.py/*_taint.py -> the corresponding assertion goes RED.
    pass_when: "pytest exit 0"
```
```bash
git add dispatch/catalog_data/ dispatch/sink_catalog.py dispatch/taint_catalog.py \
        tests/test_catalog_data_split.py gate_registry.yaml
git commit -m "catalog.data-split: per-language catalog_data package; gate G-CATALOG-DATA-SPLIT (behavior-preserving)"
```

## Task 0.2: Optional `language` scope field (kills cross-language FQN collisions)

> **Sequencing note (honest):** this is the one non-mechanical engine change (blueprint §7 Phase 0). It is **backward-compatible** — an entry with `language=None` matches every language exactly as today — so the breadth phases below do NOT depend on it and CAN ship first. Recommendation: do Task 0.1, then **Phase 1's narrow proof**, and only then decide whether 0.2 is worth it (it is pure belt-and-suspenders: most FQNs are fully-rooted per-language and never collide; the real collision risk is bare dotted symbols like Python `yaml.load`). Keep it here because the blueprint sequences it, but treat it as *deferrable*.

**Files:** Modify `dispatch/sink_catalog.py` (`SinkSpec`), `dispatch/taint_catalog.py` (`TaintSinkSpec`), `dispatch/driver.py:530-574` + `:655-669` (thread `language` into call_records). Test: `tests/test_catalog_language_scope.py` (gate `G-CATALOG-LANG-SCOPE`).

- [ ] **Step 1: SPIKE — determine how a `CpgCall` maps to its `CpgModule.language` in the correlated graph.** `language` is stamped only onto `CpgModule` (`collectors/joern_adapter.py:341-343`), never onto `CpgCall`, and it must NOT be persisted onto `CpgCall` (that would be a schema change — §2). So the driver must derive per-call language from graph structure at read time. Write a throwaday probe over a committed multi-fixture graph (or two single-language fixtures) that prints, for each `CpgCall` uid, the `language` of the module it belongs to, and record which edge/containment path connects them (`CpgModule`→`CpgFile`→`CpgMethod`→`CpgCall`, or via the file path prefix). **Do not implement Step 2 until this path is confirmed** — writing a `_module_language_by_call` that assumes an edge that isn't there is the fabrication this spike prevents.

- [ ] **Step 2: Add the optional field** (default `None` = match any language — backward-compatible):

```python
# sink_catalog.py SinkSpec: add
    language: str | None = None
# taint_catalog.py TaintSinkSpec: add
    language: str | None = None
```

- [ ] **Step 3: Thread `language` into the call_records** using the spike's confirmed mapping — add `"language": lang_by_call.get(uid)` to each dict built in `_sink_records` (`driver.py:551-573`) and `_taint_call_records` (`driver.py:666-668`). Filter in `_spec_for`/`sink_spec`: when a matched spec has `language is not None`, it only matches a record whose `language` equals it. Records with `language=None` (single-language captured-CPG gates) keep matching every entry — so **no existing gate changes**.

- [ ] **Step 4: Write the collision gate** — two identical bare symbols, different `language`, opposite expected polarity, proving the scope discriminates (not just plumbs through). Fixture: a `pysrc` capture calling `danger.run(tainted)` and a `gosrc` capture calling the same bare `danger.run(constant)`; catalog has `danger.run` as a Python taint sink only. Expected: Python FIRES, Go SILENT. Falsify: remove the `language="python"` scope → the Go export wrongly FIRES.

- [ ] **Step 5: Run, register `G-CATALOG-LANG-SCOPE` (human §2), commit.** Human approval checkpoint: review this like a Tier-2 taint unit, not a catalog port (blueprint §7 Phase 0).

## Task 0.3: Register the `catalog_breadth` fleet track + role addendum (human)

- [ ] **Step 1: Add the `CATALOG_BREADTH_ADDENDUM`** to `harness/orchestrate.py` (mirror `CONTROL_PLANE_ADDENDUM:147-161`) and a `compose()` branch (mirror `:168-169`):

```python
# harness/orchestrate.py
CATALOG_BREADTH_ADDENDUM = """

--- CATALOG-BREADTH TRACK (detection-knowledge breadth) — additional binding context ---
You are adding DATA (FQN strings + a small arg-predicate), not engine logic. Your ONLY
writable path is dispatch/catalog_data/. If your unit seems to require editing
dispatch/driver.py, verdict/*.py, or dispatch/{sink,taint}_catalog.py, STOP and escalate —
that means the class does not fit the existing engine and needs a human design decision.
The fixtures + gate for your unit already exist and are RED because the catalog entry is
missing; make the vulnerable export FIRE and keep the safe export SILENT by adding entries.
If the frontend does not resolve method_full_name from the tiny fixture (§5a), key your
entry on the call-site-regex callee (the bare written symbol), not a fabricated resolved
symbol. Cadence: build to green only. NEVER mark approved, NEVER self-approve, NEVER fake green.
"""
```
```python
    if unit["track"] == "control_plane":
        out += CONTROL_PLANE_ADDENDUM
    if unit["track"] == "catalog_breadth":
        out += CATALOG_BREADTH_ADDENDUM
```

- [ ] **Step 2: Add the `catalog_breadth` track to `BUILD_STATE/BACKLOG.yaml`** with the units from Phases 1–4 below (grid in the appendix). Each entry mirrors the existing shape (`BACKLOG.yaml:51`), e.g.:
```yaml
  catalog_breadth:
    - {id: catalog.python.cmdi, desc: "dispatch/catalog_data/python_taint.py: os.system/subprocess.call cmd-injection; gate over captured pysrc2cpg gold (tainted arg vs constant)", depends_on: [lang.python], gate: "G-CATALOG-PY-CMDI (new)", status: todo, may_edit: ["dispatch/catalog_data/"]}
```
`depends_on` points at the already-`approved` `lang.<language>` adapter unit — the adapter is the hard prerequisite (blueprint §1.5), modeled as a dependency edge.

- [ ] **Step 3: Commit the track scaffold (human).** No fleet run yet.

---

# Phase 1 — Narrow-first proof: `catalog.python.cmdi` (ONE language, ONE class)

This is CLAUDE.md §9 ("prove narrow first") applied to the track: prove the whole "reuse the Java machinery unchanged for a second language, live-gate included" thesis on the single cheapest, highest-signal unit before any breadth. **Do not proceed to Phase 2 until this is green AND human-approved.**

### The reusable per-unit recipe (this task is the fully-worked exemplar every later unit clones)

**Files:**
- Create: `fixtures/python_taint_gold/cmdi_vulnerable/app.py`, `fixtures/python_taint_gold/cmdi_safe/app.py`, `fixtures/python_taint_gold/capture.sh`
- Create: `tests/test_catalog_python_taint_e2e.py` (gate `G-CATALOG-PY-CMDI`, later extended to `-TAINT`)
- Build (fleet): `dispatch/catalog_data/python_taint.py`

**Interfaces:**
- Produces: `dispatch.catalog_data.python_taint.{SOURCES, SINKS}` merged into the aggregate in `catalog_data/__init__.py` (add two lines: `from . import python_taint` and merge `TAINT_SOURCES |= python_taint.SOURCES`, `TAINT_SINKS.update(python_taint.SINKS)`).
- Consumes: `driver.findings_for_captured_cpg(str(path))` → `[Finding]`; a cmdi hit is `f.finding_type == "reachable_tainted_sink"` (same verdict as Java — §1.2, no new verdict).

- [ ] **Step 1 (human): write the tiny both-polarity source pair.** Vulnerable = attacker-controlled value flows into the command; safe = a constant in the command slot (so the source never reaches the dangerous arg).

```python
# fixtures/python_taint_gold/cmdi_vulnerable/app.py
import os
def handler(request):
    cmd = request.args.get("cmd")     # SOURCE: attacker-controlled request parameter
    os.system(cmd)                    # SINK: os.system, command string is the dangerous arg
```
```python
# fixtures/python_taint_gold/cmdi_safe/app.py
import os
def handler(request):
    _ = request.args.get("cmd")       # source read but NOT used in the command
    os.system("/bin/true")            # constant in the dangerous arg -> must stay SILENT
```

- [ ] **Step 2 (human): clone `capture.sh`** from `fixtures/java_tier2_gold/capture.sh`, changing only the `--language` string to `pythonsrc` and the loop dirs:

```bash
# fixtures/python_taint_gold/capture.sh  (only the two marked lines differ from java_tier2_gold)
"$JP" $JVM "$src" --language pythonsrc --output "$cpg" >/dev/null   # <-- pythonsrc (driver.py:138)
...
for d in cmdi_vulnerable cmdi_safe; do capture "$d"; done           # <-- python fixture dirs
```
`PRUNE` still points at `../docling_cpg/prune_graphson.py` (unchanged, generic).

- [ ] **Step 3 (human): SPIKE the capture — confirm the exact catalog key + dangerous_arg.** Run `capture.sh`, then inspect the sink CALL node's `code` and `method_full_name` and its `ARGUMENT_INDEX` edges (per blueprint §4/§5a — `pythonsrc` calls are `DYNAMIC_DISPATCH`, so `method_full_name` is file-scope, not a symbol; matching will happen via the regex callee). Record: (a) the exact callee string the regex extracts for `os.system(...)` (expected `os.system`) and for `request.args.get(...)` (expected suffix `request.args.get` / `args.get`), and (b) the argument index the tainted value occupies at the sink (`os.system(cmd)` is a free-function call — confirm whether `cmd` is index 0 or 1; **do not assume Java's receiver-at-0 convention holds for a Python free function**). Write the findings into `BUILD_STATE/units/catalog.python.cmdi.md`.

- [ ] **Step 4 (human): write the fail-closed gate**, cloned from `tests/test_taint_breadth_e2e.py:35-50`:

```python
# tests/test_catalog_python_taint_e2e.py
from pathlib import Path
import pytest
from dispatch import driver

_FIX = Path(__file__).resolve().parents[1] / "fixtures" / "python_taint_gold"
_CASES = [("cmdi", "cmdi_vulnerable", "cmdi_safe")]   # extended in Phase 2
_IDS = [c[0] for c in _CASES]

def _fires(fixture: str) -> bool:
    gp = _FIX / f"{fixture}.graphson.json"
    if not gp.exists():
        pytest.fail(f"missing fixture {fixture}; run fixtures/python_taint_gold/capture.sh")
    findings = driver.findings_for_captured_cpg(str(gp), sbom=None)
    return any(f.finding_type == "reachable_tainted_sink" for f in findings)

@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_vulnerable_fires(label, vuln, safe):
    assert _fires(vuln) is True, f"{label}: vulnerable export did not FIRE"

@pytest.mark.parametrize("label,vuln,safe", _CASES, ids=_IDS)
def test_safe_silent(label, vuln, safe):
    assert _fires(safe) is False, f"{label}: safe export wrongly FIRED"
```

- [ ] **Step 5 (human): register `G-CATALOG-PY-CMDI` and confirm RED for the right reason.** Register the gate (mirror `G-TAINT-BREADTH-E2E:803-818`). Run it: `test_vulnerable_fires` must FAIL (no `python_taint.py` entry yet → no finding) while `test_safe_silent` PASSES (safe already silent). A RED that is red because the *fixture* is missing, or because the safe case fires, is the WRONG red — fix the fixture first.

```bash
find . -name __pycache__ -type d -exec rm -rf {} +
.venv/bin/python -m pytest tests/test_catalog_python_taint_e2e.py -q
# Expected: 1 failed (test_vulnerable_fires[cmdi]), 1 passed (test_safe_silent[cmdi])
```
Commit the RED gate + fixtures (human, §2).

- [ ] **Step 6 (FLEET builder): add the Python taint entry** — the only writable path is `dispatch/catalog_data/`.

```python
# dispatch/catalog_data/python_taint.py   (values in <> confirmed by the Step-3 spike)
from dispatch.taint_catalog import TaintSinkSpec

SOURCES = frozenset({"request.args.get"})            # <- exact callee per spike
SINKS = {"os.system": TaintSinkSpec(dangerous_arg=<N>)}   # <- index per spike
```
```python
# dispatch/catalog_data/__init__.py  — add python_taint to the aggregate
from dispatch.catalog_data import python_taint
TAINT_SOURCES = frozenset(java_taint.SOURCES) | python_taint.SOURCES
TAINT_SINKS = {**java_taint.SINKS, **python_taint.SINKS}
```

- [ ] **Step 7 (FLEET builder): run the gate GREEN.**

Run: `find . -name __pycache__ -type d -exec rm -rf {} + ; .venv/bin/python -m pytest tests/test_catalog_python_taint_e2e.py -q`
Expected: `2 passed` (vulnerable FIRES, safe SILENT).

- [ ] **Step 8 (FLEET reviewer): falsify.** Delete the `os.system` entry from `python_taint.py` → `test_vulnerable_fires[cmdi]` goes RED; restore it (via Edit, never `git checkout` — the file is untracked at review time, §5a). Confirm the safe export never fired. Only then ACCEPT. (Clear `__pycache__` before trusting any RED/GREEN — §5a stale-pyc trap.)

- [ ] **Step 9 (human): approve `catalog.python.cmdi`.** Update `BUILD_STATE/STATUS.yaml`, append `EVENTS.log`, register nothing new. **This is the thesis proof — stop and confirm before Phase 2.**

---

# Phase 2 — Breadth within Python (fleet-parallel, one batch approval)

Extend `_CASES` in `tests/test_catalog_python_taint_e2e.py` and add the Python entries. Each class is the Phase-1 recipe with different FQNs (per the appendix grid). Gate them as one `G-CATALOG-PY-TAINT` (multi-class-one-gate, mirroring `G-TAINT-BREADTH-E2E`) + a separate `G-CATALOG-PY-SINK` for the sink-catalog classes.

- [ ] **Task 2.1 `catalog.python.taint`** — add sqli (`sqlite3.Cursor.execute`), path-traversal (`open`), open-redirect (Flask `flask.redirect`), reflected-xss (Flask raw `Response`) fixtures + entries. Human authors 4 more fixture pairs + extends the gate + registers `G-CATALOG-PY-TAINT`; fleet adds entries; reviewer swaps one `dangerous_arg` to falsify.
- [ ] **Task 2.2 `catalog.python.sink`** — weak-crypto (`hashlib.md5` — port `_message_digest_is_safe`'s predicate SHAPE with Python's weak-token vocabulary), insecure-deser (`pickle.load`; `yaml.load` already covered). Gate `G-CATALOG-PY-SINK`; hit is `f.finding_type == "reachable_dangerous_sink"`. **XXE:** Python's `xml.etree`/`lxml` — include only if the spike confirms a clean sibling-flag predicate; else defer (blueprint §6 risk 2 — do NOT copy Java's `disallow-doctype-decl` flag vocabulary).
- [ ] **Human batch-approves** Phase 2 once green (CLAUDE.md §10 cadence).

---

# Phase 3 — JS/TS + Go (high impact, strong frontend resolution)

- [ ] **Task 3.1 `catalog.javascript.taint`** (`jssrc`) — cmdi `child_process.exec`, sqli `mysql2`/`pg` `.query`, path `fs.readFile`, open-redirect Express `res.redirect`, xss `res.send`. Source: Express `req.query`/`req.params`/`req.body`. Gate `G-CATALOG-JS-TAINT`.
- [ ] **Task 3.2 `catalog.javascript.sink`** — weak-crypto `crypto.createHash('md5')` (arg-literal predicate), insecure-deser `node-serialize`/`eval`. Gate `G-CATALOG-JS-SINK`.
- [ ] **Task 3.3 `catalog.typescript.reuse`** — TS uses the SAME `jssrc` frontend (`driver.py:140`) and the SAME Node stdlib FQNs. This unit **confirms reuse** (`typescript_taint.py` does `from dispatch.catalog_data import javascript_taint as _js; SOURCES, SINKS = _js.SOURCES, _js.SINKS`) + adds only genuinely TS-specific entries (blueprint §2 point 4). Gate `G-CATALOG-TS-REUSE` over a `jssrc` capture of a `.ts` fixture. Scope the unit `desc` to "confirm reuse, do not re-author."
- [ ] **Task 3.4 `catalog.go.taint`** (`gosrc`) — cmdi `os/exec.Command`, sqli `database/sql.(*DB).Query`, path `os.Open`, open-redirect `http.Redirect`, xss `http.ResponseWriter.Write`. Source: `(*http.Request).URL.Query().Get`/`FormValue`. Gate `G-CATALOG-GO-TAINT`. **XXE + insecure-deser are N/A for Go** (encoding/xml XXE-safe by default; gob/json type-safe) — flag N/A in the `desc`, do not force a unit (blueprint §3.1).
- [ ] **Task 3.5 `catalog.go.sink`** — weak-crypto `crypto/md5`, `crypto/des`. Gate `G-CATALOG-GO-SINK`.
- [ ] **Human batch-approves** Phase 3.

---

# Phase 4 — Ruby, C#, Kotlin, C/C++ (remaining wired languages, §3.2 order)

- [ ] **Task 4.1 `catalog.ruby.taint`** (`rubysrc`) — **SPIKE-FIRST** (blueprint §4: `rubysrc2cpg` `method_full_name` resolution from a tiny standalone file is unverified; the first Ruby unit's builder brief inspects the raw `method_full_name` and falls back to regex-callee if it degrades). cmdi `Kernel#system`/backticks, sqli `ActiveRecord`/`Sequel`, path `File.open`, open-redirect `redirect_to`. Source: Rails `params[...]`. Gate `G-CATALOG-RUBY-TAINT`.
- [ ] **Task 4.2 `catalog.ruby.sink`** — weak-crypto `Digest::MD5`, insecure-deser `Marshal.load`/`YAML.unsafe_load`, XXE `Nokogiri::XML` (`NOENT`/`NONET` flags — **re-derive the flag vocabulary; do not copy Java's**, blueprint §6 risk 2). Gate `G-CATALOG-RUBY-SINK`.
- [ ] **Task 4.3 `catalog.csharp.taint`** (`csharpsrc`) — sqli `SqlCommand.ExecuteReader`, cmdi `Process.Start`, path `File.ReadAllText`, open-redirect `Response.Redirect`. Source: ASP.NET `Request.Query`/`Request.Form`. Gate `G-CATALOG-CS-TAINT`.
- [ ] **Task 4.4 `catalog.csharp.sink`** — weak-crypto `MD5.Create`, XXE `XmlReaderSettings.DtdProcessing`, insecure-deser `BinaryFormatter.Deserialize`. Gate `G-CATALOG-CS-SINK`.
- [ ] **Task 4.5 `catalog.kotlin.reuse`** (`kotlin`) — Kotlin interoperates with the JDK; **confirm reuse** of `java_sinks`/`java_taint` (`from dispatch.catalog_data import java_taint as _j; ...`) + add Kotlin-only idioms (`ProcessBuilder`) only if the spike surfaces them. Gate `G-CATALOG-KT-REUSE` over a `kotlin` capture. Scope `desc` to "confirm reuse."
- [ ] **Task 4.6 `catalog.c.sink`** (`c`) — **SPIKE-FIRST** + **sink-catalog-ONLY** (skip taint/param-source entirely — no HTTP framework layer; blueprint §3.1/§3.2). Classic single-call arg-predicates: `system()` (constant vs non-constant arg), format-string (`printf` with a non-literal format arg), `strcpy`. Gate `G-CATALOG-C-SINK`; flag "sink-only, no taint fixture" in the `desc` so a reviewer doesn't expect one.
- [ ] **Task 4.7 `catalog.cpp.sink`** (`c` frontend) — **SPIKE-FIRST** + sink-only: `std::system`, C-string sinks. Gate `G-CATALOG-CPP-SINK`.
- [ ] **Human batch-approves** Phase 4.

---

# Terminal checkpoint (whole track)

- [ ] Re-run `harness/verify_repo.py`'s robustness loop against a real **polyglot** owner repo (`export SENTRY_ACCEPT_REPO=<path>; caffeinate -dimsu .venv/bin/python harness/verify_repo.py`) to get an honest read on how much real-world coverage the new catalogs bought — the same discipline that closed the Java Tier-2 gap (CLAUDE.md §10). Any ingestion failure is closed in-loop by a generalizing fix + inert both-polarity gate + postmortem, STOPPED for human review.
- [ ] Update `README.md` "Detection knowledge" section + CLAUDE.md §10 RESUME to state the real per-language coverage (replace "Python + Java only").

---

## Appendix — the (language × class) unit grid

| Unit | Frontend | Axis | Classes (FQN sink → dangerous_arg / arg-predicate) | Notes |
|---|---|---|---|---|
| catalog.python.cmdi | pythonsrc | taint | `os.system`, `subprocess.call` | Phase 1 narrow proof |
| catalog.python.taint | pythonsrc | taint | sqli `sqlite3.Cursor.execute`; path `open`; redirect `flask.redirect`; xss raw `Response` | source `request.args.get` |
| catalog.python.sink | pythonsrc | sink | weak-crypto `hashlib.md5`; deser `pickle.load` | XXE only if clean predicate |
| catalog.javascript.taint | jssrc | taint | cmdi `child_process.exec`; sqli `mysql2/pg .query`; path `fs.readFile`; redirect `res.redirect`; xss `res.send` | source `req.query/params/body` |
| catalog.javascript.sink | jssrc | sink | weak-crypto `crypto.createHash('md5')`; deser `node-serialize`/`eval` | |
| catalog.typescript.reuse | jssrc | both | reuse `javascript_*` | confirm-reuse only |
| catalog.go.taint | gosrc | taint | cmdi `os/exec.Command`; sqli `database/sql Query`; path `os.Open`; redirect `http.Redirect`; xss `ResponseWriter.Write` | XXE/deser **N/A** |
| catalog.go.sink | gosrc | sink | weak-crypto `crypto/md5`, `crypto/des` | |
| catalog.ruby.taint | rubysrc | taint | cmdi `Kernel#system`; sqli `ActiveRecord/Sequel`; path `File.open`; redirect `redirect_to` | **SPIKE-first** |
| catalog.ruby.sink | rubysrc | sink | weak-crypto `Digest::MD5`; deser `Marshal.load`; XXE `Nokogiri` | re-derive flags |
| catalog.csharp.taint | csharpsrc | taint | sqli `SqlCommand.ExecuteReader`; cmdi `Process.Start`; path `File.ReadAllText`; redirect `Response.Redirect` | |
| catalog.csharp.sink | csharpsrc | sink | weak-crypto `MD5.Create`; XXE `XmlReaderSettings.DtdProcessing`; deser `BinaryFormatter.Deserialize` | |
| catalog.kotlin.reuse | kotlin | both | reuse `java_*` | confirm-reuse only |
| catalog.c.sink | c | sink | `system()`, format-string, `strcpy` | **SPIKE-first, sink-only** |
| catalog.cpp.sink | c | sink | `std::system`, C-string sinks | **SPIKE-first, sink-only** |

Every FQN + `dangerous_arg` in this grid is a **candidate to be confirmed by the per-unit capture-inspect spike** (Phase-1 Step 3 / `taint_catalog.py:29`), never trusted from this table alone.

---

## Self-review (run against the blueprint spec)

**Spec coverage:** §1 (engine is generic) → Task 0.1/0.2 + the "reused unchanged" list. §2 (catalog_data split + language field) → Task 0.1/0.2. §3 (unit grid + ordering) → Phases 1–4 + appendix, in the §3.2 order. §4 (per-unit gate template + prune reuse) → the Phase-1 recipe (Steps 1–8) + "reused unchanged". §5 (harness: BACKLOG track + addendum, no orchestrate code change beyond addendum) → Task 0.3. §6 risks → param-source excluded (risk 1); flag-vocabulary re-derivation called out per language (risk 2); sanitizer/variadic/spike risks folded into the SPIKE-first tasks. §7 phases → Phases 0–4 + terminal. **Gap check: none — Phase 5 (param-source) is deliberately out of scope as a separate schema-extension plan, per the blueprint's own open-decision note.**

**Placeholder scan:** the only intentionally-unfilled values are `<N>` (dangerous_arg) and the exact source callee string in the Phase-1 exemplar — these are marked as **spike-confirmed outputs**, not placeholders, matching the established `taint_catalog.py:29` discipline that each is verified against a real capture. No "TBD"/"add error handling"/"similar to Task N" placeholders.

**Type consistency:** `SinkSpec`/`TaintSinkSpec` are the same dataclasses throughout; `findings_for_captured_cpg(path, sbom=None)` and `f.finding_type in {"reachable_tainted_sink","reachable_dangerous_sink"}` are used identically in every gate; aggregate names `SINKS`/`TAINT_SOURCES`/`TAINT_SINKS` are consistent from Task 0.1 through the appendix.
