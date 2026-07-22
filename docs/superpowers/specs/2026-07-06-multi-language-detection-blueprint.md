# Sentry v2 — Architecture Blueprint: Detection-Knowledge Breadth Across All Wired Language Adapters

> **Status: DRAFT BLUEPRINT — validation output, NOT an approved spec.**
> Produced by the `feature-dev:code-architect` agent on 2026-07-06 to validate the owner's
> decision to build detection knowledge for all wired language adapters (reusing the
> Python/Java principles). It is a design investigation with `file:line` citations, not a
> locked contract. **Decomposition decision (made 2026-07-06):** this "track" is two
> architecturally independent projects — (1) mechanical catalog-data breadth (no schema
> change) and (2) the Spring param-source gap (a Doc 1 §9 schema extension). The owner chose
> to plan **(1) in full, Phases 0–4, fleet-executed**; (2) is **deferred to its own separate
> schema-extension plan** (this blueprint's §7 Phase 5). The task-level implementation plan for
> (1) is **`docs/superpowers/plans/2026-07-06-catalog-breadth.md`** — see §8 below. Nothing here
> crosses the Wall; no code was written to produce this blueprint.

Scope: this blueprint covers only the **detection knowledge layer** (`dispatch/sink_catalog.py`, `dispatch/taint_catalog.py`, and the verdicts that consume them) — not the CPG adapter/normalizer layer, which `BUILD_STATE/STATUS.yaml:19-28` shows is **already fully approved** for all 10 wired languages (`lang.c/cpp/csharp/go/java/javascript/kotlin/python/ruby/typescript`). No code was written or edited; every claim about current behavior below cites `file:line`.

---

## 1. Investigation findings (what was verified, with citations)

### 1.1 The catalogs are already data + predicate, not verdict logic — and already shape-agnostic to language

- `dispatch/sink_catalog.py:175-184` — `SinkSpec` is `{fqn: str, is_safe: Callable[[dict], bool], aliases: tuple}`. No `language` field, no verdict logic.
- `dispatch/sink_catalog.py:190-209` — `SINKS: dict[str, SinkSpec]` is one **flat dict** keyed by FQN string, mixing `"yaml.load"` (bare Python dotted symbol, no package root) with `"javax.crypto.Cipher.getInstance"` (fully-rooted Java FQN). This is direct evidence the machinery already tolerates two different per-language naming conventions inside one dict — it just hasn't been asked to hold more than two languages' worth of entries yet.
- `dispatch/sink_catalog.py:212-243` (`_candidate_fqns`, `_spec_for`) — matching is pure string comparison (exact / dotted-suffix / alias) over whatever candidate FQNs the driver hands in. **No language parameter anywhere in this file.**
- `dispatch/taint_catalog.py:15-19` (`TaintSinkSpec: {dangerous_arg: int, sanitizer_fqns: frozenset}`) and `:22-25` (`SOURCES`), `:30-43` (`SINKS`) — identical shape: FQN-string-keyed dicts, zero language coupling. Today `SOURCES` holds exactly 2 Java entries, `SINKS` holds exactly 6 Java entries. **Every other of the 10 wired languages has zero catalog entries in either file.**
- `dispatch/taint_catalog.py:46-65` (`_candidates`, `is_source`, `sink_spec`) — same string-matching shape as the sink catalog, no language branch.

**Conclusion: the catalog data shape is already 100% language-agnostic. The narrowness is purely an empty-dict problem, not an architecture problem.**

### 1.2 The driver is fully language-agnostic; verdicts never branch on language

- `dispatch/driver.py:501-527` (`_fqn_candidates`) — builds candidates from (a) a generic call-site regex (`_callee_fqn`, `:477-484`) and (b) Joern's resolved `method_full_name`. Docstring at `:513` explicitly: "Pure string handling — no inference, no I/O (the Wall)" and at `:482-483`/comment block calls this "NOT repo-specific."
- `dispatch/driver.py:530-574` (`_sink_records`) and `:655-669` (`_taint_call_records`) — build the `call_record`/`fqns` shape offered to both catalogs, from `CpgCall` facts only. **No `language` field is threaded into these records at all** — even though the driver *does* know the language per Joern task (`:137-148` `_JOERN_FRONTEND_ID`, `:256-261` where `JoernCpgAdapter(..., language=language)` is constructed). Language is currently used **only** to tag `CpgModule` (`collectors/joern_adapter.py:341-343`), never propagated to `CpgCall`/catalog records.
- `dispatch/driver.py:707-711` (`_VERDICT_BINDINGS`) — exactly **3 bindings total**, and `_run_reachable_dangerous_sink`/`_run_reachable_tainted_sink` are single functions that run for every language; `run_verdicts` (`:714-746`) iterates `registry.REGISTRY` generically.
- `verdict/registry.py:44-141` — exactly **6 verdict entries product-wide**. `reachable_dangerous_sink` (`:111-124`) and `reachable_tainted_sink` (`:125-140`) are each a single, generic, language-blind registry row.
- `verdict/reachable_dangerous_sink.py:1-34` — imports `dispatch.sink_catalog` only; the Cypher/`decide()` walks generic `ENTERS_AT`/`CONTAINS_CALL`/`RESOLVES_TO` and reads `$dangerous_call_uids` — no symbol, no language, anywhere.

**Conclusion, confirmed not inferred: adding language coverage requires zero new verdicts and zero registry entries — the two existing verdicts already serve every language that has catalog entries.**

### 1.3 The adapter is one normalizer for all 10 frontends; `language` only reaches `CpgModule`

- `collectors/joern_adapter.py:9-11` — "Because every Joern frontend...emits the SAME CPG vocabulary, this one normalizer is the seam that makes ONE verdict query read facts from ANY language."
- `collectors/joern_adapter.py:70-97` (`_MAPPED_NODE_LABELS`, `_MAPPED_EDGES`, `_NODE_PROPS`) — Joern's own CPG spec labels (`FILE/METHOD/CALL/IMPORT/METHOD_PARAMETER_IN/METHOD_RETURN`), identical regardless of frontend.
- `collectors/joern_adapter.py:271-288` — `JoernCpgAdapter.__init__(..., language="python")`; `:341-343` stamps `language` only onto `CpgModule`.
- `collectors/joern_adapter.py:27-33` — important nuance: Joern marks Python call sites `DYNAMIC_DISPATCH` (dynamic semantics), so Python's `method_full_name` is a **file-scope shape**, not a resolvable symbol ("`yaml.py:<module>.load` -> `yaml.py`, not a symbol" per the docstring). This means Python (and by the same dynamic-dispatch logic, likely JS/TS/Ruby) sink matching leans on the **regex callee candidate**, not on Joern-resolved FQNs — unlike Java, where `method_full_name` is the *only* correct signal for instance/chained calls (`driver.py:508-511`). This asymmetry is real and matters for catalog-authoring fidelity (see §5, Risks).
- `collectors/joern_adapter.py:144-226` (`collapse_flows`) — the FLOWS_TO taint collapse walks Joern's generic `REACHING_DEF`/`ARGUMENT`/`CALL`/`AST` edges. It is structurally language-agnostic **but seeds its BFS only from `real_calls`** (`:201-202`: `real_calls = [vid for vid, v in verts.items() if _is_real_call(...)]`) — never from `METHOD_PARAMETER_IN` nodes. This is the root of the Spring-param-source gap generalized (§5).

### 1.4 The both-polarity captured-CPG gate pattern is already proven twice and is fully generic

- `tests/test_java_tier1_e2e.py:42-58` — the template: `pytest.fail` if the fixture file is missing (fail-closed, §1.3), else drive `driver.findings_for_captured_cpg(path)` (`dispatch/driver.py:884-910`) and assert the finding_type set.
- `fixtures/java_tier1_gold/capture.sh:1-27` — tiny standalone source dir per polarity → `joern-parse --language javasrc` → `joern-export --format=graphson` → commit the export. Line 5-6 explicitly notes `javasrc2cpg` resolves `method_full_name` from `import`s alone — no jars/classpath needed for tiny files (the §5a lesson).
- `fixtures/docling_cpg/prune_graphson.py:16-49` — **fully generic**: it imports the adapter's own `_MAPPED_NODE_LABELS`/`_MAPPED_EDGES`/`_TAINT_NODE_LABELS`/`_TAINT_EDGE_LABELS` (`:18-19`) and prunes to whatever those sets say. It needs **zero changes** to work for any new language/frontend — it already is the reusable primitive.
- `gate_registry.yaml:803-818` (`G-TAINT-BREADTH-E2E`) is the closest existing precedent to what per-language breadth should look like: **one gate, one fixture dir, five detection classes**, each class differing "only [in] a source/sink/dangerous-arg signature in `dispatch/taint_catalog`" (`:809-810`). This is the template to replicate per-language.

### 1.5 The fleet already has a `lang_adapters` track — but it proves a different, narrower thing than this task

- `BUILD_STATE/BACKLOG.yaml:50-63` — a `lang.*` unit per language already exists and is **all `approved`** (`BUILD_STATE/STATUS.yaml:19-28`). But read the `desc` field closely (e.g. `:56` `lang.c`: "gate over captured c2cpg gold (**system vs puts**)"): each of these units proves the **normalizer** is faithful on **one hand-picked symbol pair per language** — it is not, and was never meant to be, catalog *breadth*. `lang.php`/`lang.rust` are `blocked` (`:62-63`, frontend crashes/emits nothing) — these two languages cannot get catalog units either, until the frontend itself is fixed (a prerequisite this blueprint does not solve).
- `dispatch/router.py:37-50` (`_JOERN_FRONTENDS`) is the single source of truth for which 10 languages are wired; it is what both `lang.*` adapter units and the new catalog units should target.
- `harness/orchestrate.py:52-54` (`PROTECTED`) and `:106-119` (`committed_registry` reads gate registry **at HEAD**, never the working tree) — a builder cannot register its own gate; `harness/prompts/roles/builder.tmpl.md:12-18` reiterates: write code + a both-polarity fixture, never touch `tests/`/`fixtures/`/`gate_registry.yaml` unless the unit's `may_edit` grants it.

### 1.6 A genuine schema-locked constraint verified for the "param-source" gap

- `schema/schema.json:678-693` — `FLOWS_TO` is schema-locked `from: CpgCall, to: CpgCall`.
- `schema/schema.json:245-262` — `CpgParameter` has **no `code`/annotation property at all** (only `uid, cpg_type, name, index`), even though `joern_adapter.py:95` already projects `CODE` for `METHOD_PARAMETER_IN` in `project_graphson` — it is simply discarded in `normalize()` (`:365-375`) because the schema doesn't declare it as writable (§2: "write only what it declares").
- `collectors/framework.py:92-96` (`validate_edge`) — `if spec["from"] != from_label or spec["to"] != to_label: raise`. This is a hard, correct guard: **you structurally cannot emit a `FLOWS_TO` edge whose `from` is a `CpgParameter`** without a schema §9 extension. Confirmed by reading the enforcement code, not by inference.
- `schema/schema.json:282-300` (`EntryPoint`) and `:358-377` (`Endpoint`) carry no parameter-binding information — a route detector (all 9 of which are `approved`, `BUILD_STATE/STATUS.yaml:31-39`) tells you *which method* is a handler, never *which parameter* is attacker-bound vs. framework-injected (e.g. Spring's `HttpServletRequest` DI parameter vs. a `@RequestParam` parameter).

This is the single hardest, most consequential finding in this investigation — see §4 Unit-D and §5 Risks.

---

## 2. Architecture Decision: A. Catalog architecture

**Recommendation: keep ONE flat, data-driven catalog module per detection axis (`sink_catalog.py`, `taint_catalog.py`), split their *data* (not their machinery) into per-language data files, and add an explicit `language` scoping field threaded from the driver into the call/param record.**

Do **not** fork `sink_catalog.py`/`taint_catalog.py` per language, and do **not** fork `reachable_dangerous_sink.py`/`reachable_tainted_sink.py`/`registry.py` at all — §1.2 already proved those are language-blind and correct as-is; forking them would be pure duplication with zero benefit and would violate the "one deterministic predicate library" shape the Wall wants.

Concrete layout:

```
dispatch/
  sink_catalog.py                 # UNCHANGED public API: SinkSpec, is_dangerous(), _spec_for()
  taint_catalog.py                # UNCHANGED public API: TaintSinkSpec, is_source(), sink_spec()
  catalog_data/                   # NEW — pure data, no logic, no imports of framework/verdict
    __init__.py                   # aggregates: SINKS = {**py.SINKS, **java.SINKS, **go.SINKS, ...}
    python_sinks.py                # {"yaml.load": SinkSpec(...), "os.system": SinkSpec(...), ...}
    java_sinks.py                  # move today's Java entries here verbatim (no behavior change)
    go_sinks.py
    javascript_sinks.py
    typescript_sinks.py            # imports javascript_sinks (shares FQN vocabulary — Node stdlib is the same)
    ruby_sinks.py
    c_sinks.py
    cpp_sinks.py
    csharp_sinks.py
    kotlin_sinks.py                 # imports java_sinks (interop: Kotlin calls the same JDK/Java APIs)
    python_taint.py / java_taint.py / go_taint.py / ...   # SOURCES + SINKS per language, same shape
```

Rationale and trade-offs:

1. **Preserves the Wall exactly**: catalogs remain inert predicate/data libraries; `is_dangerous`/`is_source`/`sink_spec` keep deciding nothing about reachability. Only the *quantity* of entries changes.
2. **Zero fork of verdict/driver/registry code.** Since §1.2 proved those files are already generic, the only lever that needs pulling is data volume. This is the whole point of "reuse the exact principles proven for Python + Java" — those principles were already built to be data-driven; the catalogs just haven't been fed.
3. **One file per language keeps PR/review size bounded and matches the fleet's per-unit granularity** (§3 below): a builder for `catalog.go.sinks` only ever touches `dispatch/catalog_data/go_sinks.py` + its own fixtures — this is exactly the kind of narrow `may_edit` grant `orchestrate.py`'s protected-path guard is designed to check (`harness/orchestrate.py:52-54`).
4. **Explicit `language` sharing between related frontends is a first-class, deliberate decision, not an accident**: TypeScript and JavaScript share Node's stdlib FQN surface (`fs.readFileSync`, `child_process.exec`, etc.) almost entirely, and Kotlin interoperates directly with Java's standard library (`javax.crypto.Cipher`, `java.lang.Runtime`) — so `typescript_sinks.py`/`kotlin_sinks.py` should literally `from . import javascript_sinks as SINKS` / `from . import java_sinks as SINKS` rather than re-authoring near-duplicate FQN lists, and add only what's genuinely TS/Kotlin-specific (e.g. Kotlin's `ProcessBuilder` idioms). This is an explicit, reviewable design decision — flag it in each such unit's build log, don't silently duplicate.
5. **The `language`-scoping gap found in §1.6 should be closed as part of this work, narrowly**: extend `_sink_records`/`_taint_call_records` (`driver.py:530-574`, `:655-669`) to thread `language` (already known at `driver.py:260` construction time) into each `call_record` dict, and extend `_spec_for`/`sink_spec` to optionally filter candidates by an (optional) `language` field on `SinkSpec`/`TaintSinkSpec` when set. This is additive: existing entries with no `language` set keep matching exactly as they do today (backward-compatible), and it removes the theoretical cross-language FQN-collision risk (e.g., a hypothetical Go package literally named `yaml` with a `load` function) before it ever causes a false positive at scale. This is a `call_record` dict change (internal dispatch-layer plumbing, never persisted, never crosses the Wall as a fact) — **not** a schema change.

**What this explicitly does NOT do**: it does not introduce any new node/edge/property to `schema.json`, it does not add a new verdict, and it does not touch `gate_registry.yaml`. Every unit under this axis is `dispatch/`-only (plus its own fixtures/tests, gated by humans per §3).

---

## 3. B. Unit surface: the (language × detection-class) grid + ordering

### 3.1 Detection classes that generalize from the Java Tier-1/Tier-2 catalogs

| Class | Java precedent (file:line) | What generalizes | What's language-specific |
|---|---|---|---|
| weak-crypto | `sink_catalog.py:80-99` (`_cipher_is_safe`, `_message_digest_is_safe`) | the arg-literal predicate shape (weak-token match against first string literal) | the FQN(s): `javax.crypto.Cipher.getInstance` (Java/Kotlin) has no direct analogue in Python (`hashlib.md5()`/`Crypto.Cipher.DES`), Go (`crypto/md5`, `crypto/des`), Node (`crypto.createHash('md5')`), Ruby (`Digest::MD5`), C/C++ (OpenSSL `EVP_md5`) — **the predicate function can be near-identical, only the FQN + weak-token vocabulary differs per ecosystem's crypto library naming** |
| XXE-equivalent | `sink_catalog.py:102-152` (sibling-`setFeature` predicate) | the "sibling-call structural fact" mechanism (`driver.py:530-574` `sibling_calls`) is 100% reusable | Java/Kotlin have `javax.xml.parsers.*`; Python's analogue is `xml.etree.ElementTree`/`lxml` (`resolve_entities` kwarg) or `defusedxml` presence; Go's `encoding/xml` is XXE-safe by default (near-zero applicability — flag as N/A, don't force a unit); Ruby's `Nokogiri::XML` (`NONET`/`NOENT` flags); C#'s `XmlReaderSettings.DtdProcessing` — **each ecosystem's hardening flag names differ; the sibling-predicate shape is reusable, the flag vocabulary is not** |
| insecure-deser | `sink_catalog.py:155-172` | same sibling-call shape | Java `ObjectMapper`/Kotlin same; Python `pickle.load`/`yaml.load` (already covered for yaml); Ruby `Marshal.load`/`YAML.unsafe_load`; JS/TS `node-serialize`/`eval`-based deser; Go has no idiomatic unsafe-deser equivalent (gob/json are type-safe) — **N/A for Go, applicable elsewhere** |
| SQLi | `taint_catalog.py:32` (`JdbcTemplate.query`, `dangerous_arg=1`) | the FLOWS_TO+dangerous_arg conjunction is 100% reusable | per-language DB-driver FQNs: Python `sqlite3.Cursor.execute`/`psycopg2`, Go `database/sql.(*DB).Query`, Node `mysql2`/`pg` `.query`, Ruby `ActiveRecord`/`Sequel`, C# `SqlCommand.ExecuteReader` |
| cmd-injection | `taint_catalog.py:34` (`Runtime.exec`, arg 1) | fully reusable | Python `subprocess.run`/`os.system`, Go `os/exec.Command`, Node `child_process.exec`, Ruby `Kernel#system`/backticks, C `system()`/`execve` (already the Tier-1 `lang.c` gold pair — reuse it!) |
| path-traversal | `taint_catalog.py:36` | fully reusable | Python `open()`/`pathlib.Path`, Go `os.Open`, Node `fs.readFile`, Ruby `File.open`, C# `File.ReadAllText` |
| open-redirect | `taint_catalog.py:38` | fully reusable | Python Flask `redirect()`/Django `HttpResponseRedirect`, Go `http.Redirect`, Node `res.redirect`, Ruby `redirect_to`, C# `Response.Redirect` |
| XSS (reflected) | `taint_catalog.py:40` | fully reusable | Python Flask `Response`/Django `HttpResponse` (mostly template-auto-escaped — lower applicability except raw string responses), Node `res.send`/`res.write`, Ruby `render inline:` |
| LDAP-injection | `taint_catalog.py:42` | fully reusable, low-volume across ecosystems | Python `ldap3`, Node `ldapjs`, Go `gopkg.in/ldap` |
| **param-source (the Spring-param gap, generalized)** | none yet — VulnerableApp gap noted in CLAUDE.md §10 | **requires new engine capability, not just catalog data** — see §4 Unit D and §5 | every framework already covered by `route.*` (Flask/Django/FastAPI/Express/Rails/Gin/ASP.NET/Laravel/Spring, all `approved`) has its own parameter-binding idiom |

### 3.2 Ordering rationale (impact × adapter maturity × frontend FQN-resolution strength)

Order languages by (a) real-world exploit-class relevance for a *static* SAST tool, (b) how strong Joern's symbol resolution is for that frontend (per §1.3, typed frontends resolve FQNs far more reliably than dynamic ones), and (c) whether the frontend is battle-tested end-to-end already (all `lang.*` in `STATUS.yaml` are approved, so all 10 qualify — but maturity of *fixture capture* per §1.4/§5a still varies).

1. **Python** (typed enough via stdlib well-known names; already has 1 catalog entry, `yaml.load`; huge real-world sink surface: `subprocess`, `pickle`, `os.system`, `sqlite3`) — cheapest incremental win, and it re-proves the pattern on the language the flagship (`docling`/`pyyaml`) already trusts.
2. **JavaScript / TypeScript** (share one catalog per §2 point 4; huge web-app relevance: cmd-inj via `child_process`, SQLi via `mysql2`/`pg`, path traversal, open-redirect in Express) — very high real-world impact, single fixture/catalog effort covers both languages.
3. **Go** (typed, strong Joern resolution, high modern-microservice relevance: `os/exec`, `database/sql`) — cmd-inj and SQLi are the two highest-value classes; XXE/insecure-deser are near-N/A (flag, don't force).
4. **Ruby** (Rails is a mature, `approved` route detector; classic SQLi/cmd-inj/deser surface: `Marshal.load`, `Kernel#system`).
5. **C#** (typed, strong resolution, enterprise relevance: `SqlCommand`, `Process.Start`, `XmlReaderSettings`).
6. **Kotlin** (reuses Java's catalog almost entirely per §2 — lowest marginal cost, do right after Java-derived work is stable).
7. **C / C++** (lowest catalog applicability for *taint*-style web classes — no HTTP framework layer typically in scope; highest value is classic `system()`/`strcpy`/format-string sinks, which are single-call arg-predicates like weak-crypto, not multi-hop taint. Treat as sink-catalog-only, skip taint/param-source class entirely for these two).
8. **PHP / Rust** — **blocked** (`BUILD_STATE/BACKLOG.yaml:62-63`): frontend itself is broken/empty on this host. No catalog unit can be built or gated until `lang.php`/`lang.rust` un-block; do not schedule catalog work here — it would have no adapter to run against.

**Param-source generalization** (the hardest item) should run as its own late-phase, cross-cutting track — see §4 Unit D and §6 Phase 5 — starting narrow on **Spring** (already-approved route detector, already-live gap noted in CLAUDE.md §10) before generalizing to Flask/Express/FastAPI.

---

## 4. C. The per-unit both-polarity gate: exact template + generalization of `prune_graphson`

Every **(language, detection-class)** unit gets, verbatim, the same four-file pattern already proven twice (`java_tier1_gold`, `java_tier2_gold`):

**1. A tiny fixture source pair**, `fixtures/<lang>_<class>_gold/{vuln,safe}/`, mirroring `fixtures/java_tier1_gold/crypto_vulnerable/` etc. — a minimal standalone file per polarity, calling the one sink under test with a dangerous vs. safe argument (sink-catalog classes) or a tainted vs. constant argument (taint-catalog classes).

**2. A `capture.sh`**, mirroring `fixtures/java_tier1_gold/capture.sh:1-27` verbatim except the two lines that change:
```bash
"$JP" $JVM "$src" --language <frontend-id> --output "$cpg"   # frontend-id per driver.py:137-148
```
using the exact `_JOERN_FRONTEND_ID` string from `dispatch/driver.py:137-148` (e.g. `pythonsrc`, `jssrc`, `gosrc`, `rubysrc`, `c`, `csharpsrc`, `kotlin`) so the capture is provably driven the same way the live scan drives it.

**3. `prune_graphson.py` needs NO changes.** Confirmed at `fixtures/docling_cpg/prune_graphson.py:16-49`: it prunes purely off the adapter's own `_MAPPED_NODE_LABELS`/`_MAPPED_EDGES`/`_TAINT_NODE_LABELS`/`_TAINT_EDGE_LABELS` sets, which are the same for every frontend. Reuse the one script under `fixtures/docling_cpg/` (or copy it byte-for-byte into each fixture dir, matching the existing convention — either is fine, but do not fork its logic).

**4. A fail-closed pytest gate**, mirroring `tests/test_java_tier1_e2e.py:42-58` exactly: `pytest.fail` if the fixture is missing, else `driver.findings_for_captured_cpg(path)` and assert FIRE on vuln / SILENT on safe. For multi-class breadth in one language, mirror `gate_registry.yaml:803-818`'s `G-TAINT-BREADTH-E2E` shape: **one gate file, one fixture dir, N classes parametrized** — this is the cheapest-to-review shape once a language's first class (e.g. cmd-injection) is proven, since the falsification argument ("swap `dangerous_arg`") is per-class, not per-file.

**Frontend FQN-resolution risk flagged explicitly per §5a**: `capture.sh`'s comment (`fixtures/java_tier1_gold/capture.sh:5-6`) states `javasrc2cpg` resolves `method_full_name` **from imports alone**, so a standalone file suffices. This is a **javasrc2cpg-specific property**, not guaranteed for every frontend:

- **Likely fine** (typed, import/require-based resolution): TypeScript/JavaScript (`jssrc2cpg` — Node `require`/`import` are also textual/declarative), Go (`gosrc2cpg` — imports are explicit paths), C# (`csharpsrc2cpg` — `using` statements), Kotlin (`kotlin2cpg` — JVM imports, same mechanism as Java).
- **Needs verification, may need real stdlib on the classpath/`sys.path` instead of pure imports** — Python's `pythonsrc` frontend resolves via its own AST-walk of `import` statements too, but per `joern_adapter.py:27-33` Python calls are `DYNAMIC_DISPATCH` regardless, so `method_full_name` is **weaker even when the frontend "resolves" something** (file-scope, not symbol) — meaning the Python capture will still work for the FIRE/SILENT gate (matching happens via the regex-callee candidate, not `method_full_name`), but a builder must not assume Joern's resolved FQN is trustworthy the way it is for Java — the fixture's *catalog key* must match the bare-written symbol, e.g. `"subprocess.call"` not a resolved `subprocess.py:...` shape.
- **Unverified, flag explicitly, and treat as a per-unit spike before trusting the pattern**: Ruby (`rubysrc2cpg`) and C/C++ (`c2cpg`) — these frontends' maturity relative to `javasrc2cpg`/`pysrc2cpg` is unknown from this investigation; the `lang.ruby`/`lang.c`/`lang.cpp` adapter units are `approved` (proves the normalizer maps *whatever Joern emits* correctly) but that says nothing about whether `method_full_name` resolution from a *tiny standalone file with no stdlib on a real path* is as strong as Java's import-based resolution. **The first Ruby/C/C++ catalog unit's builder brief must include an explicit spike step: capture the tiny fixture, inspect the raw `method_full_name` on the sink CALL node, and report whether it resolved a real symbol or degraded to `<unresolvedNamespace>`/`<empty>`.** If it degrades, the unit falls back to the regex-callee-only matching path (same fallback Python already uses) — this is a **fixture-strategy decision, not a catalog-architecture change**, and should be recorded in that unit's `units/<id>.md` build log per `harness/prompts/roles/builder.tmpl.md:18`.

---

## 5. D. Orchestrate/harness revisions

`harness/orchestrate.py` and `BUILD_STATE/BACKLOG.yaml` need **no code changes** — the harness mechanism (`orchestrate.py:1-144`: BUILDER → protected-path check → gate → REVIEWER → human `approve`) already generalizes to any number of units. What's needed is **content**, added the same way the existing `lang_adapters`/`control_plane` tracks were added:

1. **A new `BACKLOG.yaml` track**, e.g. `catalog_breadth`, with one unit per **(language, class)** pair (or per-language-multi-class where the breadth-e2e shape applies, per §4). Each unit entry mirrors the existing shape exactly:
   ```yaml
   catalog_breadth:
     - {id: catalog.python.cmdi, desc: "dispatch/catalog_data/python_sinks.py + python_taint.py: os.system/subprocess taint-injection; gate over captured pysrc2cpg gold (tainted arg vs constant)", depends_on: [lang.python], gate: "G-CATALOG-PY-CMDI (new)", status: todo, may_edit: ["dispatch/catalog_data/", "dispatch/sink_catalog.py", "dispatch/taint_catalog.py"]}
     - {id: catalog.go.sqli,   desc: "...", depends_on: [lang.go],   gate: "G-CATALOG-GO-SQLI (new)", status: todo, may_edit: ["dispatch/catalog_data/"]}
     ...
   ```
   Each unit's `depends_on` points at the already-`approved` `lang.<language>` adapter unit (§1.5) — the adapter is a hard prerequisite, correctly modeled as a dependency edge, not duplicated work.
   `may_edit` is scoped to `dispatch/catalog_data/` (+ the two catalog files only when adding the optional `language`-scoping field from §2 point 5, which should be **one separate, human-reviewed unit done once**, not repeated per language) — this is the concrete lever that makes `orchestrate.py`'s protected-path guard (`orchestrate.py:52-54`) do useful work: a builder for `catalog.go.sqli` that tries to edit `verdict/reachable_tainted_sink.py` or `dispatch/driver.py` should escalate, because that would mean the "reuse the existing generic engine" assumption broke down for that unit — a signal worth surfacing to a human, not silently working around.

2. **A new role-prompt addendum**, mirroring `CONTROL_PLANE_ADDENDUM` (`orchestrate.py:147-...`) — a `CATALOG_BREADTH_ADDENDUM` block appended to the builder brief for this track, stating explicitly (so every one of dozens of builder sessions gets it, not just this blueprint):
   - "You are adding DATA (FQN strings + a small arg-predicate), not new engine logic. If your unit seems to require touching `dispatch/driver.py`, `verdict/*.py`, or `verdict/registry.py`, STOP — that means the class you were assigned does not fit the existing engine and needs a human design decision, not a workaround."
   - "Mirror `fixtures/java_tier1_gold/capture.sh` and `fixtures/docling_cpg/prune_graphson.py` unchanged except the `--language <frontend-id>` string from `dispatch/driver.py`'s `_JOERN_FRONTEND_ID`."
   - "If the frontend does not resolve `method_full_name` from your tiny fixture (§5a), fall back to the call-site-regex-only candidate — do not fabricate a resolved symbol."

3. **Gate registration remains a human-only act** (`orchestrate.py:106-119`, `committed_registry` reads gate registry at HEAD only) — for dozens of units this means the human batches gate registrations, most naturally **once per language** (register all of that language's class gates together after the language's first 2-3 units prove the pattern), not once per unit — this keeps the review burden proportional to genuine novelty (first Go unit needs careful review; the ninth Go unit is nearly mechanical).

4. **Reviewer independence** is already structurally sound (`orchestrate.py` launches a fresh `claude -p` session per phase) — no change needed, but the reviewer brief for this track should explicitly re-run each unit's stated falsification (per `gate_registry.yaml`'s `asserts:` convention, e.g. `G-TAINT-BREADTH-E2E`'s "swap a class's `dangerous_arg`" falsification at `:815-816`) rather than only re-running the gate green, mirroring the existing "must go RED on a defect" discipline (CLAUDE.md §10, "A gate is only trustworthy if it can go RED on a defect").

---

## 6. E. Risks / unknowns (in order of how much they threaten the both-polarity guarantee)

1. **The param-source gap is a genuine engine gap, not a catalog gap — the biggest risk in this whole track.** Verified via `schema/schema.json:678-693` (`FLOWS_TO` locked `CpgCall→CpgCall`) + `collectors/framework.py:92-96` (`validate_edge` raises on a from/to label mismatch) + `collectors/joern_adapter.py:201-202` (`collapse_flows` only ever seeds BFS from real-call vertices, never from `METHOD_PARAMETER_IN`) + `schema/schema.json:245-262` (`CpgParameter` carries no annotation/type info to even distinguish an attacker-bound parameter from a DI-injected framework object) + `schema/schema.json:282-300`/`358-377` (`EntryPoint`/`Endpoint` carry no parameter-binding fact). **Porting the sink/taint catalogs to 8 more languages requires zero schema changes and no new engine code (§1.1/§1.2 proved this). Closing the param-source gap for ANY framework — Spring included, per the live CLAUDE.md §10 note — requires a genuine, human-authorized Doc 1 §9 schema extension** (a new edge, e.g. `PARAM_SOURCE: CpgParameter -> CpgCall` or widening `FLOWS_TO`'s endpoint typing) plus new adapter work to project parameter annotations, plus a new driver-layer "is this parameter attacker-bound" predicate (framework-specific: Spring `@RequestParam`/`@PathVariable` vs. plain DI). Do not schedule this inside the "narrow, mechanical, per-language" waves — it is its own track with its own risk profile and its own schema-extension approval gate.

2. **False-positive risk when naively porting a predicate across languages.** The XXE `_xxe_is_safe` (`sink_catalog.py:142-152`) and insecure-deser `_deser_is_safe` (`:163-172`) predicates are structurally sound (sibling-call scan) but their **hardening-flag vocabulary is 100% Java-specific** (`disallow-doctype-decl`, `PolymorphicTypeValidator`). A builder who copies the *function* without re-deriving the correct flag names for, say, Ruby's `Nokogiri` (`NOENT`/`NONET`) risks either firing on Ruby's default-safe behavior (false positive, breaking the SILENT polarity) or never firing at all (false negative, breaking the FIRE polarity) — this is exactly the "falsify: patch the module-level predicate function" check from CLAUDE.md §5a and must be re-run for every ported predicate, not assumed from the Java proof.

3. **Sanitizer-modeling absence, generalized.** `dispatch/taint_catalog.py:18` (`TaintSinkSpec.sanitizer_fqns`) exists in the dataclass but **no entry populates it today** (`taint_catalog.py:30-43`, every `TaintSinkSpec(dangerous_arg=...)` omits it). Porting to new languages will surface this gap faster: e.g. Python's `subprocess.run(shlex.quote(...))` or Node's parameterized query builders are common real-world sanitizers whose absence will make new-language taint units either over-fire (if fixtures don't include the sanitized-safe case) or simply never get tested against it (silent gap in coverage, not a wrong verdict — but a coverage risk worth tracking explicitly per language rather than assuming it's covered because Java's is).

4. **Interprocedural taint stitch precision is positional, not type-checked** — `collectors/joern_adapter.py:195-199` (`stitch_target`) matches caller-arg-index to callee-param-index with no type/arity validation. This is already a known, accepted Java-proven risk (CLAUDE.md §10's own honest gap note). It generalizes unchanged to every new language — not a new risk, but worth confirming per-language it doesn't compound with looser languages (e.g. Python's `*args`/keyword-args break simple positional indexing much more than Java's fixed-arity methods do) — **flag Python/JS/Ruby variadic-argument calls as a case where the interproc stitch may silently under-connect (false negative) rather than over-connect (false positive)** — the safer failure direction, but still worth a fixture case per language once basic taint units are green.

5. **Per-language sink-FQN verification burden is real and should not be underestimated.** `dispatch/taint_catalog.py:29` states "Each `dangerous_arg` was verified against a real javasrc capture" — this per-entry manual verification step (not a mechanical port) is exactly what makes each unit a real, gated deliverable rather than a rubber-stamp; budget one real capture-and-inspect cycle per catalog entry, not per language.

6. **Frontends that may not resolve `method_full_name` from tiny standalone files** — Ruby/C/C++ flagged explicitly in §4; treat as a spike-first risk, not an assumption.

7. **`php`/`rust` are hard-blocked upstream** (`BUILD_STATE/BACKLOG.yaml:62-63`) — no catalog unit is possible for these two languages until the frontend itself is fixed; this blueprint's ordering (§3.2) correctly excludes them, but note it explicitly so a future session doesn't attempt a catalog unit against a frontend that emits nothing.

---

## 7. F. Build sequence (phased, gate-first, human-approval checkpoints marked)

**Phase 0 — the one shared, reviewed engine enhancement (small, human-gated, done once):**
- Add the optional `language` field to `SinkSpec`/`TaintSinkSpec` and thread `language` into `_sink_records`/`_taint_call_records` call_record dicts (§2 point 5). New gate: falsify with a synthetic cross-language FQN collision fixture (two identical bare symbols, different `language`, opposite expected polarity) — proves the scoping actually discriminates, not just plumbs through. **Human approval checkpoint**: this is the one non-mechanical engine change in the whole track; review it like a Tier-2 taint unit, not a catalog port.
- Register `BACKLOG.yaml` track `catalog_breadth` (§4 item 1) and the `CATALOG_BREADTH_ADDENDUM` role-prompt text (§4 item 2). Human commits both.

**Phase 1 — narrow-first proof, ONE new language, ONE new class (mirrors CLAUDE.md §9 "prove narrow first" applied to this track):**
- `catalog.python.cmdi` (highest-impact, lowest frontend-resolution risk per §3.2/§5). Build → both-polarity captured-CPG gate → independent reviewer falsifies (swap `dangerous_arg`, per the `G-TAINT-BREADTH-E2E` falsification convention) → **human approves.** This is the proof that the whole "reuse the Java machinery unchanged" thesis holds for a second language end-to-end, live-gate included — do not proceed to breadth until this is green and approved.

**Phase 2 — breadth within the proven language (Python), fleet-parallel:**
- `catalog.python.{sqli, path-traversal, weak-crypto, insecure-deser}` — each depends on `catalog.python.cmdi` only informally (they can run in parallel; no code dependency), gated individually or as one `G-CATALOG-PY-BREADTH-E2E` mirroring `G-TAINT-BREADTH-E2E`'s multi-class-one-gate shape. **Human batch-approves** once green (matches the existing control-plane cadence: "fleet builds the whole track to green in one autonomous run... human batch-approves," CLAUDE.md §10).

**Phase 3 — JS/TS, Go (next two languages, high impact, strong frontend resolution):**
- Repeat Phase 1→2 shape per language. TS reuses JS's catalog file per §2 point 4 — its unit should be scoped to "confirm reuse + add TS-only entries if any," not re-author.

**Phase 4 — Ruby, C#, Kotlin, C/C++ (remaining wired languages, in the §3.2 order):**
- Same shape. Kotlin unit should be scoped to "confirm reuse of `java_sinks.py`/`java_taint.py` + add Kotlin-only entries," per §2 point 4.
- C/C++ units are **sink-catalog-only** (skip taint/param-source class entirely per §3.1) — flag this narrowing explicitly in the unit's `desc` so a reviewer doesn't wrongly expect a taint fixture.
- Ruby/C/C++ units begin with the mandatory FQN-resolution spike from §4 before committing to the standard fixture strategy.

**Phase 5 — param-source generalization (separate, harder track — starts only after Phase 1-4's mechanical wins are banked):**
1. Spec-and-approve the schema §9 extension (new edge type or widened `FLOWS_TO` endpoint typing) — **this is a human design decision requiring citation of the authorizing Doc/Design section, a new invariant, and a `schema_version` bump, per CLAUDE.md §2.** Do not let a builder invent this.
2. Adapter work: project parameter annotations (new Joern `ANNOTATION` node/edge mapping) and extend `collapse_flows` seeding.
3. A new `dispatch/source_catalog.py` (mirrors `sink_catalog.py`'s shape): per-framework predicate over a parameter's recorded annotation/position, deciding "is this parameter attacker-controlled" — same Wall discipline, same both-polarity requirement (a DI-injected object parameter must stay a non-source; an `@RequestParam` must fire).
4. Start narrow: **Spring only** (already-approved route detector, already-documented live gap in CLAUDE.md §10) — prove FIRE/SILENT both-polarity on a captured VulnerableApp-style fixture before generalizing to Flask/Express/FastAPI/Rails/Gin/ASP.NET/Laravel.
5. **Human approval checkpoint** at the schema extension (step 1) and again at the Spring narrow-proof (step 4) before any breadth across the other 8 route-detector frameworks.

**Terminal checkpoint for the whole track**: re-run `harness/verify_repo.py`'s robustness loop (CLAUDE.md §10's already-built repo-acceptance mechanism) against a real polyglot owner repo once Phases 1-4 land, to get an honest read on how much real-world coverage the new catalogs bought — the same discipline already applied to close the Java Tier-2 gap.

---

## Files this blueprint would touch (for planning; nothing edited to produce it)

- `dispatch/sink_catalog.py`, `dispatch/taint_catalog.py`, `dispatch/driver.py`, `dispatch/router.py`
- `collectors/joern_adapter.py`, `collectors/framework.py`
- `verdict/registry.py`, `verdict/reachable_dangerous_sink.py`
- `schema/schema.json` (Phase 5 only — the param-source §9 extension)
- `BUILD_STATE/BACKLOG.yaml`, `BUILD_STATE/STATUS.yaml`, `gate_registry.yaml`
- `harness/orchestrate.py`, `harness/prompts/roles/builder.tmpl.md`
- `tests/test_java_tier1_e2e.py`, `fixtures/java_tier1_gold/capture.sh`, `fixtures/java_tier2_gold/`, `fixtures/docling_cpg/prune_graphson.py`

---

## 8. Implementation plan (the task-level, fleet-executed build doc)

This blueprint is the **spec / design investigation**; the concrete, gate-first, task-by-task
build doc that turns §7's phases into fleet units is:

**→ `docs/superpowers/plans/2026-07-06-catalog-breadth.md`**

It covers **project (1) — mechanical catalog-data breadth, Phases 0–4** (the owner's chosen
scope). It is written for the **fleet** (`harness/orchestrate.py`): each (language × axis) unit
becomes a `BUILD_STATE/BACKLOG.yaml` `catalog_breadth` entry that a headless builder turns green
by adding data under `dispatch/catalog_data/` only, against a RED-first both-polarity gate a human
authored (CLAUDE.md §2), verified by an independent reviewer, then human-approved per phase. Key
shape decisions locked in that plan:

- **Phase 0** splits the catalog *data* into a `dispatch/catalog_data/` package (behavior-preserving,
  gate `G-CATALOG-DATA-SPLIT`) and adds the optional, backward-compatible `language` scope field
  (deferrable — breadth does not depend on it).
- **Phase 1** proves the whole thesis on ONE unit (`catalog.python.cmdi`) before any breadth
  (CLAUDE.md §9) — this is the fully-worked exemplar recipe every later unit clones.
- **Phases 2–4** fan out per the §3.2 ordering; the full unit grid is the plan's appendix.
- **project (2) — the param-source §9 schema extension (this blueprint's §7 Phase 5)** is
  **NOT** in that plan; it gets its own separate schema-extension plan when scheduled, because it
  requires a human-authorized `schema.json` change, new invariant, and `schema_version` bump (§2).
