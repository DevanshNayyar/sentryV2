# Doc 10 — Secret & Config Collectors

| Field | Value |
|---|---|
| **Document** | 10 — Secret & Config Collectors |
| **Tier** | 2 — Collectors |
| **Status** | DRAFT FOR REVIEW |
| **Conforms upward to** | Docs 1–7 (1–3 LOCKED) |
| **Companion file** | `collectors/secret_config.py` |
| **Verified** | P6 — both polarities + in-graph round-trip for every capability, gated this session (see §3): secret (AWS key + GitHub PAT; raw value **never stored**, falsified) and config (`ConfigItem`, exact-key) collectors, plus a Tier 3 fenced corpus |
| **Built in** | Phase P6 (breadth) |
| **Repo path** | `docs/contracts/10_SECRET_CONFIG_COLLECTORS.md` |

> **How Claude Code must use this document.** These are breadth collectors — not on the flagship reachability path. They exist to prove the schema and framework carry **finding types beyond reachability**, so they are built in P6, after the flagship is proven (P5). The one hard rule: a secret's **raw value is never stored** — only a non-reversible fingerprint, plus its location.

---

## 1. What they do

- **Secret collector** — detects credential-shaped strings by **seeded pattern** (an AWS access-key id; a GitHub personal access token) and emits `Secret` nodes keyed by `(scan_id, fingerprint, location)`. More patterns slot in behind the same emit path.
- **Config collector** — emits `ConfigItem` nodes for security-relevant settings, matched by **exact key name** against a seeded set, keyed by `(scan_id, resource_path)` with `key`/`value` and `provenance=declared`. It records the setting as a **fact**; it never judges the value dangerous (that is a verdict, Doc 20 — the Wall).

Both are framework subclasses (Doc 7), so every record they emit is schema-validated before it can become a write, and both are partition-stamped and provenance-tagged like any other collector.

## 2. The secret safety rule (non-negotiable)

A `Secret` node stores a **non-reversible `fingerprint`** (a SHA-256 of the value) and the `location` — **never the raw secret value**. The value is hashed and discarded; only the fingerprint persists, which is enough to key, deduplicate, and report the secret without ever holding it in the graph. Storing the plaintext would turn the security graph into a secret store — the opposite of the point.

## 3. Verified this session (P6)

Built and gated this session — **both polarities for every capability** (CLAUDE.md §1.4), each run with pasted output, the asserted fact falsified (RED) then restored (GREEN). Tests live in `tests/test_collectors.py`; the `-m neo4j` round-trips run against the provisioned `infra/` stack as `collector_role`.

**Secret collector**
- **FIRE / safety:** the planted AWS example key is detected (`Secret`, `kind=aws_access_key_id`) and the **raw value appears nowhere** in the emitted record — only its `fingerprint`. *Falsified:* storing the raw value turns the test red.
- **SILENT:** `fixtures/secret_sample/clean_config.py` — credential-adjacent but secret-free — emits **zero** `Secret` nodes, silent for the right reason (near-misses present). *Falsified:* planting a key turns it red.
- **Breadth:** a second seeded pattern, the GitHub PAT (`ghp_…`), with its own FIRE + SILENT fixtures. *Both falsified.*
- **In-graph round-trip** (`-m neo4j`): each `Secret` reads back from `sentry-system` by NODE KEY with `fingerprint/location/kind/provenance/scan_id` intact, the **raw value is absent in the graph too**, and a re-write does not duplicate. *Falsified:* the raw value reaching the graph turns it red.

**Config collector**
- **FIRE:** a declared `key = value` manifest (`fixtures/config_sample/insecure_app.conf`) with seeded keys emits exactly those `ConfigItem` facts (`provenance=declared`), driven by `expected.json`.
- **SILENT:** a config-adjacent manifest with no seeded key emits **zero** `ConfigItem`, silent for the right reason (exact-key match rejects near-misses like `debug_color`). *Both falsified.*
- **In-graph round-trip** (`-m neo4j`): each `ConfigItem` reads back by NODE KEY with `key/value/provenance/scan_id` intact; idempotent re-write.

**Tier 3 fenced corpus** (`fixtures/corpus/`, `test_collectors_match_expected_over_corpus`) — a small labeled set (AWS secret, GitHub secret, clean code, insecure config, safe config) where collector emissions match `expected.json` at larger N: known-bad samples emit exactly the labeled facts, clean samples stay silent. *Falsified:* planting a secret in a clean sample turns it red.

**The Wall held throughout:** these collectors only ever emit `Secret` / `ConfigItem` **facts** — no `Finding` is written and no "dangerous/vulnerable" judgement is made. That classification is a verdict (Doc 20), not the collector's job.

## 4. Phase mapping

Built in **P6** (breadth), after the flagship is proven (P5). Each additional finding type (more secret kinds, more config rules, more languages/CWEs) arrives with its own both-polarity fixture (Doc 11) — breadth never precedes the narrow proof.

## Downstream / Forward
- **Consumed by (downstream):** secret/config verdict queries (their own finding types) in the control plane; the narrator surfaces them; triage disposes them like any finding.
- **Seams kept open (Doc 18):** **F** — fact-writers only, never `Finding`s; **E** — MERGE-by-key for incremental update; **B** — partition-keyed for the event axis. The secret fingerprint approach is forward-safe: runtime-discovered secrets (v3) use the same non-reversible fingerprint.
- **v2 leaves empty / v3–v4 fills:** the detector pattern set grows; runtime config drift (v3) extends `ConfigItem`; nothing about the storage model changes.

---

*End Doc 10. With Docs 7–10, the collector tier is specified and the gold-case collectors are implemented and verified: the framework enforces conformance, the CPG adapter produces the reachable code region (both polarities), the dependency collector builds the mandatory bridge, and the secret collector proves a non-reachability finding type while never storing a secret. Next: the support tier — the reference library (Doc 14) and skills library (Doc 15) — then the documentation index (Doc 19) last.*
