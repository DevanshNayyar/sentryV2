# Java Tier-1 Detection Layer — Design

Branch: `control-plane`. Continues `BUILD_STATE/JAVA_TRACK_RESUME.md`.

## Problem

`sentry scan ./VulnerableApp-master` builds a real Java CPG (14.5k nodes, `RESOLVES_TO`
present) but returns 0 findings. Not because the app is safe — because detection is
Python-narrow: `dispatch/sink_catalog.py` catalogs only `yaml.load`, and
`dispatch/driver.py::_sink_records()` extracts the callee symbol by regexing the raw
call-site `code` text, a Python-syntax assumption that silently breaks on Java call
shapes. The Java vulnerabilities are present in the graph; nothing looks for them.

This spec covers **Tier 1** only — the arg/config-decidable sinks that fit today's
reachability + arg-safety engine (`verdict/reachable_dangerous_sink.py`), no dataflow/taint
needed: weak crypto, XXE, insecure deserialization. Tier 2 (SQLi, LDAP, path traversal,
open redirect, command injection, XSS) needs a new source→sink taint capability and is a
separate future spec.

## Investigation findings (empirical, not assumed)

Two things were verified directly against a real scan of `VulnerableApp-master` before
locking this design, because both would have silently produced fire-zero or false-positive
results if assumed instead of measured:

**1. fqn extraction is broken for Java, in a way that blocks every Tier-1 sink.**
`_sink_records()` derives the callee fqn via `_callee_fqn(code)`, a regex over the call-site
text (`mod.fn(args)` → `mod.fn`). This happens to work for Python's `yaml.load(...)` and for
Java static-factory calls where the receiver literally equals the class name
(`Cipher.getInstance(...)`). It fails for:
- Instance calls: `spf.setFeature(...)` → extracts `spf.setFeature`, not
  `SAXParserFactory.setFeature`.
- Chained field access: `JSONSerializationUtils.MAPPER.readValue(...)` → extracts
  `JSONSerializationUtils.MAPPER.readValue`, not `ObjectMapper.readValue`.

The CpgCall node already carries a resolved `method_full_name` from Joern
(`javax.crypto.Cipher.getInstance:javax.crypto.Cipher(java.lang.String)` — a colon-delimited
signature suffix Joern appends). Stripped at the first `:`, this gives the correct dotted
name for Java. **But it is wrong for Python**: a real captured record from
`fixtures/docling_cpg/vulnerable.graphson.json` shows `yaml.load(f, Loader=yaml.FullLoader)`
has `method_full_name = 'yaml.py:<module>.load'` — pythonsrc2cpg's shape is
`file:<scope>.name`, not a dotted symbol. Preferring `method_full_name` outright would have
broken the proven yaml.load gate. Confirmed by loading the real fixture through the
production `JoernCpgAdapter.normalize` path, not by inspection alone.

**2. The reachability roots-fallback already covers Spring handler methods — no EntryPoint
wiring needed.** The Java CPG has zero `EntryPoint` nodes (`route_spring.py` exists as a
collector but is not wired into `_run_task`). `_reachable_methods()`'s no-EntryPoint
fallback treats first-party methods nothing else resolves a call to as the entry surface.
Measured directly: `driver.scan('./VulnerableApp-master')` yields 1395 reachable methods via
this fallback, and all 8 `XXEVulnerability` methods — including
`saveJaxBBasedBookInformation`, where the XXE sink calls live — are in that set. Spring
handler methods are never called by other in-repo code (Spring dispatches them reflectively
at runtime, which Joern's static call graph doesn't capture), so they are naturally "roots."
**No `route_spring` wiring unit is needed for Tier 1.**

## Unit 0 — fqn candidate-set fix (prerequisite, no new sinks)

Given finding #1, the fix is not "prefer one signal" but "offer both, let the catalog match
either":

- `dispatch/driver.py::_sink_records()`: each record's `fqn` field becomes a `fqns`
  frozenset of candidates:
  - the existing `_callee_fqn(code)` regex result, if any;
  - `method_full_name` split at the first `:`, if `method_full_name` is present and is not
    a Joern operator placeholder (`<operator>.*`) or the `<unknownFullName>` sentinel.
