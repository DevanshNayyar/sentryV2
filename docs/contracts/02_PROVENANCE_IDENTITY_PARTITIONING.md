# Doc 2 — Provenance, Identity & Partitioning Specification

| Field | Value |
|---|---|
| **Document** | 02 — Provenance, Identity & Partitioning Specification |
| **Tier** | 0 — Contracts (freeze second) |
| **Status** | DRAFT FOR REVIEW |
| **Conforms upward to** | `SENTRY_V2_DESIGN.md` (§1.4, §5.6–5.7, §8.6, §11.3, §12.4), `SENTRY_V2_ARCHITECTURE.md` (Part A access matrix, Part B identity) |
| **Depends on** | Doc 1 (vocabulary), `schema/schema.json` |
| **Enforced by** | `NODE KEY` + existence constraints (Doc 3); the verification harness (Doc 12) |
| **Repo path** | `docs/contracts/02_PROVENANCE_IDENTITY_PARTITIONING.md` |

> **How Claude Code must use this document.** Doc 1 says *what* nodes and edges exist. This document says *how to tag them, how to identify them, and how to keep scans from colliding* — the three rules that make the verdict trustworthy and reproducible. Every write a collector performs must satisfy all three (provenance, identity, partition) or it is a defect. These rules are partly enforced by the database (Doc 3) and partly by the gate (Doc 12); both layers are required.

---

## 1. Why these three rules sit together

The verdict is "deterministic given the facts in the graph" (Design §1.4). That promise only holds if three things are true of every fact:

1. **Provenance** — we know *how strongly* the fact was established, and the verdict reads that strength.
2. **Identity** — the same real-world thing is the same node across collectors and across re-scans, so MERGE is idempotent and the join connects.
3. **Partitioning** — one scan's facts cannot corrupt another's, and a verdict can be reproduced exactly as it ran.

Drop any one and the determinism claim becomes false: without provenance an inferred edge is weighed like a proven one; without identity the bridge join silently misses; without partitioning scan #2 overwrites scan #1. This document specifies all three precisely.

---

## 2. Provenance

### 2.1 The four values (LOCKED)

Every node and every relationship carries exactly one `provenance` value (Design §5.7). Strength order: `proven` > `declared` > `inferred`. `human` is an asserted fact, handled separately (§2.4).

| Value | Means | Canonical examples |
|---|---|---|
| `proven` | Deterministic analysis, no inference. | Statically-dispatched `RESOLVES_TO`; exact `purl↔CPE` `MATCHES_CPE`; a `CpgMethod` from a resolved AST. |
| `declared` | Asserted by an authoritative artifact the target provides. | A `Dependency` from a lockfile/SBOM; an `EXPORTS_MODULE` edge backed by package metadata; the structured reference spine (NVD/MITRE mappings). |
| `inferred` | Heuristic / best-effort / non-exact. | A dynamically-dispatched `RESOLVES_TO`; an `EXPORTS_MODULE` edge guessed without metadata; any `ExtractedEntity` (NLP). |
| `human` | Asserted or corrected by a person (or the model on their behalf). | A triage correction; a manually-confirmed entry point. Carries actor/time/reason; migrated forward (§7). |

The allowed provenance values per label/edge are constrained in `schema.json` (`provenance_allowed`). A write outside the allowed set is a defect.

### 2.2 Provenance is on edges too, not just nodes (LOCKED)

A common and dangerous shortcut is to tag only nodes. The reachability path is made of **edges** (`ENTERS_AT`, `CONTAINS_CALL`, `RESOLVES_TO`, `EXPORTS_MODULE`), and the honesty of a finding lives in those edges — a path that crosses one dynamically-dispatched call is exactly as uncertain as that call. Therefore `provenance` is mandatory on every relationship (`INV-PROV-REL`), and the confidence rule (§3) reads edge provenance along the path.

### 2.3 Provenance is set by the collector at write time, never added later

A collector that writes a fact assigns its provenance in the same write. There is no "tag provenance afterwards" pass — that would mean a window in which untagged facts exist, and the existence constraint (Doc 3) would reject them anyway. The provenance of derived edges follows fixed rules (the dispatch rule, the bridge rule below); it is never a judgement call made by a model (that would breach the Wall).

