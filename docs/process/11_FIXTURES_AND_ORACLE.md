# Doc 11 — Fixtures & Tiered-Oracle Corpus

| Field | Value |
|---|---|
| **Document** | 11 — Fixtures & Tiered-Oracle Corpus |
| **Tier** | 3 — Proving |
| **Status** | DRAFT FOR REVIEW |
| **Conforms upward to** | `SENTRY_V2_DESIGN.md` (§8.2 flagship, §12.2–12.3 oracle & rejection corpus) |
| **Companion files** | `fixtures/pyyaml_gold/*`, `oracle/reachability_oracle.py` |
| **Verified** | oracle executed this session — both polarities correct (output in §4) |
| **Asserted by** | the gate (Doc 12) loads `expected.json` and checks each polarity |
| **Repo path** | `docs/process/11_FIXTURES_AND_ORACLE.md` |

> **How Claude Code must use this document.** Fixtures are the ground truth. The gate does not ask whether your code looks right; it asks whether the fixtures produce the verdicts they are declared to produce. You may never edit a fixture to make a failing gate pass — that inverts the relationship and is a protocol violation (CLAUDE.md §1.5). New capabilities arrive with new fixtures, each declared both-polarity, before the capability is considered proven.

---

## 1. The proving ground, and why both polarities

A verdict feature is proven only against **both** a known-bad case that must FIRE and a known-safe case that must stay SILENT. The reason is mechanical: a query that *always* fires passes every true-positive test and is worthless. Only the true-negative — the safe case that must NOT fire — proves the query discriminates. So every fixture in the corpus declares both polarities, and the gate checks both. A capability with only a positive fixture is not proven; it is unmeasured.

This is the single most important discipline in the build. It is carried from v1 and it is not negotiable at any resource level.

## 2. The gold case: PyYAML reachability

The first proving case is Python + a PyYAML deserialization CVE — chosen because the vulnerable and safe forms differ by a single, well-known call (`yaml.load` vs `yaml.safe_load`), which makes the patch boundary unambiguous and the fixture easy to keep coherent.

