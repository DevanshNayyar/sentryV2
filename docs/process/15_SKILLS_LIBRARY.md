# Doc 15 — Skills Library

| Field | Value |
|---|---|
| **Document** | 15 — Skills Library |
| **Tier** | 4 — Execution |
| **Status** | DRAFT FOR REVIEW |
| **Conforms upward to** | `CLAUDE.md` (Doc 16 §6), `SENTRY_V2_DESIGN.md` §12.5 |
| **Companion files** | `skills/<name>/SKILL.md` (×9) |
| **Verified** | skills-library gate green (all 9 present, required sections, each names a gate) this session |
| **Repo path** | `docs/process/15_SKILLS_LIBRARY.md` |

> **How Claude Code must use this document.** When a recurring job comes up (normalizing a CPG, building the bridge, ingesting into Neo4j, enforcing provenance, …), follow the relevant `SKILL.md` rather than re-deriving the procedure. Skills load automatically every loop iteration (Doc 13 — never `--bare`). Each skill names the **gate it must pass**, so following it leads to a green gate, not just a plausible result.

---

## 1. What it is

The skills library is the procedural memory of the build: one `SKILL.md` per recurring job, each a short, imperative how-to that ties to a gate and to the reference cards (Doc 14) it draws on. Skills are the *how*; the contracts (Docs 1–3) are the *what/why*; the reference library (Doc 14) is the *what to reuse*. Together they let a fresh loop iteration do correct work without re-discovering the procedure.

## 2. Skill structure

Every `SKILL.md` carries the same sections (enforced by `test_skills_library.py`):

- **When to use** — the trigger.
- **Gate it must pass** — the Doc 12 gate / selector that proves the job was done right.
- **References** — the Doc 14 cards / R-citations it draws on.
- **Procedure** — the imperative steps.
- **Pitfalls** — the specific ways this job goes wrong (and what to do instead).

## 3. The nine skills

| Skill | Covers | Gate |
|---|---|---|
| `cpg-adapter-normalization` | normalize a CPG frontend to canonical labels; dispatch→provenance | G-FIXTURE-POLARITY + G-GRAPH-PROVENANCE |
| `purl-module-bridge` | build the mandatory `EXPORTS_MODULE` bridge | G-GRAPH-BRIDGE |
| `neo4j-ingestion` | idempotent MERGE-on-NODE-KEY writes into `sentry-system` | G-GRAPH-PROVENANCE + G-GRAPH-PARTITION |
| `provenance-enforcement` | set provenance by the fixed rules; edges too | framework validator + G-GRAPH-PROVENANCE |
| `reference-graph-build` | build/refresh an immutable canon snapshot | G-GRAPH-PROVENANCE + G-GRAPH-PARTITION |
| `version-store-delta` | append-only deltas + rejection→regression pipeline | INV-PIN (cross-store) |
| `dataplane-collector-verification` | both-polarity proving + run the gate | the capability's gate |
| `loop-harness` | run a phase as a bounded externally-stateful loop | the phase's gate selector |
| `docker-graph-env` | bring up / verify the Neo4j environment | Phase-0 smoke + G-RBAC-WALL |

These cover every recurring data-plane job. Each encodes the pitfalls that the methodology exists to prevent (raw vendor labels, `purl==import_name`, random ids, tagging only nodes, mutating canon, positive-only fixtures, `--bare`, the reserved `system` name).

## 4. How skills relate to the loop and the reference library

- **Loop (Doc 13):** skills auto-load every iteration (no `--bare`), so a fresh session follows the vetted procedure without being re-taught. The `loop-harness` skill is itself how the loop is run.
- **Reference library (Doc 14):** a skill's **References** line points to the cards it draws on; the scout loop (L4) and the skills library are two halves of "reuse the vetted approach."
- **Gate (Doc 12):** every skill names its gate, so "did I do this right?" always has a binary answer.

## 5. Verified this session

`test_skills_library.py` (no database): all nine canonical skills are present as `SKILL.md`; every skill has the required sections (When to use / Gate / Procedure / Pitfalls); and every skill names a gate. Green. The skills library is tied to the build the same way the gate registry (Doc 12) and build plan (Doc 17) are — you cannot drop or hollow out a skill without the gate noticing.

## Downstream / Forward
- **Consumed by (downstream):** every loop iteration (Doc 13) and every component build (Docs 4–10); a builder follows the relevant skill.
- **Seams kept open (Doc 18):** the library grows with the system — v3/v4 add runtime-collection and tracing skills behind the same `SKILL.md` structure and the same gate-naming requirement; nothing about how a skill is written or checked changes.

---

*End Doc 15. With Docs 14 and 15, the support tier is complete: the reference library says what vetted prior art to reuse (under mandatory license), and the skills library captures the procedure for each recurring job (under a named gate). One document remains — Doc 19, the documentation index and glossary, built last to tie the whole set together.*
