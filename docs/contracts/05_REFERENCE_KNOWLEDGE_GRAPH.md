# Doc 5 — Reference Knowledge Graph

| Field | Value |
|---|---|
| **Document** | 05 — Reference Knowledge Graph |
| **Tier** | 1 — Stores |
| **Status** | DRAFT FOR REVIEW |
| **Conforms upward to** | Docs 1–3 (LOCKED), `SENTRY_V2_DESIGN.md` §7.2 |
| **Companion files** | `stores/reference/load_snapshot.cypher` (gold seed), `stores/reference/read_queries.cypher` |
| **Built in** | Phase P1 (gold snapshot) |
| **Repo path** | `docs/contracts/05_REFERENCE_KNOWLEDGE_GRAPH.md` |

> **How Claude Code must use this document.** This is the immutable canon — the right side of the dual-graph join. The physical database is `sentry-reference` (Doc 3), writable only by `reference_refresh_role`. A scan never writes here. Every node carries a `snapshot_id`; every verdict pins to one. P1 seeds the minimal gold snapshot (`load_snapshot.cypher`) so the flagship join has a right side; production builds the full canon from NVD/MITRE the same way.

---

## 1. What this store is

The reference knowledge graph is the security canon: which CVEs exist, which weakness classes (CWE) and products (CPE) they map to, and how severe they are (CVSS) — plus an NLP-enrichment layer over the unstructured text. It is built once and refreshed as **immutable snapshots**. It does not change during a scan; it is the half of the join a scan reads but never writes.

## 2. What it owns (from the frozen schema)

| Layer | Nodes | Edges |
|---|---|---|
| Structured spine — CVE spine (`declared`) | `Cve`, `Cwe`, `Cpe`, `Cvss` | `HAS_WEAKNESS`, `AFFECTS`, `HAS_SCORE`, `CWE_CHILD_OF` |
| Structured spine — purl-native (`declared`) | `OsvVuln`, `AffectedRange` | `AFFECTS_RANGE`, `ALIASES_CVE` |
| NLP enrichment (`inferred`) | `ExtractedEntity` | `ENRICHES` |

The **structured-spine vs nlp-enrichment split is mandatory** (Doc 1 §7): the two never share a label, so a consumer always knows which reference facts are exact (`declared`) and which are extracted (`inferred`). `Cvss` is a separate node because one CVE carries multiple CVSS versions.

The structured spine has two sublayers, both `declared`. The **CVE spine** (`Cve`/`Cwe`/`Cpe`/`Cvss`) is the NVD/MITRE join the gold seed loads. The **purl-native** sublayer (`OsvVuln`/`AffectedRange`, schema draft.3) carries OSV/GHSA records keyed by ecosystem + package + version range, so a `Dependency` joins by its own purl instead of the error-prone purl→cpe23 mapping; `ALIASES_CVE` ties each OSV record back to the CVE spine so CWE/CVSS still attach. It is the reference-side target of the cross-store `MATCHES_PURL` join (the verdict writes that edge, like `MATCHES_CPE`; Doc 4). The purl-native loader is a **later unit** — the P1 gold seed below is CVE-spine only, and the purl gate `G-GRAPH-PURL-MATCH` stays skipped until that loader populates `osv_record.json`.

## 3. Sources and the build

The structured spine is built from authoritative feeds: **NVD API 2.0** (not the legacy v1.0 feeds) for CVE → CWE → CPE and CVSS; **MITRE** for the CWE hierarchy; **OSV / GitHub Advisory** for the purl-native `OsvVuln`/`AffectedRange` sublayer (affected package + version ranges); enriched with **CISA KEV** (`is_kev`, `kev_date` on `Cve`) and **EPSS** (`epss_score`, `epss_percentile`) for exploitability. The NLP layer extracts entities/relations from CVE/CWE description text into `ExtractedEntity` (`provenance = inferred`), recording `extraction_model_version` on every extracted node.

`stores/reference/load_snapshot.cypher` is the **P1 gold seed**: the coherent `CVE-2020-14343` chain (`→HAS_WEAKNESS→ CWE-502`, `→AFFECTS→ Cpe(pyyaml 5.3.1)`, `→HAS_SCORE→ Cvss 9.8 CRITICAL`), structured-spine only. It is the right side of the flagship join.

## 4. The write contract

Written only by `reference_refresh_role` (Doc 3 §7). Every node carries `snapshot_id` and `reference_layer`; spine nodes are `provenance = declared`, NLP nodes `provenance = inferred`. Writes are idempotent MERGE-on-NODE-KEY within a snapshot. A snapshot, once created, is **immutable** — never mutated in place.

## 5. The read contract

`stores/reference/read_queries.cypher` exposes the join targets the control plane reaches across the composite, snapshot-scoped and read-only:

- **R1 — CPE by exact identifier:** the structured target a `Dependency` purl matches via `MATCHES_CPE` (`proven`, no NLP).
- **R2 — CVEs affecting a product, with severity:** the vulnerability side of the join (KEV/EPSS/CVSS/CWE in one read).
- **R3 — CWE by id:** the weakness-class target a `Finding` reaches via `IS_INSTANCE_OF`.
- **R4 — NLP enrichment for a CVE:** kept clearly in the `inferred` layer, never mixed with the spine.

## 6. Snapshots, pinning, and reproducibility

Reproducibility is defined against the **pinned snapshot**, not current canon (Doc 2 §6): every `Finding` records the `reference_snapshot_id` it joined against, and a historical scan re-runs against that exact snapshot. The authoritative `Snapshot` metadata node (created_at, `extraction_model_version`) lives in the **version store** (Doc 6); reference nodes carry the matching `snapshot_id`. An NLP-model upgrade is a **new snapshot boundary**, never a silent rewrite — so the spine-vs-enrichment distinction stays stable within a snapshot.

## 7. Phase mapping

Built in **P1** (gold snapshot). The flagship verdict (P5) joins to it. Full-canon refresh runs on its own cadence, independent of any scan.

## Downstream / Forward
- **Consumed by (downstream):** every control-plane verdict query joins to this graph (CPE-by-identifier, CVE-affects, CWE-by-id, severity) across the composite (Doc 20 §3); the narrator surfaces CVE/CVSS detail from finished findings.
- **Seams kept open (Doc 18):** **D** — the snapshot mechanism (immutable + `snapshot_id` pin) is unchanged when v3 snapshots faster for live KEV/EPSS feeds; only cadence rises, never in-place mutation; **C** — the `declared`/`inferred` layer split and provenance machinery accept v3 runtime-sourced reference signals through the §9 enum extension without restructuring.
- **v2 leaves empty / v3–v4 fills:** snapshot cadence is configurable (daily seed now, near-real-time later); the NLP-enrichment layer is present and isolated, ready to grow.

---

*End Doc 5. The reference graph is the immutable half of the join; its `Snapshot` metadata is recorded in the version store. Doc 6 specifies that store — scans, snapshots, deltas, and the rejection corpus.*