- **Dependency:** `pkg:pypi/pyyaml@5.3.1`.
- **CVE:** `CVE-2020-14343` (CWE-502 deserialization of untrusted data; CWE-20). This is the **coherent** choice: CVE-2020-1747 was fixed in 5.3.1, so pinning 5.3.1 against *that* CVE would be incoherent (the version isn't vulnerable to it). CVE-2020-14343 is the follow-up incomplete-fix issue affecting `< 5.4`, so `5.3.1` genuinely *is* vulnerable to it. Fixture coherence — the version must actually be vulnerable to the CVE it is paired with — is itself a thing the methodology checks.
- **Vulnerable sink:** `yaml.load(...)` (deserializes arbitrary Python objects).
- **Safe alternative:** `yaml.safe_load(...)` (standard types only).
- **The conjunction under test:** the dependency is known-vulnerable AND its vulnerable sink is reachable from an exposed entry point. Reachability is the killer feature — it is what removes the 60–95% of SCA false positives that fire merely because a vulnerable package is *present* but never *reached*.

### 2.1 The two polarities (`fixtures/pyyaml_gold/`)

Both targets share an identical call structure — an exposed handler calling through two intermediates — so the only variable is the sink:

```
handle_request(exposed)  ->  load_settings  ->  parse_config  ->  yaml.load        (vulnerable_target.py: MUST FIRE)
handle_request(exposed)  ->  load_settings  ->  parse_config  ->  yaml.safe_load   (patched_target.py:    MUST stay SILENT)
```

The two intermediate hops are there on purpose: a one-line `handle_request -> yaml.load` would not exercise the call-graph traversal that reachability actually depends on.

## 3. The SBOM grades nothing (don't grade your own homework)

`fixtures/pyyaml_gold/sbom.json` is a CycloneDX 1.6 SBOM that declares PyYAML as a `required` component with `evidence.identity` (manifest-analysis, confidence 1.0). It deliberately contains **no `vulnerabilities` array**. The CVE must be discovered by joining the dependency to the reference graph (`MATCHES_CPE` → `AFFECTS` → `Cve`), not read out of the fixture. Baking the CVE into the SBOM would short-circuit the join and let the system pass by reading the answer off its own input — the definition of grading your own homework. The fixture provides the *facts* (a package, a version, a call site); the *verdict* must be earned through the graph.

## 4. The reachability oracle (runnable without a database)

`oracle/reachability_oracle.py` computes reachability over the fixtures at the AST level, mirroring the production traversal:

```
EntryPoint -ENTERS_AT-> CpgMethod -CONTAINS_CALL-> CpgCall -RESOLVES_TO*-> ... -> sink
```

It exists so the both-polarity proof runs in any environment — CI, a laptop, this session — independent of the Neo4j store. The graph build (Doc 8) produces the same edges from the same source; the oracle is the language-level shadow of that traversal, used to validate the fixtures and the reachability logic on their own. **Executed this session:**

```
[PASS] vulnerable expected=FIRE    actual=FIRE    INV-REACH-POS
         path: handle_request -> load_settings -> parse_config -> yaml.load
[PASS] patched    expected=SILENT  actual=SILENT  INV-REACH-NEG
         path: (no path to sink)
ORACLE RESULT: ALL POLARITIES CORRECT
```

It binds to the schema invariants: `INV-REACH-POS` (fires on vulnerable), `INV-REACH-NEG` (silent on patched), and is the consumer of the `INV-BRIDGE` bridge (`pyyaml@5.3.1 → yaml`) without which the join half of the conjunction returns zero rows. Documented simplifications (plain-import resolution, by-name call resolution) are listed in the oracle's header — the gold fixture uses plain `import yaml` specifically so the resolved path is the one exercised.

## 5. The tiered oracle (how much to trust an expected verdict)

Not every fixture's "expected" verdict is equally trustworthy. The corpus is graded by oracle tier (Design §12.3), and the tier is recorded on every fixture (`expected.json: oracle_tier`):

| Tier | Basis | Trust | Use |
|---|---|---|---|
| **Tier 1 — gold** | Public CVE + a known patch boundary (e.g. `yaml.load` vs `yaml.safe_load`). | Highest. | Certifies a capability. The PyYAML case is Tier 1. |
| **Tier 2 — executable** | A PoC that *demonstrably reaches the sink at runtime* — observed execution, not assertion. | High. | Proves reachability cases where a public patch boundary isn't clean. |
| **Tier 3 — corpus-agent (FENCED)** | Agent-generated cases with **consensus-as-confidence**. | Lower; bounded by its fences. | Scales breadth (many languages/CWEs). Never certifies the gold case. |

**Tier 3 is fenced** so an agent cannot grade its own work: a **separate generator and verifier** (different agents/prompts), an **objective anchor** (the case must tie to something checkable — a real sink, a real CVE class), and **consensus-as-confidence** (agreement across independent verifiers is the confidence signal, not a single agent's say-so). Without these fences, corpus generation degenerates into a model certifying its own outputs. The fences are what make Tier 3 usable for breadth while keeping certification on Tier 1/2.

## 6. Corpus structure and the declared oracle

Each fixture is a directory with a declared oracle — `expected.json` — that states the CVE/CWE, the dependency and its import name, the sink and safe alternative, the entry points, and the polarities with their expected verdicts and the invariant each maps to. The gate (Doc 12) reads this file; nothing about the expected verdict is hard-coded in the test. Adding a fixture = adding a directory with both polarities and an `expected.json`; the gate picks it up.

## 7. The rejection log is a regression corpus

Every real failure the build catches becomes a permanent fixture. A `RejectedCandidate` (Doc 2 §node, stored objective-only) — a query or graph state that failed the gate — is converted into a regression fixture so the same failure can never silently return (Design §12.2–12.3). This is the bridge between the loop's `FAILURES.md` (Doc 13 L3) and the corpus: objective failure output in, permanent both-polarity-style regression test out. The corpus therefore grows monotonically with every bug found — the build gets harder to regress over time, by construction.

## 8. Crosswalk

| This document | Design | Other docs |
|---|---|---|
| Flagship conjunction / reachability | §1.2, §8.2 | Doc 1 flagship_path |
| Both-polarity requirement | §12.3 | CLAUDE.md §1.4 |
| Tiered oracle (1 gold / 2 exec / 3 fenced) | §12.3 | — |
| SBOM carries no CVE | §8.2 | Doc 9 (bridge), Doc 5 (reference) |
| Rejection → regression corpus | §12.2 | Doc 2 RejectedCandidate, Doc 13 L3 |
| Invariant bindings (REACH-POS/NEG, BRIDGE) | §8.2 | Doc 1 §10, Doc 12 |

---

*End Doc 11. The fixtures are the ground truth; the next document, Doc 12, is the gate that loads them and turns "expected vs actual" into a pass/fail signal the loop (Doc 13) runs against — and it is built to actually execute.*
