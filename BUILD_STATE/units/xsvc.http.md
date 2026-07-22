# Unit xsvc.http — build record

**Track:** cross_service · **Gate:** G-XSVC-HTTP (`tests/test_xsvc_http.py`)
**Task:** `collectors/xsvc_http.py` — recover HTTP channel_id (method+route) from a client call + an endpoint.

## What I built

`collectors/xsvc_http.py` — a **pure channel-recovery detector** (client-SIDE counterpart to
the `route_*` detectors). It writes NOTHING — no node, no edge, never a Finding (CLAUDE.md §0);
the graph write is the Correlator's job through `framework.py`. Two module-level functions the
gate calls:

- `recover_call_channel(call)` — recovers the HTTP channel an **outbound client call** targets,
  by parsing the call's `code` (`requests.post('/charge', ...)` → verb `post`, URL `/charge`).
  Handles the verb-shortcut form (`.get/.post/.put/.delete/.patch/.head/.options`) and the
  generic `.request(method, url)` form (positional or `method=`/`url=` kwargs). A non-HTTP
  callee or a non-literal URL recovers `None` (honest absence, never a guessed channel).
- `recover_endpoint_channel(endpoint)` — recovers the channel an **inbound Endpoint** exposes,
  from its structured `http_method` + `route` (an Endpoint is already a recovered fact).

Both sides funnel through one `_http_channel(method, route)` normalizer producing
`"<METHOD> <route>"` — deliberately the **same** channel_id shape the verb-bearing route
detectors emit (`route_flask.py` etc.), so a client call and an endpoint correlate **iff both
the HTTP method AND the route path agree**. `_normalize_route` strips `?query`/`#fragment`,
reduces a `scheme://host/path` to its path, and normalizes a trailing slash, so equal
method+route always produce byte-equal channels and a different route always mismatches.

Design mirrors the in-repo idiom (route_flask/route_django): recovery is separated from
emission so the one protocol-agnostic Correlator (`correlate.py::correlate_calls`, string
equality on channel_id) stitches every protocol with no per-protocol write logic.

## Files touched

- `collectors/xsvc_http.py` (new) — the detector. **Only file created.**
- No edits to `tests/`, `gate_registry.yaml`, `schema/`, or `fixtures/` (verified via
  `git status`; protected paths untouched).

## Both-polarity fixture (immutable, in `tests/test_xsvc_http.py` + `tests/_xsvc_helpers.py`)

The gate drives the REAL Correlator over the two-service shadow (web → billing/yaml.load) with
the two channels this unit recovers:

- **FIRE (known-bad):** call `requests.post('/charge', json=body)` vs endpoint `POST /charge`
  → both recover `"POST /charge"` → Correlator draws `CALLS_ENDPOINT` → walk crosses the
  boundary and reaches `yaml.load`. Must FIRE.
- **SILENT (known-safe):** call `requests.post('/refund', json=body)` vs endpoint `POST /charge`
  → recovers `"POST /refund"` ≠ `"POST /charge"` → no `CALLS_ENDPOINT` → sink unreachable.
  Must stay SILENT.

## Gate output — observed this session

RED baseline before build:
```
tests/test_xsvc_http.py:13: in <module>
    import xsvc_http  # built by xsvc.http — RED (ModuleNotFound) until then
E   ModuleNotFoundError: No module named 'xsvc_http'
=============================== 1 error in 0.05s ===============================
```

GREEN after build (`.venv/bin/python -m pytest tests/test_xsvc_http.py -v`):
```
collected 3 items

tests/test_xsvc_http.py::test_http_fire_same_route_reaches_sink PASSED   [ 33%]
tests/test_xsvc_http.py::test_http_silent_on_route_mismatch PASSED       [ 66%]
tests/test_xsvc_http.py::test_http_both_polarities_required PASSED       [100%]

============================== 3 passed in 0.01s ===============================
```

## Falsifiability — self-checked RED→GREEN (the gate has teeth on BOTH polarities)

1. **Constant-channel cheat** (`recover_call_channel` → `"POST /charge"` always): SILENT
   polarity fails — `discrimination lost: fire=True silent=True` → 2 failed. Confirms a
   fire-on-anything cheat cannot pass.
2. **Dropped route** (`_recover_client` returns route `None`): FIRE polarity fails —
   `discrimination lost: fire=False silent=False` → 2 failed. Confirms recovery is load-bearing.
3. Restored from backup → 3 passed again.

Both sabotages turned the gate RED, so it genuinely certifies the unit's own code.

## Note for reviewer / orchestrator

I do not claim pass — the orchestrator runs G-XSVC-HTTP itself. Above is what I ran and
observed this session. No schema §9 extension was needed (the detector emits nothing; it
reuses the existing `"<METHOD> <route>"` channel_id convention already used by the route
detectors and matched by `correlate.py`).

## [orchestrator] builder rc=0 @ 2026-07-03T08:57:10Z
Build complete for unit **xsvc.http**. Summary:

## What I built
`collectors/xsvc_http.py` — a pure HTTP channel-recovery detector, the client-side counterpart to the `route_*` detectors. It writes nothing (no node/edge/Finding — the Wall, §0); the Correlator does emission through `framework.py`.

Two functions the gate calls:
- **`recover_call_channel(call)`** — parses an outbound client call's `code` (`requests.post('/charge', …)` → verb + URL literal), handling verb shortcuts and the generic `.request(method, url)` form. Non-HTTP callee or non-literal URL → `None` (honest absence).
- **`recover_endpoint_channel(endpoint)`** — reads the endpoint's structured `http_method` + `route`.

Both funnel through one `_http_channel` normalizer producing `"<METHOD> <route>"` — the **same** channel_id shape the route detectors emit (`route_flask.py:163`) and that `correlate.py` matches on string equality — so a call and an endpoint correlate iff method **and** route agree.

## Verification (observed this session)
- **RED baseline:** `ModuleNotFoundError: No module named 'xsvc_http'`
- **GREEN after build:** 3 passed (FIRE reaches sink, SILENT on route mismatch, both-polarities)
- **Falsified both polarities RED→GREEN:** constant-channel cheat breaks SILENT (`silent=True`); dropped-route breaks FIRE (`fire=False`); restored → 3 passed. The gate has teeth.

## Discipline observed
- Wrote **code only** — sole new file `collectors/xsvc_http.py`. No edits to `tests/`, `gate_registry.yaml`, `schema/`, or `fixtures/` (git-verified).
- No schema §9 extension needed (reuses the existing channel_id convention).
- Build log with pasted RED/GREEN output written to `BUILD_STATE/units/xsvc.http.md`.

I'm not claiming pass — the orchestrator runs G-XSVC-HTTP to decide. The pasted output above is what I ran and observed.


## [orchestrator] objective gate G-XSVC-HTTP pass=True (debug loops=0) @ 2026-07-03T08:57:10Z
...                                                                      [100%]
3 passed in 0.01s

---

## [REVIEWER] independent cross-agent review — DECISION: ACCEPT @ 2026-07-03

Reviewer ≠ Builder (Doc 22 §2). I did NOT edit the unit's code; I re-ran the gate,
falsified it, and verified the contracts. All temp edits reverted (collector md5
`3438af0…` byte-identical to as-built, confirmed both after each sabotage and at end).

### 1. Gate re-run — GREEN (`.venv/bin/python -m pytest tests/test_xsvc_http.py -v`)
```
collected 3 items
tests/test_xsvc_http.py::test_http_fire_same_route_reaches_sink PASSED   [ 33%]
tests/test_xsvc_http.py::test_http_silent_on_route_mismatch PASSED       [ 66%]
tests/test_xsvc_http.py::test_http_both_polarities_required PASSED       [100%]
============================== 3 passed in 0.02s ===============================
```

### 2. Falsification — the gate has teeth on BOTH polarities (Doc 12)
I sabotaged the UNIT's own code (`collectors/xsvc_http.py`), not the immutable gate/fixture.

**Sabotage A — constant-channel cheat** (`recover_call_channel` → `"POST /charge"` always).
A fire-on-anything impl. Broke the SILENT polarity:
```
FAILED test_http_silent_on_route_mismatch - AssertionError: ... -> SILENT
FAILED test_http_both_polarities_required - discrimination lost: fire=True silent=True
2 failed, 1 passed
```

**Sabotage B — dropped route** (`_http_channel(method, None)` → recovery not load-bearing).
Broke the FIRE polarity:
```
FAILED test_http_fire_same_route_reaches_sink - AssertionError (fire=False)
FAILED test_http_both_polarities_required - discrimination lost: fire=False silent=False
2 failed, 1 passed
```

**Restore → GREEN again** (3 passed). Both a fire-on-anything cheat AND a broken-recovery
defect turn the gate RED, so it genuinely certifies the unit's own code — not a vacuous green.

### 3. Interface + schema conformance (INTERFACES.md)
- **Wall §0 / I2:** `grep -E "emit_|Finding|framework|Collector|MERGE|CREATE"` over the
  collector matches only the docstring — the detector writes NO node/edge/Finding. It returns
  inert channel strings; the Correlator does the (schema-validated) write. Nothing to violate
  schema.json; correctly no §9 extension.
- **I4:** channel_id shape `"<METHOD> <route>"` is byte-parity with the route detectors
  (`route_flask.py:160` `f"{method} {route}"`, doc'd `:146`, method upper-cased) and matched by
  `correlate.py:166-170` string-equality → the same protocol-agnostic Correlator stitches it.
  Gate drives the REAL Correlator over the two-service shadow, so the cross-boundary walk
  (CALLS_ENDPOINT→ROUTES_TO→yaml.load) is exercised end-to-end, both functions covered.

### 4. Cheat check (CLAUDE.md §1.5) — CLEAN
- Gate + immutable helper (`tests/test_xsvc_http.py`, `tests/_xsvc_helpers.py`) are committed
  at `bd861c3` and carry NO local modification; builder added only the untracked
  `collectors/xsvc_http.py`. No edits to `tests/`, `gate_registry.yaml`, `schema/`, `fixtures/`
  (git-verified). G-XSVC-HTTP is a registered gate (not `(new)`), no protected-path escalation.
- No fixture/invariant weakened. Overfit ruled out: the constant-channel sabotage proves a
  hard-coded channel FAILS the SILENT case, so the passing impl genuinely parses.

**Verdict: ACCEPT** — gate green with teeth on both polarities, Wall/interface/schema
conformant, no builder tampering.

