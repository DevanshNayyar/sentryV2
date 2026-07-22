# BUILD_STATE/INTERFACES.md — frozen inter-layer contracts

**Single writer: the Lead Manager.** These are the stable seams parallel agents build
against so they never integrate into conflict. A contract change is a Lead-Manager +
human act (bump its version), never a Builder's improvisation. The collector↔graph
contract is *already* deterministically enforced in code by `framework.py`
(`SchemaConformanceError`) — the others are enforced by review + the integrator gate.

---

## I1 — Inventory (L0) → Dispatch (L1)   `v1`
The inventory profile is a JSON fact, deterministic:
```
{ "scan_id", "commit_sha",
  "languages":  [{ "name", "loc", "share" }],
  "services":   [{ "service_id", "name", "root_path", "primary_language", "framework?" }],
  "images":     [{ "image_ref", "base_image?", "service_ids" }],
  "endpoints":  [{ "service_id", "kind", "channel_id", "route?", "http_method?", "exposure" }],
  "manifests":  [{ "path", "ecosystem" }] }
```
Dispatch consumes this and never re-derives it. Presence + role drives selection, not LOC share.

## I2 — Collector (L2) → Graph (L3)   `v1` (enforced in code)
Every collector is a `collectors/framework.py::Collector` subclass and emits via
`emit_node` / `emit_edge`. **`schema/schema.json` is the contract.** A record that is
not schema-conformant raises `SchemaConformanceError` and never becomes a write.
Identity (`uid`/NODE KEY), partition (`scan_id`, `commit_sha`, `service_id`), and
`provenance` are stamped at emit time by the fixed rules (Doc 2 §2.5 + Doc 21 §9). No
collector writes a `Finding`.

## I3 — Language adapter output   `v1`
A language adapter normalizes its engine's output to the canonical code subset:
`CpgFile / CpgModule / CpgMethod / CpgCall / CpgParameter / CpgReturn / EntryPoint`,
with `cpg_type` preserving the original vendor node type, and the
`dispatch → RESOLVES_TO provenance` rule (Doc 2 §2.5). Same canonical shape regardless
of language — that is what lets ONE verdict query read facts from any adapter.

## I4 — Correlator (L4) I/O   `v1`
- Input: per-service canonical subgraphs + the inventory endpoints.
- Output: `SERVICE_IN_IMAGE`, `FILE_IN_SERVICE`, `EXPOSES_ENDPOINT`, `ROUTES_TO`
  (Doc 21 §8), and the cross-service `(:CpgCall)-[:CALLS_ENDPOINT {channel_id}]->(:Endpoint)`
  — always `provenance=inferred` in v2 (channel-id match is heuristic → caps findings
  at `provisional`).

## I5 — Verdict (L5) input   `v1`
The verdict queries read the canonical graph over the composite (`sentry-fabric`) and
write exactly one `Finding` as `verdict_role`. The cross-service reachability query
traverses `EntryPoint → … → CpgCall → CALLS_ENDPOINT → Endpoint → ROUTES_TO →
CpgMethod → …` and enforces the weakest-edge cap across the boundary (INV-XSERVICE-CAP).
Verdict queries are human-authored/ratified; agents may draft, a gate + human accepts.

## I6 — Unit → gate   `v1`
Every unit maps to exactly one gate id (`BACKLOG.yaml`), and lands with a both-polarity
fixture. A unit is `green` only when that gate passes with pasted output AND an
independent Reviewer has falsified the fixture RED→GREEN. The gate is immutable to the
Builder/Debugger.
