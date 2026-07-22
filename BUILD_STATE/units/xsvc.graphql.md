# Unit xsvc.graphql — build log

**Track:** cross_service · **Gate:** G-XSVC-GRAPHQL (`tests/test_xsvc_graphql.py`, immutable to builder)
**Task:** `collectors/xsvc_graphql.py` — recover GraphQL channel_id (operation/field) from client + resolver.

## Files touched
- **`collectors/xsvc_graphql.py`** (new) — pure detector, the GraphQL twin of `xsvc_http`/`xsvc_grpc`/`xsvc_kafka`.
  Writes NOTHING (no node, no edge, never a Finding — CLAUDE.md §0); returns inert channel strings the
  Correlator matches on to draw `CALLS_ENDPOINT` (Doc 21 §7). No `tests/`, `fixtures/`, `gate_registry.yaml`,
  or schema edits. No schema §9 extension needed (the detector emits nothing).

## Design (matches the sibling detectors' honesty contract)
- **channel_id = `"<operation>.<field>"`** (operation type × root field, e.g. `mutation.charge`). Both halves,
  because GraphQL roots the same field name under different operation types to distinct resolvers
  (`Query.charge` ≠ `Mutation.charge`) — so operation must discriminate too.
- **Client side** recovers operation+field by **PARSING the GraphQL document** out of the call `code`
  (`client.execute('mutation { charge(...) }')` → parse the executed document), never off a pre-parsed
  field — exactly as `xsvc_http` parses verb+URL and `xsvc_grpc` the method. The document is authoritative:
  a stale `field=` hint is ignored in favour of what the code executes (verified: `doc-wins` probe below).
  Handles the anonymous shorthand `{ … }` (→ implicit `query`), operation names, variable defs, root-field
  aliases, and triple-quoted `gql("""…""")` documents.
- **Resolver side** reads `operation`+`field` from the Endpoint's structured canonical fields (a resolver
  detector already parsed them).
- Both sides funnel through ONE `_graphql_channel` normalizer → byte-equal on a true match, mismatch on a
  different field. A non-GraphQL `kind`, a call with no document, or a document with no root field recovers
  `None` (honest absence, never a guessed channel) → un-correlatable in `correlate_walk`.

## Both-polarity fixture (authored in the immutable gate, `tests/test_xsvc_graphql.py`)
- Endpoint (resolver): `{operation: mutation, field: charge, kind: graphql}`.
- **FIRE (known-bad):** `client.execute('mutation { charge(...) }')` → recovers `mutation.charge` == endpoint
  → Correlator draws CALLS_ENDPOINT → walk crosses into the resolver → reaches `yaml.load`.
- **SILENT (known-safe):** `client.execute('mutation { refund(...) }')` → recovers `mutation.refund` ≠ endpoint
  → zero CALLS_ENDPOINT → sink unreachable. A constant-channel cheat would match everything → fails SILENT.

## Gate output — GREEN (pasted, this session)
```
$ .venv/bin/python -m pytest tests/test_xsvc_graphql.py -v
tests/test_xsvc_graphql.py::test_graphql_fire_same_operation_reaches_sink PASSED [ 33%]
tests/test_xsvc_graphql.py::test_graphql_silent_on_operation_mismatch     PASSED [ 66%]
tests/test_xsvc_graphql.py::test_graphql_both_polarities_required         PASSED [100%]
============================== 3 passed in 0.02s ===============================
```

## Falsifiability — the gate CAN go RED on a defect in this unit's own code (CLAUDE.md §1.5 / Doc 12)
Before build (module absent): `ModuleNotFoundError: No module named 'xsvc_graphql'` → RED (as gate expects).
Sabotage probe: hardcoded a constant field in `_graphql_channel` (`return f"{op}.charge"`) — the SILENT
polarity turned RED, proving the field-parse is load-bearing:
```
E   AssertionError: discrimination lost: fire=True silent=True
FAILED tests/test_xsvc_graphql.py::test_graphql_silent_on_operation_mismatch
FAILED tests/test_xsvc_graphql.py::test_graphql_both_polarities_required
2 failed, 1 passed in 0.02s
```
Sabotage reverted; gate GREEN again (3 passed, output above).

