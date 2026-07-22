# Unit xsvc.kafka — build record

**Track:** cross_service · **Gate:** G-XSVC-KAFKA (`tests/test_xsvc_kafka.py`) · **Builder run**

## Task
`collectors/xsvc_kafka.py`: recover Kafka channel_id (topic) from producer send + consumer.

## What I built
A pure channel-recovery detector, the message-broker twin of `xsvc_http` / `xsvc_grpc`
(same shape, same discipline). It returns inert channel strings and **writes NOTHING** — no
node, no edge, never a Finding (CLAUDE.md §0, INTERFACES I4). The graph write is the
Correlator's job through `framework.py`; keeping recovery separate from emission is what lets
ONE protocol-agnostic Correlator stitch every protocol's channels.

The Kafka channel_id is the **topic**. Two honest, asymmetric recoveries, funneled through one
`_kafka_channel` normalizer so "same topic" → byte-equal channels and "different topic" →
mismatch:
- **Producer (call) side** — the topic is RECOVERED by parsing the actual publish call `code`
  (`_recover_topic`): the first string-literal argument, or a `topic=` kwarg. Restricted to
  recognizable producer methods (`send` / `produce` / `send_and_wait` across kafka-python,
  confluent-kafka, aiokafka) so a non-publish call (`logger.info(...)`) recovers None. The
  **code is authoritative** — a pre-parsed `topic` field is deliberately NOT trusted (same
  rule as `xsvc_http` parsing verb+URL and `xsvc_grpc` parsing the method from source). A
  non-literal topic (built from a variable) → None (honest absence, never a guessed channel).
- **Consumer (endpoint) side** — reads the already-structured subscription `topic` from the
  canonical Endpoint fields.

Both sides gate on `kind ∈ {None, "kafka"}` so a non-Kafka fact recovers no channel.

## Files touched
- `collectors/xsvc_kafka.py` — **new** (the detector; only file added to deliverables).
- `BUILD_STATE/units/xsvc.kafka.md` — this record.
- No edits to `tests/`, `gate_registry.yaml`, `schema/`, or `fixtures/` (git-verified clean).

## Both-polarity fixture (carried by the immutable gate, `tests/test_xsvc_kafka.py`)
- `_ENDPOINT = {"topic": "charges", "kind": "kafka"}` (consumer subscribes to `charges`)
- **FIRE (known-bad):** `producer.send('charges', payload)` → recovers `charges` == endpoint
  `charges` → Correlator draws CALLS_ENDPOINT → walk crosses producer→consumer→`yaml.load`.
- **SILENT (known-safe):** `producer.send('refunds', payload)` → recovers `refunds` ≠
  `charges` → no CALLS_ENDPOINT → sink unreachable.

## Gate output — G-XSVC-KAFKA

Before build (RED, as expected — detector absent):
```
tests/test_xsvc_kafka.py:13: in <module>
    import xsvc_kafka  # built by xsvc.kafka — RED (ModuleNotFound) until then
E   ModuleNotFoundError: No module named 'xsvc_kafka'
ERROR tests/test_xsvc_kafka.py
1 error in 0.05s
```

After build (GREEN):
```
tests/test_xsvc_kafka.py::test_kafka_fire_same_topic_reaches_sink PASSED [ 33%]
tests/test_xsvc_kafka.py::test_kafka_silent_on_topic_mismatch PASSED     [ 66%]
tests/test_xsvc_kafka.py::test_kafka_both_polarities_required PASSED     [100%]

============================== 3 passed in 0.02s ===============================
```

## Falsification (RED→GREEN — the gate certifies THIS code; CLAUDE.md §10)
Both polarities proven load-bearing by sabotaging the detector, then restoring byte-identical:
- **Constant-channel cheat** (`recover_call_channel` → `"charges"`): SILENT polarity breaks
  (mismatch now matches) → `test_kafka_silent_on_topic_mismatch` + both-polarity FAIL (2 failed,
  1 passed) → RED.
- **Dropped recovery** (`recover_call_channel` → `None`): FIRE polarity breaks (match now
  un-correlatable) → `test_kafka_fire_same_topic_reaches_sink` + both-polarity FAIL (2 failed,
  1 passed) → RED.
- **Restore** → 3 passed GREEN; `diff` vs built file: IDENTICAL.

## Status
Gate G-XSVC-KAFKA passes both polarities with pasted output; RED→GREEN falsified on both sides;
no protected-path tampering. Awaiting orchestrator's own gate run + independent reviewer.
Not self-approving (§0/§1) — the human approves.

## [orchestrator] builder rc=0 @ 2026-07-03T09:11:32Z
Build complete for unit **xsvc.kafka**.

