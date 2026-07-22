# Doc 14 — Reference Library (the scout loop)

| Field | Value |
|---|---|
| **Document** | 14 — Reference Library (scout loop) |
| **Tier** | 4 — Execution |
| **Status** | DRAFT FOR REVIEW |
| **Conforms upward to** | `SENTRY_V2_DESIGN.md` (§12.5 reuse-before-rewrite), `CLAUDE.md` (Doc 16 §6) |
| **Depends on** | Doc 12 (the gate adapted sources must pass), Doc 15 (the skill each card maps to) |
| **Companion files** | `references/REFERENCES.md` (index), `references/cards/*.md` (gated by `tests/test_reference_cards.py`) |
| **Built in** | Phase P6 (consulted throughout via L4) |
| **Repo path** | `docs/process/14_REFERENCE_LIBRARY.md` |

> **How Claude Code must use this document.** Before writing a collector or query from scratch, consult the reference library (the L4 scout step inside L1). Find the closest vetted prior art, adapt it to the canonical schema, then pass the **same gate** any hand-written code passes. License is mandatory metadata: a source with no recorded license is `blocked` and must not be used.

---

## 1. What it is

The reference library maps each build task to **vetted prior art** — doc citations (R1–R52) and licensed open-source projects — so the build reuses proven approaches instead of re-deriving them. It is the standing input to the loop's L4 scout step (Doc 13 §2): consult the library, adapt the closest match, prove it against the gate.

Reuse never lowers the bar. An adapted source clears the **identical** gate (Doc 12) as hand-written code: schema conformance, provenance rules, and both-polarity fixtures. Adaptation means normalizing the source's output to the canonical schema (Doc 1 L2), not importing its vocabulary.

## 2. The card format (gated)

Each entry is a card in `references/cards/<id>.md` with YAML frontmatter. The required fields — enforced by `tests/test_reference_cards.py` — are:

| Field | Meaning |
|---|---|
| `id` | Stable card identifier. |
| `license` | **Mandatory.** The source's license. No license recorded → must not be used. |
| `sources` | URLs / repos the prior art comes from. |
| `doc_refs` | Which Sentry docs the card serves. |
| `status` | `vetted` (usable) or `blocked-*` (unusable until resolved). |
| `gap_addressed` | The build task this prior art covers. |
| `verify_cmd` | The gate command that proves an adaptation works. |

## 3. The license rule (load-bearing)

License is not optional metadata. The rule is fixed: **no license recorded → do not use.** A card whose license is `UNVERIFIED` MUST carry a `blocked-*` status and may not be adapted until the license is confirmed and recorded. `test_reference_cards.py` asserts exactly this: every card records a license, and any unverified license forces a blocked status. This keeps an unlicensed dependency from silently entering a production system.

## 4. The scout loop (L4)

Inside an L1 generate step, before writing from scratch:

1. **Scout** — find the closest card for the current gap (`references/REFERENCES.md` is the index).
2. **Check license** — if `blocked-*`, do not use it; fall back to hand-writing or resolve the license first.
3. **Adapt** — normalize the source's output to the canonical schema; preserve original constructs only in traceability fields (`cpg_type`).
4. **Prove** — run the card's `verify_cmd`; the adaptation is accepted only when that gate is green, both polarities included.

## 5. Crosswalk

| This document | Design | Other docs |
|---|---|---|
| Reuse vetted prior art before rewrite | §12.5 | CLAUDE.md §6, Doc 13 (L4) |
| Adapted source passes the same gate | §12.2 | Doc 12 |
| License mandatory | §12.5 | `tests/test_reference_cards.py` |
| Card → skill mapping | §12.5 | Doc 15 |

---

*End Doc 14. The library says what to reuse; Doc 15 (the skills library) holds the procedural how-to for the recurring jobs — each skill tied to the gate that proves it.*
