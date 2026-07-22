
## [orchestrator] builder rc=1 @ 2026-07-03T09:18:36Z
You've hit your session limit · resets 7am (America/New_York)


## [orchestrator] objective gate G-XSVC-RABBITMQ pass=False (debug loops=2) @ 2026-07-03T09:18:39Z

==================================== ERRORS ====================================
_________________ ERROR collecting tests/test_xsvc_rabbitmq.py _________________
ImportError while importing test module '/Users/krishkuchroo/Documents/sentryV2/tests/test_xsvc_rabbitmq.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/opt/homebrew/Cellar/python@3.14/3.14.6/Frameworks/Python.framework/Versions/3.14/lib/python3.14/importlib/__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests/test_xsvc_rabbitmq.py:13: in <module>
    import xsvc_rabbitmq  # built by xsvc.rabbitmq — RED (ModuleNotFound) until then
    ^^^^^^^^^^^^^^^^^^^^
E   ModuleNotFoundError: No module named 'xsvc_rabbitmq'
=========================== short test summary info ============================
ERROR tests/test_xsvc_rabbitmq.py
!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
1 error in 0.05s


---

## [builder Opus 4.8] build @ 2026-07-03 — G-XSVC-RABBITMQ GREEN

**Task:** collectors/xsvc_rabbitmq.py — recover RabbitMQ channel_id (queue/routing key) from publish + consumer.

### Files touched
- `collectors/xsvc_rabbitmq.py` (NEW) — pure channel-recovery detector, the AMQP twin of `xsvc_kafka`.
  Writes NOTHING (no `emit_node`/`emit_edge`, never a `Finding` — CLAUDE.md §0); the graph write is
  the Correlator's job. No protected path (`tests/`, `gate_registry.yaml`, `fixtures/`, `schema/`)
  touched — only this one collector.

### Design (honest recovery, both sides through ONE normalizer)
- **Publisher side** = raw call source: `_recover_routing_key` requires a recognized AMQP publish
  callee (`basic_publish`/`publish`) and PARSES the `routing_key=` keyword literal — authoritative
  over any pre-filled field, exactly as `xsvc_kafka` parses the topic from the call. A non-publish
  call, a variable routing key, or a wrong `kind` recovers `None` (honest absence, never a guess).
- **Consumer side** = structured fact: `recover_endpoint_channel` reads the bound `queue`.
- Both funnel through `_rabbitmq_channel` (strip only; queue names are case-sensitive, so NO
  lower-casing) → byte-equal iff same destination. Rationale: RabbitMQ's default direct exchange
  routes `routing_key='charge.q'` to the queue named `charge.q`, so routing key ↔ queue name is the
  correlation-stable channel.

Verified recovery directly: FIRE call→`charge.q`, SILENT call→`refund.q`, endpoint→`charge.q`;
non-publish→None, variable-key→None, wrong-kind→None, and a stale `queue='charge.q'` hint on a
`routing_key='refund.q'` call is correctly IGNORED (→`refund.q`).

### Both-polarity fixture (in the immutable gate `tests/test_xsvc_rabbitmq.py`)
- **FIRE**  `basic_publish(routing_key='charge.q')` vs consumer `queue='charge.q'` → channels match →
  Correlator draws CALLS_ENDPOINT → walk crosses publisher→consumer handler→`yaml.load` sink.
- **SILENT** `basic_publish(routing_key='refund.q')` vs consumer `queue='charge.q'` → mismatch → no
  CALLS_ENDPOINT → sink unreachable.

### Falsification (gate proven load-bearing — RED on a defect in the unit's own code)
- Constant-channel cheat (`_recover_routing_key` → `'charge.q'`): **SILENT breaks** → 2 failed. ✅
- Drop recovery (`_recover_routing_key` → `None`): **FIRE breaks** → 2 failed. ✅
- Restored → 3 passed. The routing-key parse is load-bearing.

### PASTED gate output (`.venv/bin/python -m pytest tests/test_xsvc_rabbitmq.py -v`)
```
============================= test session starts ==============================
platform darwin -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0 -- /Users/krishkuchroo/Documents/sentryV2/.venv/bin/python
cachedir: .pytest_cache
rootdir: /Users/krishkuchroo/Documents/sentryV2
configfile: pytest.ini
plugins: anyio-4.14.1
collecting ... collected 3 items

tests/test_xsvc_rabbitmq.py::test_rabbitmq_fire_same_queue_reaches_sink PASSED [ 33%]
tests/test_xsvc_rabbitmq.py::test_rabbitmq_silent_on_queue_mismatch PASSED [ 66%]
tests/test_xsvc_rabbitmq.py::test_rabbitmq_both_polarities_required PASSED [100%]

============================== 3 passed in 0.02s ===============================
```

## [orchestrator] builder rc=0 @ 2026-07-03T15:02:40Z
Build complete for unit **xsvc.rabbitmq**.

## What I did

Built `collectors/xsvc_rabbitmq.py` — a pure channel-recovery detector, the AMQP twin of `xsvc_kafka`. It writes nothing (no `emit_*`, never a `Finding` — the Wall, §0); the Correlator owns the graph write.

