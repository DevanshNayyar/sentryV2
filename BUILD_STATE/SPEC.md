# BUILD_STATE/SPEC.md — the frozen sources of truth

**Single writer: the Lead Manager.** This file is a pointer, not a copy. Agents read
the referenced artifacts directly; this just names what is authoritative and in what
priority. When any of these conflict with an agent's instinct, the artifact wins.

## Priority order (highest first)
1. **`CLAUDE.md`** — the operating contract. §0 the Wall > §1 build-loop discipline >
   §2 schema conformance > rest. Non-negotiable.
2. **`schema/schema.json`** — the canonical schema. Collectors write ONLY what it
   declares. Extensions go through Doc 1 §9 (human-ratified).
3. **`docs/contracts/21_UNIVERSAL_COLLECTOR_DISPATCH.md`** — WHAT the universal layer
   is (L0–L6, the schema seams, provenance rules, the Wall preserved).
4. **`docs/process/22_BUILD_ORCHESTRATION_HARNESS.md`** — HOW the fleet builds it
   (roles, lifecycle, immutable-gate boundary, this substrate).
5. **`gate_registry.yaml`** — the objective gates. The definition of "done" for a unit.
6. **`BUILD_STATE/INTERFACES.md`** — the frozen inter-layer contracts.
7. **`BUILD_STATE/BACKLOG.yaml`** — the full-surface work matrix + live status.

## What is authoritative for what
- "Is this fact allowed?" → `schema.json` (enforced by `framework.py`).
- "Is this unit correct?" → its gate in `gate_registry.yaml` (pytest, both polarities).
- "What do I build next?" → `BACKLOG.yaml` (Lead-Manager-assigned).
- "How do layers connect?" → `INTERFACES.md`.
- "Am I allowed to change the gate?" → No (Doc 22 §5). Propose to a human.
