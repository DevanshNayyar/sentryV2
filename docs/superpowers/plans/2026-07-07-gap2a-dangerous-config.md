# Plan #2a — Wire the `dangerous_config` verdict into the live scan

_Created 2026-07-07. Execution: **fleet (Wall-side)**. Independent of #1 — buildable now.
(#2b `xservice_reachable_vulnerable_dependency` is a separate follow-on to #1, not this plan.)_

## Final result (definition of done)
- A live `sentry scan` runs the **`dangerous_config`** verdict: a `ConfigItem` fact whose value is
  dangerous **by the verdict's policy** AND whose resource is on a **reachable surface** FIRES; a safe
  value, or a dangerous value on an unreachable resource, stays SILENT.
- The config collector's `ConfigItem` facts flow into the scan graph and into `_VERDICT_BINDINGS`.
- New **live/e2e both-polarity gate** GREEN + falsified + registered + approved. (The existing
  `G-VERDICT-CONFIG` already covers the verdict in isolation — this adds the missing **wiring** gate.)
- No-DB suite still green; the driver already anticipates the output shape (`dangerous_configs`).

## What's already there (grounding)
- `verdict/dangerous_config.py`: the verdict (value axis + reachability axis; policy-keyed, never decides
  a bare key). Gate-covered in isolation by `G-VERDICT-CONFIG` (`tests/test_verdict_dangerous_config.py`).
- `collectors/secret_config.py`: records `ConfigItem` facts (name only — never judges danger).
- `dispatch/driver.py`: `_VERDICT_BINDINGS` wires 3 verdicts; result aggregation already reads
  `getattr(result, "dangerous_configs", None)` — the seam exists, the binding does not.

## The RED gate I author (before any build)
`G-VERDICT-CONFIG-E2E` — a captured/assembled scan graph with a `ConfigItem` on a reachable surface:
- **dangerous + reachable** (e.g. `debug=True` on a reachable resource) → **FIRES** `dangerous_config`.
- **safe** (`debug=False`) OR **dangerous-but-unreachable** → **SILENT** (two negative arms).
- **Falsification:** unbind `_run_dangerous_config` (or blank the policy) → the FIRE arm goes RED.

## Build steps (fleet)
1. **SPIKE + gate authoring (human):** confirm how `ConfigItem` facts reach the scan graph today (does
   `driver.scan` run the config collector, or only secrets?), and the reachability signal
   `dangerous_config.decide` expects. Author + register the RED e2e gate.
2. **Ensure config facts are collected** in the scan pipeline (wire the config collector into the front
   door if it isn't already), producing `ConfigItem` nodes with schema identity + provenance.
3. **Bind the verdict:** add `_run_dangerous_config` to `_VERDICT_BINDINGS` — extract `ConfigItem` facts +
   the reachable-surface signal from the graph and call `dangerous_config.decide(...)`, mirroring
   `_run_secret_reachable`. The result already flows through the aggregator (`dangerous_configs`).
4. **Falsify** (unbind → RED); run the full no-DB suite.
5. **Live:** `sentry scan` a repo with a dangerous, reachable config → the finding appears.
6. **Human §2:** register + approve.

## Guardrails
- Wall/§0: the collector records the config **fact**; the verdict's **policy** (deterministic) decides
  danger. The LLM never labels a value dangerous.
- §3: `ConfigItem` carries provenance + identity + `scan_id`.
- §10: builder adds only the binding/collector wiring; does not author/register the gate.

## Starter prompt (paste to launch this session)
> Read `docs/superpowers/plans/2026-07-07-gap2a-dangerous-config.md`, `verdict/dangerous_config.py`,
> `collectors/secret_config.py`, and the `_run_secret_reachable` binding in `dispatch/driver.py`. Branch off
> `main` as `gap2a-dangerous-config`. Goal: wire the existing `dangerous_config` verdict into the live scan
> so a dangerous config on a reachable surface FIRES / safe-or-unreachable stays SILENT. The RED e2e gate
> `G-VERDICT-CONFIG-E2E` and its fixture are already authored + registered — run it RED first, then ensure
> ConfigItem facts are collected and add `_run_dangerous_config` to `_VERDICT_BINDINGS` (mirror
> `_run_secret_reachable`) until GREEN. Do NOT edit `tests/`, `gate_registry.yaml`, or `schema/`, and do not
> let any code decide danger outside the verdict's policy. Run gates via `.venv/bin/python -m pytest`, paste
> output, confirm the no-DB suite is green, then a live scan. Stop for human approval — never approve or
> register yourself.