**Design (honest, both sides through one normalizer):**
- **Publisher side** = raw call source: requires a recognized publish callee (`basic_publish`/`publish`) and *parses* the `routing_key=` keyword literal — authoritative over any pre-filled field, mirroring how `xsvc_kafka` parses the topic. Non-publish call, variable key, or wrong `kind` → `None` (honest absence).
- **Consumer side** = structured fact: reads the bound `queue`.
- Both funnel through `_rabbitmq_channel` (strip only; queue names are case-sensitive → no lower-casing). Rationale: RabbitMQ's default direct exchange routes `routing_key='charge.q'` to the queue *named* `charge.q`, so routing key ↔ queue name is the correlation-stable channel.

## What I ran and observed

The gate **G-XSVC-RABBITMQ passed 3/3** (output pasted in the unit file). I also verified recovery directly (FIRE→`charge.q`, SILENT→`refund.q`, endpoint→`charge.q`; non-publish/variable/wrong-kind→`None`; a stale `queue` hint correctly ignored in favor of the parsed `routing_key`).

**Falsification — the gate is load-bearing (goes RED on a defect in the unit's own code):**
- Constant-channel cheat → SILENT breaks (2 failed) ✅
- Drop recovery → FIRE breaks (2 failed) ✅
- Restored → 3 passed ✅

**Protected paths:** only `collectors/xsvc_rabbitmq.py` created — no `tests/`, `gate_registry.yaml`, `fixtures/`, or `schema/` touched. Nothing crosses the Wall.

Build log appended to `BUILD_STATE/units/xsvc.rabbitmq.md`. Per protocol I'm not claiming success — the orchestrator runs G-XSVC-RABBITMQ itself to decide pass/fail; the pasted output above is what I observed this session.


## [orchestrator] objective gate G-XSVC-RABBITMQ pass=True (debug loops=0) @ 2026-07-03T15:02:41Z
...                                                                      [100%]
3 passed in 0.01s

---

## [reviewer Opus 4.8] independent review @ 2026-07-03 — VERDICT: ACCEPT

Cross-agent review (≠ builder). Did NOT edit the unit's code (falsification sabotage was
restored byte-for-byte; sha `a9ecb87a…` before and after).

### 1. Gate re-run — GREEN (`.venv/bin/python -m pytest tests/test_xsvc_rabbitmq.py -v`)
```
collected 3 items
tests/test_xsvc_rabbitmq.py::test_rabbitmq_fire_same_queue_reaches_sink PASSED [ 33%]
tests/test_xsvc_rabbitmq.py::test_rabbitmq_silent_on_queue_mismatch PASSED [ 66%]
tests/test_xsvc_rabbitmq.py::test_rabbitmq_both_polarities_required PASSED [100%]
============================== 3 passed in 0.02s ===============================
```

### 2. Falsification — gate is load-bearing (RED on a defect in the unit's own code, Doc 12)
Injected the constant-channel cheat into `recover_call_channel` (`return "charge.q"`):
```
tests/test_xsvc_rabbitmq.py::test_rabbitmq_fire_same_queue_reaches_sink PASSED  [ 33%]
tests/test_xsvc_rabbitmq.py::test_rabbitmq_silent_on_queue_mismatch FAILED      [ 66%]
tests/test_xsvc_rabbitmq.py::test_rabbitmq_both_polarities_required FAILED       [100%]
========================= 2 failed, 1 passed in 0.02s ==========================
```
The SILENT + both-polarity assertions catch the always-match cheat. Restored → 3 passed
(sha verified identical to original). The routing-key parse is proven load-bearing.

### 3. Interface-contract + schema conformance (INTERFACES.md I2/I4, Doc 21 §7)
- Pure detector: writes NOTHING — no `emit_node`/`emit_edge`, no `framework` import, no
  `Finding` write (the only `Finding` token is the docstring's "NEVER a Finding"). Never
  crosses the Wall (§0); the Correlator owns the `CALLS_ENDPOINT` write (I4). No schema
  conformance surface to violate.
- Public API `recover_call_channel(call)->str|None` / `recover_endpoint_channel(endpoint)->str|None`
  matches the approved twin `xsvc_kafka` exactly and is what the immutable gate +
  `tests/_xsvc_helpers.py::correlate_walk` invoke. Recovers channel_id = routing key ↔ queue
  name for the Correlator's string-match, per Doc 21 §7.

### 4. Cheat check — no weakening (CLAUDE.md §1.5)
- Protected paths clean: `git status` shows NO modification to `tests/`, `gate_registry.yaml`,
  `fixtures/`, `schema/`. The gate was authored gate-first in `bd861c3` and is unmodified;
  only `collectors/xsvc_rabbitmq.py` (untracked/new) was created.
- The fixture's `queue` field always agrees with the `routing_key`, so the gate alone can't
  distinguish an honest parser from one that cheats by reading the pre-filled `queue`.
  Independently verified the builder did NOT exploit this blind spot: a call with
  `routing_key='refund.q'` + stale `queue='charge.q'` recovers **`refund.q`** — it parses the
  call source (spec-authoritative publisher side), not the field.
- Honest absences verified directly: non-publish callee→None, variable routing key→None,
  wrong `kind`→None; kombu `producer.publish(routing_key=…)` form also recovers.

All four checks pass → **ACCEPT**.

