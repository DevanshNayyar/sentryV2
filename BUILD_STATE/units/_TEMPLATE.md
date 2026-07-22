# unit: <id>   (copy this file to BUILD_STATE/units/<id>.md when a unit starts)

- **track:** <track name from BACKLOG.yaml>
- **spec:** <the §/contract this unit implements — e.g. Doc 21 §8 / INTERFACES I3>
- **gate:** <gate id from BACKLOG.yaml; both-polarity required>
- **depends_on:** <unit ids that must be green first>
- **builder:** <agent id/model> · **reviewer:** <different agent id/model>
- **status:** todo | building | review | debug | green | approved | blocked

## Build log (builder writes)
- what was built (files touched):
- both-polarity fixture (FIRE path + SILENT path):
- gate run (PASTE real output — CLAUDE.md §1.3):
```
<pytest output here>
```

## Review verdict (REVIEWER — a different agent — appends; never the builder)
- [ ] gate re-run GREEN (pasted)
- [ ] fixture falsified: sabotaged → RED → restored → GREEN (Doc 12)
- [ ] interface-contract + schema conformance holds (INTERFACES.md)
- [ ] CHEAT CHECK: builder did NOT weaken the gate/fixture to pass (CLAUDE.md §1.5)
- verdict: ACCEPT | REJECT (reason):

## Debug log (only if escalated; debugger appends; bounded loop)
- iteration / failing assertion / fix / result:
- if exhausted → escalate to human with this report; NEVER fake green.

## Approval (human only)
- approved_by / date / commit:
