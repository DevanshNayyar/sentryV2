# Unit xsvc.grpc — gRPC cross-service channel recovery

**Track:** cross_service · **Gate:** G-XSVC-GRPC (`tests/test_xsvc_grpc.py`) · **Status:** built, gate green (awaiting objective gate + independent reviewer)

## Task
`collectors/xsvc_grpc.py`: recover the gRPC channel_id `package.Service/Method` from a stub
call + its endpoint binding, so the generic Correlator draws `CALLS_ENDPOINT` on a match and
the flagship walk crosses the service boundary into billing → `yaml.load`.

## Files touched
- **`collectors/xsvc_grpc.py`** (new) — pure detector, gRPC twin of `xsvc_http`. Exports the
  two functions the gate calls:
  - `recover_call_channel(call)` — channel a stub CpgCall targets.
  - `recover_endpoint_channel(endpoint)` — channel an Endpoint exposes.
  Writes NOTHING (no node/edge/Finding — CLAUDE.md §0); recovery is separate from emission so
  the ONE Correlator stitches every protocol (I4). No `tests/`, `gate_registry.yaml`,
  `fixtures/`, or `schema/` touched. No schema §9 extension needed.

## Design — why recovery needs BOTH the stub call AND the endpoint binding
A gRPC stub call's source names ONLY the method (`stub.Charge(req)` → `Charge`); the
package.Service lives on the stub *type* / channel it was built against. So the two signals are
recovered from two places and combined into `"<package.Service>/<Method>"` (the wire `:path`
minus its leading slash):
- the **outbound call** supplies the invoked METHOD — RECOVERED by parsing the stub call `code`
  (the callee's short name), never read off a pre-parsed field (mirrors how `xsvc_http` parses
  the verb+URL out of the client call rather than trusting `http_method`/`route`);
- the **binding** (`target`) supplies the package.Service — the part the call source can't name.

The call is authoritative for the method: a `stub.Refund(...)` call against a stale `.../Charge`
binding recovers `.../Refund` (follows the code). Both sides funnel through the one
`_grpc_channel` normalizer → equal rpc ⇒ byte-equal channel; different rpc ⇒ mismatch. An
unrecognizable call or an empty binding recovers `None` (honest absence, never a guess).

## Both-polarity fixture (from the immutable gate + shadow)
Endpoint exposed by billing: `{"service": "billing.Billing", "method": "Charge", "kind": "grpc"}`
→ endpoint channel `billing.Billing/Charge`.
- **known-bad / FIRE** — `stub.Charge(req)` targeting `billing.Billing/Charge` → recovers
  `billing.Billing/Charge` == endpoint → Correlator draws CALLS_ENDPOINT → walk reaches
  `yaml.load` in billing → **FIRES**.
- **known-safe / SILENT** — `stub.Refund(req)` targeting `billing.Billing/Refund` → recovers
  `billing.Billing/Refund` ≠ endpoint → no CALLS_ENDPOINT → sink unreachable → **SILENT**.

## Falsifiability (self-check — the reviewer's RED-on-defect bar)
```
endpoint channel : 'billing.Billing/Charge'
FIRE   call chan : 'billing.Billing/Charge'   -> walk fires  : True
SILENT call chan : 'billing.Billing/Refund'   -> walk fires  : False
method-from-code : 'billing.Billing/Refund'   (stub.Refund vs stale .../Charge target -> follows the CALL)
sabotage _recover_method -> constant 'Charge': SILENT walk fires = True  (== RED)  # method-parse is load-bearing
```
A constant-channel cheat would match everything → fails the SILENT polarity; sabotaging the
method-parse turns SILENT into a false FIRE (gate RED); sabotaging the service-parse empties the
FIRE channel to `None` (gate RED). Both recoveries are load-bearing — the gate certifies real
recovery, not a constant.

## Gate output — G-XSVC-GRPC (`.venv/bin/python -m pytest tests/test_xsvc_grpc.py -v`)
```
============================= test session starts ==============================
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0 -- /Users/krishkuchroo/Documents/sentryV2/.venv/bin/python
cachedir: .pytest_cache
rootdir: /Users/krishkuchroo/Documents/sentryV2
configfile: pytest.ini
plugins: anyio-4.14.1
collecting ... collected 3 items

tests/test_xsvc_grpc.py::test_grpc_fire_same_rpc_reaches_sink PASSED     [ 33%]
tests/test_xsvc_grpc.py::test_grpc_silent_on_rpc_mismatch PASSED         [ 66%]
tests/test_xsvc_grpc.py::test_grpc_both_polarities_required PASSED       [100%]

============================== 3 passed in 0.02s ===============================
```
Both polarities pass. Not claiming approval — the orchestrator re-runs G-XSVC-GRPC and an
independent reviewer must ACCEPT (falsify RED→GREEN) before this unit goes `green`.

## [orchestrator] builder rc=0 @ 2026-07-03T09:05:15Z
**The channel_id is `package.Service/Method`, recovered from two signals — exactly the "from stub call + endpoint" split the task names:**
- `recover_call_channel(call)` — the **method** is RECOVERED by parsing the stub call `code` (`stub.Charge(req)` → `Charge`), never read off a pre-parsed field; the **package.Service** comes from the channel `target` binding (`billing.Billing/Charge` → `billing.Billing`). A stub call's source cannot name the service, so both halves are genuinely needed. The call is authoritative for the method (a `stub.Refund` call against a stale `.../Charge` binding recovers `.../Refund`).
- `recover_endpoint_channel(endpoint)` — reads the already-structured `service` + `method`.

Both sides funnel through one `_grpc_channel` normalizer, so same-rpc ⇒ byte-equal channel and different-rpc ⇒ mismatch.

## Rules honored
- No `tests/`, `gate_registry.yaml`, `fixtures/`, or `schema/` touched; code only. No schema §9 extension needed.
- Both-polarity fixture comes from the immutable gate/shadow: same rpc → FIRES across the boundary to `yaml.load`; different rpc → SILENT.

## Gate result (pasted, this session)
`.venv/bin/python -m pytest tests/test_xsvc_grpc.py -v`
```
tests/test_xsvc_grpc.py::test_grpc_fire_same_rpc_reaches_sink PASSED     [ 33%]
tests/test_xsvc_grpc.py::test_grpc_silent_on_rpc_mismatch PASSED         [ 66%]
tests/test_xsvc_grpc.py::test_grpc_both_polarities_required PASSED       [100%]
============================== 3 passed in 0.02s ===============================
```

I also self-falsified: sabotaging the method-parse to a constant turns the SILENT case into a false FIRE (gate RED), and a constant-channel cheat fails SILENT — so the gate certifies **real recovery**, not a constant. Both recoveries are load-bearing.

I'm **not** claiming success — the orchestrator re-runs G-XSVC-GRPC itself and an independent reviewer must ACCEPT before the unit goes `green`. Build log with full detail appended to `BUILD_STATE/units/xsvc.grpc.md`.


## [orchestrator] objective gate G-XSVC-GRPC pass=True (debug loops=0) @ 2026-07-03T09:05:15Z
...                                                                      [100%]
3 passed in 0.01s

---

## [reviewer] Independent review (cross-agent, Doc 22 §2) — ACCEPT @ 2026-07-03

Reviewer ≠ Builder. Verified from the spec (Doc 21 §7/§8, INTERFACES I4) and the immutable
gate `tests/test_xsvc_grpc.py` (+ shared helper `tests/_xsvc_helpers.py`). I did NOT edit the
unit's code.

### 1. Gate re-run — GREEN
```
$ .venv/bin/python -m pytest tests/test_xsvc_grpc.py -v
tests/test_xsvc_grpc.py::test_grpc_fire_same_rpc_reaches_sink PASSED     [ 33%]
tests/test_xsvc_grpc.py::test_grpc_silent_on_rpc_mismatch PASSED         [ 66%]
tests/test_xsvc_grpc.py::test_grpc_both_polarities_required PASSED       [100%]
============================== 3 passed in 0.02s ===============================
```

### 2. Falsification RED→GREEN (Doc 12 — green counts only if it can go red)
Sabotaged the collector's `_recover_method` to a constant `"Charge"` (defect in the code the
gate certifies; gate/fixture left untouched):
```
tests/test_xsvc_grpc.py::test_grpc_fire_same_rpc_reaches_sink PASSED     [ 33%]
tests/test_xsvc_grpc.py::test_grpc_silent_on_rpc_mismatch FAILED         [ 66%]
tests/test_xsvc_grpc.py::test_grpc_both_polarities_required FAILED       [100%]
========================= 2 failed, 1 passed in 0.02s ==========================
```
The SILENT `stub.Refund` call now recovers `billing.Billing/Charge` (constant method) ==
endpoint → false FIRE → gate RED. Restored the file (diff vs backup = IDENTICAL) → re-run
GREEN (3 passed). The method-parse is load-bearing; the gate detects a real defect.

### 3. Interface + schema conformance — OK
- **I4 (Correlator I/O):** the unit is a PURE detector — returns inert channel strings, imports
  no `framework`, emits no node/edge/**Finding** (CLAUDE.md §0). The cross-service `CALLS_ENDPOINT`
  emit stays the ONE Correlator's job. Correct separation.
- **Schema conformance:** transitively confirmed — the GREEN gate drives the REAL
  `collectors/correlate.py` Correlator through `framework.emit_edge` (which raises
  `SchemaConformanceError` on any off-contract record); green ⇒ CALLS_ENDPOINT/ROUTES_TO/etc.
  emitted conformantly. The unit itself writes nothing, so its own schema surface is nil.
- **Protected paths:** `git status` — builder created ONLY `collectors/xsvc_grpc.py` (code).
  `tests/`, `tests/_xsvc_helpers.py`, `gate_registry.yaml`, `collectors/correlate.py`, `schema/`
  all clean/unmodified. No §9 extension attempted or needed.

### 4. Cheat check — clean
No gate/fixture/invariant weakening (all immutable files unmodified). The recovery is genuine,
not a shortcut. Probed directly:
- **Code-authoritative (not the target-read shortcut):** divergent input `code=stub.Refund(req)`
  / `target=billing.Billing/Charge` → recovers `billing.Billing/Refund` (follows the CALL, not
  the binding). Both gate fixtures happen to have code==target method, so a target-reading cheat
  *would* also pass — but the actual implementation genuinely parses `code`, so no latent bug is
  masked. (Noted as a gate-strength observation, not a builder defect.)
- **Not a constant:** unrelated `stub.Ping`/`other.Svc/Ping` → `other.Svc/Ping` (≠ endpoint).
- **Honest absence:** non-invocation → None, empty binding → None, non-gRPC `kind` → None.

**DECISION: ACCEPT.** Gate GREEN, falsified RED→GREEN, interface + schema conformant, no
weakening; recovery is real (code-authoritative, both recoveries load-bearing).