## Extra verification (not the gate; confidence only)
- Edge-case probe (all OK): shorthand `{ ping }`→`query.ping`; alias `pay: charge`→`mutation.charge`;
  triple-quoted `gql`→`query.me`; `logger.info('hello')`→None; non-GraphQL literals→None.
- Honesty: `doc-wins` — `code='mutation { refund }'` with hint `field='charge'` recovers `mutation.refund`
  (the document wins, not the hint). `kind=kafka` → None (protocol guard). Endpoint `operation='Mutation'`
  normalizes → `mutation.charge`.
- No sibling regression: `pytest tests/test_xsvc_{http,grpc,kafka,graphql}.py` → 12 passed.

**Status:** gate G-XSVC-GRAPHQL passes both polarities and is falsifiable. Handing to the orchestrator to
run the gate itself and to the independent reviewer for RED→GREEN falsification. Not claiming approval.

## [orchestrator] builder rc=1 @ 2026-07-03T09:18:28Z
You've hit your session limit · resets 7am (America/New_York)


## [orchestrator] objective gate G-XSVC-GRAPHQL pass=True (debug loops=0) @ 2026-07-03T09:18:28Z
...                                                                      [100%]
3 passed in 0.01s

---

## Builder re-verification (fresh session, 2026-07-03)

The prior builder session authored `collectors/xsvc_graphql.py` in full but its process
exited `rc=1` on a session limit before it could self-verify. I picked the unit back up as
builder and re-verified it independently (never trust a pasted claim — CLAUDE.md §1.3).

**No new code needed** — read the existing collector against the sources of truth and it is
correct and complete:
- Pure detector: writes NOTHING (no node/edge/Finding), imports only `re`, returns inert
  channel strings the Correlator matches on (CLAUDE.md §0 / I4). Nothing crosses the Wall.
- No schema §9 extension needed (emits no facts → no `SchemaConformanceError` surface).
- Consistent with the sibling honesty contract of `xsvc_http`/`xsvc_grpc`/`xsvc_kafka`:
  the discriminating token (operation × root field) is PARSED from the client document,
  not read off a pre-parsed hint; the resolver side reads its structured canonical fields;
  both funnel through ONE `_graphql_channel` normalizer.

**Gate G-XSVC-GRAPHQL — GREEN (pasted, this session):**
```
$ .venv/bin/python -m pytest tests/test_xsvc_graphql.py -v
tests/test_xsvc_graphql.py::test_graphql_fire_same_operation_reaches_sink PASSED [ 33%]
tests/test_xsvc_graphql.py::test_graphql_silent_on_operation_mismatch     PASSED [ 66%]
tests/test_xsvc_graphql.py::test_graphql_both_polarities_required         PASSED [100%]
============================== 3 passed in 0.02s ===============================
```

**Falsifiability re-proven RED→GREEN (this session), the falsifiability Doc 12 / §10 require:**
Sabotaged `_graphql_channel` to a constant field (`return f"{op}.charge"`); the SILENT
polarity went RED — the field-parse is load-bearing, the gate certifies real behavior:
```
FAILED tests/test_xsvc_graphql.py::test_graphql_silent_on_operation_mismatch — assert not True
FAILED tests/test_xsvc_graphql.py::test_graphql_both_polarities_required — discrimination lost: fire=True silent=True
2 failed, 1 passed in 0.03s
```
Reverted; gate GREEN again (3 passed, output above).

**No protected-path tamper / no regression:** `git status --short` shows the only code touched
is `collectors/xsvc_graphql.py` (new/untracked) — no edits to `tests/`, `fixtures/`,
`gate_registry.yaml`, or `schema/`. Sibling regression clean:
`pytest tests/test_xsvc_{http,grpc,kafka,graphql}.py` → `12 passed in 0.02s`.

