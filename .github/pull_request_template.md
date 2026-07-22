<!--
Sentry v2 PR checklist — mirrors the gate-closing ritual (CLAUDE.md §1).
A phase is done only when its gate RAN, is GREEN, and the human approved.
"Should pass" is not "passed." Paste real output from THIS run.
-->

## What gate does this change make pass?

<!-- Name the gate(s): e.g. G-GRAPH-PROVENANCE / nodb-gate / graph-gate. -->

## Build-loop discipline

- [ ] **Gate named** above (the `G-*` id and/or the `nodb-gate` / `graph-gate` check).
- [ ] **RED → GREEN pasted** — the gate observed failing on a known-bad fixture (or pre-change), then passing after the change. Both polarities where the feature claims a verdict (known-bad FIRES, known-safe stays SILENT). Output from THIS run, not "should pass".
- [ ] **Schema conformance** — only labels/edges/properties declared in `schema/schema.json` are written; provenance + identity + partition set at write time (CLAUDE.md §2–§3). No silent schema widening.
- [ ] **No gate / fixture / contract weakened** to get green. The gate is fixed; the code changed.
- [ ] **`build_plan.yaml` `current_phase`** will be advanced only AFTER this is green AND I approve (not in this PR unless this PR is that approval). Approval is the human's, never the agent's.

## Gate output (paste)

```
# pytest output here — the RED, then the GREEN.
```

## Notes / risks / dead-ends

<!-- Surface uncertainty. A flagged unknown beats a confident guess. -->

---
CI runs `nodb-gate` (always) and `graph-gate` (infra/ up) on this PR. Both must be
green before merge. CI never self-merges — merge is my call once checks are green.