### 2.4 `human` provenance and the honesty chain

When a human (or the model acting on a human's behalf) edits a fact, the edit is written with `provenance: human`, recording who/what/when/why (Design §11.3). A finding resting on a human-asserted fact is labelled as such by the same confidence rule that handles inferred/composed evidence — it is not silently promoted to certainty. This preserves the honest-framing requirement through triage.

### 2.5 Fixed provenance-derivation rules (the only "automatic" provenance)

These are deterministic and belong in the adapters/collectors, not in any model:

- **Dispatch rule:** `RESOLVES_TO.provenance = proven if CpgCall.dispatch == STATIC_DISPATCH else inferred`.
- **Bridge rule:** `EXPORTS_MODULE.provenance = declared if the package's own metadata declares the module, else inferred` (Design §5.6.1).
- **Identifier-match rule:** `MATCHES_CPE.provenance = proven` (it is an exact identifier equality, no inference).
- **Reference-spine rule:** structured NVD/MITRE mappings are `declared`; NLP-extracted entities are `inferred` (Design §7.2).

## 3. The confidence model (how provenance becomes load-bearing)

### 3.1 Weakest-edge cap (LOCKED)

A finding's confidence is **capped by the weakest provenance on its evidence path** (Design §8.6). Concretely, for the flagship path the evidence path is the chain of edges from the exposed `EntryPoint` to the vulnerable `CpgMethod`, plus the `EXPORTS_MODULE` bridge and the `MATCHES_CPE`/`IS_INSTANCE_OF` joins. Define a path's provenance as the minimum (weakest) provenance over all its edges:

```
path_provenance = min_strength( provenance(e) for e in evidence_path )
```

- If **every** edge on the path is `proven` (and the joins are `proven`/`declared`), the finding is **strict**.
- If **any** edge is `inferred`, the finding is **provisional** — it may still fire, but it is labelled provisional and never presented as certainty.
- `human` edges are surfaced explicitly (the finding rests partly on a human assertion).

This is why a single dynamically-dispatched call on the path, or an inferred bridge edge, downgrades the whole finding: the chain is only as strong as its weakest link, and the verdict says so.

### 3.2 Strict vs provisional query forms (LOCKED)

The verdict query (control plane) comes in two version-controlled forms over the same shapes:

- **Strict form** — traverses only `proven`/`declared` edges. Fires only when the path is fully proven. Zero inferred-edge tolerance.
- **Provisional form** — permits `inferred` edges on the path, and stamps the resulting `Finding.confidence = provisional`.

Both forms read the same graph; they differ only in which provenance values they admit. This document fixes the *contract* (the two forms exist, provisional implies an inferred edge on the path, `Finding.confidence` records which form fired); the queries themselves live in the control-plane build. The data plane's obligation is to make this decidable: provenance on every edge, accurately derived.

### 3.3 Confidence is not a number the model picks

`Finding.confidence ∈ {strict, provisional}` is a deterministic function of edge provenance along the path — computed by the query, never chosen by a model. (Severity, separately, comes from the reference graph's CVSS, also deterministic.) The model narrates the finding afterward; it does not set its confidence. (The Wall, Architecture A-A1.)

## 4. Partitioning

### 4.1 Every element is partitioned by scan identity (LOCKED)

Each system-graph node and relationship carries a `scan_id` partition property (and `commit_sha` where a commit applies). A scan reads and writes only its own `scan_id` partition (Design §12.4). This makes "reproduce scan X" mean exactly "read partition X", and guarantees one scan's triage cannot corrupt another scan's record.

### 4.2 The reference graph is partitioned by snapshot, not scan

Reference nodes carry `snapshot_id` instead of `scan_id`. The reference graph is read-only to scans; it is partitioned by immutable snapshot so a verdict can pin to the exact state of canon it joined against (§6).

### 4.3 Isolation rule

- A collector run for scan `S` writes only `scan_id = S`.
- A verdict for scan `S` reads `scan_id = S` from `system` and `snapshot_id = (S's pinned snapshot)` from `reference`.
- No query mixes partitions except the deliberate carry-forward migration (§7), which is the one sanctioned cross-partition write.

### 4.4 Why partition by property and not by database (per scan)

There is one `system` database; individual scans are partitions *within* it (by `scan_id`), not separate databases. (The three *stores* — system/reference/version — are separate databases; that is a different axis. See Doc 3 §3.) Per-scan database creation would not scale to the v4 event load and would break the version store's cross-scan delta queries. Partition-by-property with `NODE KEY` on `(scan_id, …)` gives isolation and index-seekable per-scan reads without a database per scan.

## 5. Identity

### 5.1 NODE KEY is the identity mechanism (LOCKED — Enterprise)

Identity is enforced by `NODE KEY` constraints: a declared constraint that guarantees the key properties are **present** and their combination is **unique** (Doc 3 provisions them). This is why we run Enterprise — `NODE KEY` and property-existence constraints are Enterprise-only, and they let the database, not just the gate, enforce identity and partitioning.

### 5.2 Natural-identity nodes

Where a node has a real-world unique name, its key is that name plus the partition key (see Doc 1 §3 and `schema.json`). MERGE-on-key makes re-ingestion idempotent: re-scanning the same `purl` under the same `scan_id` MERGEs onto the same `Dependency` rather than duplicating it. This is also what lets two different collectors (the SBOM collector and the code analyzer) converge on the same node — provided their keys agree, which for the dependency↔code join they provably do **not** without the bridge (§5.4).

### 5.3 Synthesized `uid` for structural nodes (the deterministic formula)

CPG structural nodes (`CpgCall`, `CpgFile`, `EntryPoint`, `Finding`, …) have no stable global name, so the adapter computes a deterministic `uid`:

```
uid = sha1( scan_id || '|' || cpg_type || '|' || file_path || '|' || line || '|' || column || '|' || code )
```

Properties of this formula that matter:

- **Deterministic** — same normalized source ⇒ same `uid`, so re-scanning unchanged code MERGEs onto the same node (no duplication, clean deltas).
- **Scan-scoped** — `scan_id` is in the hash, so the same code in two scans yields two nodes (correct: they belong to different partitions).
- **Position-sensitive** — `file/line/column/code` distinguish two otherwise-identical call sites.
- **Never random** — a random id would duplicate nodes on every re-scan and destroy the version store's delta logic.

The `uid` is computed by the adapter during normalization (Doc 8), before write. It is part of the `NODE KEY` `(scan_id, uid)`.

### 5.4 The package↔module identity gap and the bridge (LOCKED)

MERGE-on-identity assumes keys match across collectors. For the dependency↔code join they do not: the SBOM collector keys a package by `purl` (`pkg:pypi/pyyaml`), while the code analyzer sees only the in-code import name (`yaml`). Different strings. Without a bridge edge the `Dependency` node and the CPG code never structurally connect, and the flagship verdict returns zero rows — on the gold case itself.

Therefore identity across this gap is established by an **explicit edge**, not by assuming string equality:

```
(:Dependency {purl})-[:EXPORTS_MODULE]->(:CpgModule {import_name})
```

sourced from a per-ecosystem translation table (Doc 9). Where the package metadata declares its modules, the edge is `provenance: declared`; where inferred, `provenance: inferred` and the finding is capped at `provisional` (§3). This edge is built **before** the flagship join is proven (Design §5.6.1) — a reachability proof that skips it fails mysteriously with zero rows.

## 6. Snapshot pinning and reproducibility

### 6.1 The definition of reproducible

Reproducible has a precise meaning here (Design §1.4): a verdict is deterministic **given the system graph partition and the reference snapshot it pinned to**. The reference graph drifts (new CVEs, rewritten descriptions, upgraded extraction model), so reproducibility is defined against the *pinned snapshot*, not current canon.

### 6.2 The pinning mechanism

- The reference graph is versioned as immutable `Snapshot`s, each with a stable `snapshot_id` and timestamp; prior snapshots are never mutated.
- Every `Finding` records `reference_snapshot_id` (the snapshot it joined against), and `INV-PIN` asserts that snapshot exists.
- Reproducing scan `S` re-runs the verdict against `S`'s pinned snapshot, not against current canon.
- Upgrading the NLP extraction model produces a **new snapshot** (a snapshot boundary), never a silent rewrite of an existing one — so the structured-spine-vs-enrichment distinction stays stable within a snapshot (Design §7.2).

## 7. Human-fact carry-forward (the one sanctioned cross-partition write)

Scan isolation (§4) and human edits (§2.4) collide unless handled explicitly: if a human alters a node in place they corrupt the historical record of that scan; if re-scans silently drop human facts, prior human judgement is lost on every commit. Two rules resolve both (Design §12.4):

1. **Triage writes to the scan-under-review's partition**, never to a shared mutable graph. "Reproduce scan X" stays "read partition X" even after a human touched it, because the human write carries `scan_id = X` and `provenance: human`.
2. **Human facts carry forward by explicit migration, not by accident.** When a new commit triggers a new scan, `provenance: human` facts from the prior scan are neither silently dropped nor silently inherited. A migration step re-attaches each human fact to the corresponding node in the new partition **if that node still exists and is unchanged**; where the underlying code changed, the human fact is **flagged stale and surfaced for re-confirmation**, never blindly reapplied.

The migration is performed by `migration_role` (Doc 3), the only writer besides collectors with access to the `system` database, and it is the single legitimate cross-partition operation in the system.

## 8. The access matrix (the Wall, as data)

Provenance/identity/partitioning are enforced not only by constraints and the gate but by **who is allowed to write what** (Architecture, Part A access matrix). This is the database-privilege layer of the Wall; the full RBAC role definitions are in Doc 3. The contract:

| Store | Written by | NEVER written by |
|---|---|---|
| `system` (live graph) | `collector_role`, `migration_role` (human-fact carry-forward) | any LLM/narrator role, `verdict_role` |
| `reference` (canon) | `reference_refresh_role` only | any scan, any collector |
| `version` (deltas, rejections, metadata) | `memory_role` (at scan end) | collectors during a scan |

`Finding` nodes are the exception that proves the rule: they are written into `system` by the **verdict query** (control plane) inside a composite transaction — a read-many/write-one operation — and never by a model. The narrator reads finished `Finding`s and fills `summary`; it has no write grant to any store (Doc 3 `narrator_role`). Any unlisted write is an architecture defect.

## 9. What the gate checks (semantics layer)

Beyond Doc 1's structural invariants, the gate asserts the semantics here:

- Provenance present and in-enum on every node (`INV-PROV-NODE`) and edge (`INV-PROV-REL`), and within `provenance_allowed` for the label/edge.
- Partition keys present (`INV-PART-SYS`, `INV-PART-REF`); `NODE KEY` uniqueness holds (the database rejects violations; a test attempts a duplicate and expects failure).
- Derivation rules hold on the gold fixture: a dynamically-dispatched call yields an `inferred` `RESOLVES_TO`; a metadata-backed bridge yields a `declared` `EXPORTS_MODULE`.
- Confidence: on the vulnerable fixture the strict form's firing implies a fully-proven path; introducing a dynamic dispatch flips the finding to `provisional`.
- Pinning (`INV-PIN`) and the RBAC Wall (`INV-RBAC-WALL`).

As in Doc 1: these prove the *rules* are obeyed, not that the *facts* are true. The both-polarity oracle (Doc 11) is what catches a valid-but-false fact. Both layers stay — this is the v1 anti-hallucination discipline, not a resource question.

## 10. Crosswalk to the authorities

| This document | Design | Architecture |
|---|---|---|
| Four-value provenance, load-bearing | §5.7, §8.6 | A-(access matrix) |
| Weakest-edge confidence cap | §8.6 | A-C5.2 |
| Strict vs provisional forms | §8.6 | A-C |
| Scan partitioning / isolation | §12.4 | A-C |
| Synthesized identity / bridge | §5.6, §5.6.1 | A-B5 |
| Snapshot pinning / reproducibility | §1.4, §7.2 | A-C |
| Human carry-forward migration | §11.3, §12.4 | A-C |
| Access matrix (Wall as data) | §3.x | A-A1, A-(access matrix) |

---

*End Doc 2. These semantics are referenced by every collector and the verdict layer. Doc 3 provisions the engine that enforces identity (`NODE KEY`), key-presence/provenance-presence (existence constraints), store isolation (separate databases), the cross-store join (composite database), and the access matrix (RBAC roles) — the Wall at the privilege layer.*