- `dispatch/sink_catalog.py::_spec_for()`: matches if **any** candidate in the fqn set hits
  the catalog (exact or dotted-suffix/alias, same rule as today, just applied per-candidate).
  `is_dangerous()`'s signature and the `SinkSpec`/predicate contract are unchanged.

This is a pure string-matching widening (a strict superset of today's single-candidate
match) — no new inference, no cross-call state, Wall-legal.

**Gate** (extends `tests/test_cp_sink_catalog.py` or a new `tests/test_cp_fqn_candidates.py`,
no DB):
- Load the real `fixtures/docling_cpg/vulnerable.graphson.json` through
  `JoernCpgAdapter.normalize` (the actual production path, not a synthetic dict) and assert
  the `yaml.load` call's candidate set still contains `'yaml.load'`.
- A synthetic Java-shaped record (`code="spf.setFeature(...)"`,
  `method_full_name="javax.xml.parsers.SAXParserFactory.setFeature:void(java.lang.String,boolean)"`)
  resolves to a candidate set containing `'javax.xml.parsers.SAXParserFactory.setFeature'`.
- **Regression proof**: re-run the existing `G-CP-SCAN-E2E` gate (`tests/test_cp_scan_e2e.py`)
  unchanged after the fix — the north-star CVE's vulnerable/patched polarity must be
  byte-identical to before. This is the actual proof the multi-candidate change doesn't move
  the proven Python behavior, not just a unit assertion about candidates.

## Unit 1 — weak crypto (single-call predicate)

Sinks: `javax.crypto.Cipher.getInstance`, `java.security.MessageDigest.getInstance`.

Predicate reads the relevant string-literal argument from `code` (same `_named_arg`-style
regex fallback the yaml.load predicate already uses for `Loader=`):

- **Cipher.getInstance**: read the transformation string (1st positional arg). Dangerous iff
  it names a weak algorithm or mode: `DES`, `RC4`, or the literal substring `ECB`. Safe iff
  it names an approved one (`AES/GCM/...`, `AES/CBC/PKCS5Padding` with the mode explicit).
  **Fires only on a recognized weak literal — a non-literal argument (e.g. a variable or
  enum method call) or an unresolved value stays SILENT.** This is a deliberate correction
  from the yaml.load precedent: yaml.load's absent-Loader-is-dangerous default holds because
  PyYAML's own documented default is unsafe. There is no equivalent "undocumented default is
  dangerous" fact for an unresolved Cipher argument — an unknown value is unknown, not
  dangerous, and firing on it would be a false positive the product's precision-first ethos
  rejects.
- **MessageDigest.getInstance**: read the algorithm string (1st positional arg) only — no
  mode token expected here (unlike Cipher, this API takes a bare algorithm name). Dangerous
  iff `MD5` or `SHA1`/`SHA-1`. Safe iff `SHA-256`/`SHA-384`/`SHA-512`. Same silent-on-unknown
  rule.

**Gate** (no-DB dict-fixture test, both polarities, both sinks) + captured-CPG e2e:
`VulnerableApp`'s own `EncryptionUtils.java`/`PasswordHashingUtils.java` supply the real
vulnerable capture (`AES/ECB/PKCS5Padding`, `DES/ECB/NoPadding`). VulnerableApp has no safe
crypto call to capture as the negative polarity, so the patched/safe capture is a minimal
synthetic Java file (`Cipher.getInstance("AES/GCM/NoPadding")`) captured the same way
`fixtures/docling_cpg` captures an external pair.

## Unit 2 — XXE (sibling-call predicate)

Sink: the parse/unmarshal call — `javax.xml.bind.Unmarshaller.unmarshal`,
`javax.xml.parsers.SAXParser.parse`, `javax.xml.parsers.SAXParserFactory.newSAXParser`,
`javax.xml.parsers.DocumentBuilder.parse`.

This one cannot be judged from its own arguments — VulnerableApp's own
`XXEVulnerability.java` shows the real shape: Level 1 (worst case) calls
`Unmarshaller.unmarshal()` directly with zero `SAXParserFactory`/`setFeature` calls anywhere
in the method; Level 2 calls `setFeature("external-general-entities", false)` but is still
incompletely protected (parameter entities remain open); Levels 3–5 stack multiple
`setFeature` calls to be fully safe.