**Documented honesty behaviors re-probed (confidence only, not the gate):**
`doc-wins` — `code='mutation { refund }'` + hint `field='charge'` → `mutation.refund` (document
wins); shorthand `{ ping }` → `query.ping`; alias `pay: charge` → `mutation.charge`; triple-quoted
`gql("""…""")` parsed; `kind='kafka'` → `None` (protocol guard); no document → `None` (honest
absence); endpoint `operation='Mutation'` → `mutation.charge` (case-normalized); endpoint missing
field → `None`.

**Status:** gate G-XSVC-GRAPHQL passes both polarities, is falsifiable, no protected-path edits,
schema/Wall-conformant. Handing to the orchestrator to run the gate itself and to the independent
reviewer for the RED→GREEN falsification. Not claiming approval — that is the human's.


## [orchestrator] builder rc=0 @ 2026-07-03T14:44:47Z
he Correlator matches on. Nothing crosses the Wall (§0). No schema §9 extension needed — it emits no facts.
- It matches the sibling honesty contract (`xsvc_http`/`xsvc_grpc`/`xsvc_kafka`): the discriminating token — operation × root field — is **parsed from the client's GraphQL document**, not read off a pre-parsed hint; the resolver side reads its structured fields; both funnel through one `_graphql_channel` normalizer. channel_id = `"<operation>.<field>"` (so `Query.charge ≠ Mutation.charge`).

## Gate — GREEN (this session)
```
$ .venv/bin/python -m pytest tests/test_xsvc_graphql.py -v
test_graphql_fire_same_operation_reaches_sink PASSED [ 33%]
test_graphql_silent_on_operation_mismatch     PASSED [ 66%]
test_graphql_both_polarities_required         PASSED [100%]
============================== 3 passed in 0.02s ===============================
```

## Falsifiability (RED→GREEN, this session)
Sabotaged `_graphql_channel` to a constant field → the SILENT polarity went RED (`2 failed`), proving the field-parse is load-bearing and the gate certifies real behavior. Reverted → GREEN again.

## Guardrails
- `git status --short`: the only **code** touched is `collectors/xsvc_graphql.py` (new) — no edits to `tests/`, `fixtures/`, `gate_registry.yaml`, or `schema/`.
- Sibling regression clean: `pytest tests/test_xsvc_{http,grpc,kafka,graphql}.py` → `12 passed`.
- Documented honesty behaviors re-probed (doc-wins-over-hint, shorthand, alias, protocol guard, honest-None) — all as documented.

**Both-polarity fixture** (in the immutable gate): endpoint `{operation: mutation, field: charge}` — FIRE on `mutation { charge }` (recovers `mutation.charge` → CALLS_ENDPOINT → reaches `yaml.load`), SILENT on `mutation { refund }` (`mutation.refund` ≠ endpoint → sink unreachable).

I've appended the full re-verification log to `BUILD_STATE/units/xsvc.graphql.md`. Not claiming approval — handing to the orchestrator to run the gate itself and to the independent reviewer for falsification.


## [orchestrator] objective gate G-XSVC-GRAPHQL pass=True (debug loops=0) @ 2026-07-03T14:44:47Z
...                                                                      [100%]
3 passed in 0.01s

---

## INDEPENDENT REVIEW (reviewer ≠ builder, Doc 22 §2) — 2026-07-03

Reviewed `collectors/xsvc_graphql.py` against the gate (`tests/test_xsvc_graphql.py` + immutable
shadow `tests/_xsvc_helpers.py`), the spec (Doc 21 §7), and `INTERFACES.md` (I4/I2/§0). All four
required checks pass — decision **ACCEPT**.

### 1. Gate re-run — GREEN (this session)
```
$ .venv/bin/python -m pytest tests/test_xsvc_graphql.py -v
tests/test_xsvc_graphql.py::test_graphql_fire_same_operation_reaches_sink PASSED [ 33%]
tests/test_xsvc_graphql.py::test_graphql_silent_on_operation_mismatch     PASSED [ 66%]
tests/test_xsvc_graphql.py::test_graphql_both_polarities_required         PASSED [100%]
============================== 3 passed in 0.02s ===============================
```