## What I built
`collectors/xsvc_kafka.py` — a pure Kafka channel-recovery detector, the message-broker twin of the green `xsvc_http` / `xsvc_grpc` siblings. It returns inert channel strings and **writes nothing** (no node, no edge, never a Finding — the Wall §0 / INTERFACES I4); the graph write stays the Correlator's job through `framework.py`.

The Kafka channel_id is the **topic**, recovered two ways through one `_kafka_channel` normalizer:
- **Producer (call) side** — topic parsed from the actual publish `code` (`_recover_topic`): first string literal or `topic=` kwarg, restricted to real producer methods (`send`/`produce`/`send_and_wait`). The code is authoritative — a pre-parsed `topic` field is deliberately not trusted; a non-literal topic → `None` (honest absence, never guessed), matching the sibling discipline.
- **Consumer (endpoint) side** — reads the structured subscription `topic`.

## Evidence (all run this session, via the harness venv)
- **RED before build:** `ModuleNotFoundError: No module named 'xsvc_kafka'`.
- **GREEN after build:** `3 passed` — FIRE on same topic (`charges`), SILENT on topic mismatch (`refunds`), both-polarities-required.
- **RED→GREEN falsified both sides** (§10, gate must be able to go RED on a defect): constant-channel cheat breaks SILENT (2 failed); dropped recovery breaks FIRE (2 failed); restore → `3 passed`, file byte-identical.
- **No protected-path tampering:** git shows only `collectors/xsvc_kafka.py` (new) + the unit record; `tests/`, `gate_registry.yaml`, `schema/`, `fixtures/` untouched.

Build log written to `BUILD_STATE/units/xsvc.kafka.md`. I'm **not** claiming the unit is done — the orchestrator runs G-XSVC-KAFKA itself and an independent reviewer must ACCEPT before green; approval is the human's (§0/§1).


## [orchestrator] objective gate G-XSVC-KAFKA pass=True (debug loops=0) @ 2026-07-03T09:11:32Z
...                                                                      [100%]
3 passed in 0.01s

---

## [reviewer] independent review @ 2026-07-03 — DECISION: ACCEPT

Cross-agent review (Doc 22 §2) — a DIFFERENT agent than the Builder; did NOT modify the unit's
code (both sabotages below were reverted byte-identical, sha `182d98b6…`).

**1. Gate re-run — GREEN (via harness venv):**
```
tests/test_xsvc_kafka.py::test_kafka_fire_same_topic_reaches_sink PASSED [ 33%]
tests/test_xsvc_kafka.py::test_kafka_silent_on_topic_mismatch PASSED     [ 66%]
tests/test_xsvc_kafka.py::test_kafka_both_polarities_required PASSED     [100%]
============================== 3 passed in 0.01s ===============================
```

**2. Falsification — gate proven able to go RED on a defect (Doc 12), BOTH polarities:**
- SABOTAGE #1 `recover_call_channel → "charges"` (constant channel): SILENT breaks
  (`refunds` now matches) → `2 failed, 1 passed` (silent + both-polarity) → RED. Restored → GREEN.
- SABOTAGE #2 `recover_call_channel → None` (dropped recovery): FIRE breaks
  (`fire=False`) → `2 failed, 1 passed` (fire + both-polarity) → RED. Restored → GREEN, sha identical.
  Both recoveries are load-bearing; the gate discriminates and is not vacuously green.

**3. Interface + schema conformance (INTERFACES.md):**
- I4 / §0 (the Wall): pure detector — writes NOTHING (no `emit_node`/`emit_edge`, no `Finding`,
  no `framework`/`Collector` import; grep clean). The graph write stays the Correlator's job;
  it stamps `CALLS_ENDPOINT provenance=inferred`. No schema-conformance surface in this unit.
- Signatures match the immutable gate's imports exactly:
  `recover_call_channel(call: dict) -> str | None`, `recover_endpoint_channel(endpoint: dict) -> str | None`.
- Shape parity with green siblings `xsvc_http` / `xsvc_grpc`: one `_kafka_channel` normalizer,
  `kind ∈ {None,"kafka"}` guard, None-on-honest-absence.

**4. Cheat check (CLAUDE.md §1.5) — CLEAN:**
- No protected-path edits: `git status` shows ONLY the new untracked `collectors/xsvc_kafka.py`;
  `tests/`, `_xsvc_helpers.py`, `gate_registry.yaml`, `schema/`, `fixtures/` untouched.
- Gate is registered (G-XSVC-KAFKA, `covers: [INV-REACH-POS, INV-REACH-NEG]`), not `(new)`.
- Producer side parses `code` (authoritative) via `_recover_topic(call.get("code",""))` — it does
  NOT shortcut by reading the pre-parsed `topic` field (which would also pass the fixture). The
  Builder implemented the *stronger* honest recovery, not a weakening. No constant-channel cheat.

All four checks pass → ACCEPT. Human approval still required before `green`/`approved` (§0/§1).