**Bounded widening** (still no cross-method dataflow, still a structural fact from the
existing `CONTAINS_CALL` edge, not new schema): `_sink_records()` attaches
`sibling_calls` — a tuple of `{fqns, code}` for every other `CpgCall` sharing the same
`enclosing_method` — to each record.

Predicate: safe iff the sibling calls include a `setFeature` call with
`disallow-doctype-decl=true`, **or** both `external-general-entities=false` and
`external-parameter-entities=false`. Dangerous otherwise — including the true-vulnerable
case of zero `setFeature` siblings at all (the absence case a pure single-call predicate
cannot see).

**Gate** (no-DB dict-fixture test — dangerous/no-siblings, dangerous/partial-siblings,
safe/full-siblings) + captured-CPG e2e directly on VulnerableApp's own
`XXEVulnerability.java`: Level 1 (no protection) as the vulnerable capture, Level 4/5 (full
hardening) as the patched capture. Real both-polarity data already exists in the app for
this sink — no synthetic fixture needed.

## Unit 3 — insecure deserialization (reuses Unit 2's sibling-call plumbing)

Sink: `com.fasterxml.jackson.databind.ObjectMapper.readValue`.

Predicate: dangerous iff a sibling call on the same enclosing method enables polymorphic
typing (`enableDefaultTyping` or `activateDefaultTyping`) without a
`PolymorphicTypeValidator` also present among the siblings; safe otherwise. Plain
`readValue` with no default-typing sibling — VulnerableApp's actual usage in
`JSONSerializationUtils.java` — is safe, matching real Jackson semantics (default typing is
opt-in; without it, `readValue` alone is not a gadget-chain vector).

**Gate**: no-DB dict-fixture test covers both polarities (VulnerableApp has no vulnerable
Jackson call to capture — it never enables default typing anywhere in the app). The
captured-CPG e2e gate therefore uses a **small synthetic Java fixture pair**, not
VulnerableApp: one file with `mapper.enableDefaultTyping(); mapper.readValue(...)`, one
without, captured the same way `fixtures/docling_cpg` is an external capture unrelated to
VulnerableApp.

## Regression check (after Unit 3)

Run `harness/verify_repo.py` against `VulnerableApp-master` as a live-scan regression check
— not to discover new fixes (the sinks are already known and hand-built above), just to
confirm findings now appear for the sink VulnerableApp genuinely exercises end-to-end (XXE
Level 1/2) and that no new exception/zero-extraction failures are introduced by the Unit 0
fqn-set change or the sibling-call plumbing.

## Non-goals

- Tier 2 (SQLi, LDAP, path traversal, open redirect, command injection, XSS) — needs a new
  source→sink taint capability (capture Joern dataflow edges, a new schema edge, a new
  verdict). Separate future spec, per `BUILD_STATE/JAVA_TRACK_RESUME.md` NEXT STEPS §4.
- Optional Neo4j persistence wiring (`--persist`) — per the resume doc, a separate concern
  from detection; not blocked by this spec and not included in it.
- `route_spring` wiring / `EntryPoint` tagging for Java — empirically not needed for Tier 1
  (roots fallback already covers Spring handlers). Revisit only if a future sink's enclosing
  method turns out NOT to be a root (e.g. a handler called by another in-repo handler).

## Discipline (CLAUDE.md §0/§1/§2, unchanged)

The Wall holds: `is_dangerous()`/`decide()` remain pure predicate/reachability logic, never
prose judgment. Every unit is proven both-polarity before being considered done. Gates are
authored here; a human (not this session) registers each into `gate_registry.yaml` and
approves — per CLAUDE.md §2's extension procedure, this session does not do that. Units are
built directly (the FQNs and predicate shapes are already known from this investigation, not
discovered via the DEBUGGER↔MANAGER `verify_repo` loop); `verify_repo.py` is used only for
the post-Unit-3 regression check, not as the build mechanism. No unit touches
`tests/`/`fixtures/`/`gate_registry.yaml`/`schema/` without human registration.