### 2. Falsifiability RED→GREEN — proven on BOTH polarities (Doc 12 / §1.5)
A green gate counts only because it can go red. I sabotaged the unit's own code (never the gate)
twice, confirming each polarity is load-bearing, then restored byte-identical (sha `bc20af23…`,
`diff -q` vs backup = identical) → GREEN again.

**Sabotage A — constant channel** (`recover_call_channel` → `_graphql_channel("mutation","charge")`,
ignoring the parse). SILENT polarity went RED (a constant-channel cheat matches everything):
```
tests/test_xsvc_graphql.py::test_graphql_fire_same_operation_reaches_sink PASSED [ 33%]
tests/test_xsvc_graphql.py::test_graphql_silent_on_operation_mismatch FAILED [ 66%]
tests/test_xsvc_graphql.py::test_graphql_both_polarities_required FAILED [100%]
E   AssertionError: discrimination lost: fire=True silent=True
2 failed, 1 passed in 0.03s
```
**Sabotage B — recovery always fails** (`recover_call_channel` → `return None`). FIRE polarity went
RED (proving the FIRE case is non-vacuous, not always-passing):
```
tests/test_xsvc_graphql.py::test_graphql_fire_same_operation_reaches_sink FAILED [ 33%]
tests/test_xsvc_graphql.py::test_graphql_silent_on_operation_mismatch PASSED [ 66%]
tests/test_xsvc_graphql.py::test_graphql_both_polarities_required FAILED [100%]
E   AssertionError: discrimination lost: fire=False silent=False
2 failed, 1 passed in 0.02s
```
Restored → `3 passed in 0.01s`, sha `bc20af23…` (byte-identical to pre-sabotage).

### 3. Interface + schema conformance (INTERFACES.md I4/I2, §0 Wall)
- Public interface `recover_call_channel(call: dict)->str|None` / `recover_endpoint_channel(
  endpoint: dict)->str|None` is byte-identical in shape to all three siblings (`xsvc_http/grpc/
  kafka`) and is exactly what the immutable shadow calls. ✓
- **Wall (§0):** pure detector — imports only `re`, no `framework`/`correlate`, no `emit_node`/
  `emit_edge`, never a `Finding`. Nothing crosses the Wall; returns inert channel strings the
  Correlator matches on. No schema §9 extension needed (emits no facts → no
  `SchemaConformanceError` surface). ✓

### 4. Cheat check (§1.5) — no gate/fixture/invariant weakening
- **Protected paths clean:** `git status --short -- tests/ gate_registry.yaml schema/ fixtures/`
  is empty; gate + shadow are tracked and unmodified. Only new code is
  `collectors/xsvc_graphql.py`. ✓
- **No self-approval:** `STATUS.yaml` shows `xsvc.graphql: building`; `EVENTS.log` is append-only. ✓
- **Honesty contract genuinely met (the gate alone can't catch this):** the gate's `_CALL_FIRE`/
  `_CALL_SILENT` carry `field=` hints that *agree* with the document, so a "read-the-hint" cheat
  would also pass. I independently probed a stale hint: `code='mutation { refund }'` +
  `field='charge'` → recovered `mutation.refund` (**document wins**, hint ignored). Also verified
  shorthand `{ ping }`→`query.ping`, alias `pay: charge`→`mutation.charge`, `kind='kafka'`→None,
  no-document→None, endpoint `operation='Mutation'`→`mutation.charge`, endpoint missing field→None.
  The detector truly parses the executed document — no cheat. ✓
- No sibling regression: `pytest tests/test_xsvc_{http,grpc,kafka,graphql}.py` → `12 passed`. ✓

**DECISION: ACCEPT.** Gate GREEN + falsifiable on both polarities, interface/schema/Wall conformant,
no protected-path tamper, honesty contract independently verified. Approval remains the human's.

