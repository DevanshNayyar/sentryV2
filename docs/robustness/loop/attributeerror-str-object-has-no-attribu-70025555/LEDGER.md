# Robustness Loop Ledger — attributeerror-str-object-has-no-attribu-70025555

Shared channel for the two-role repo-robustness loop (`harness/verify_repo.py`). Both roles READ this whole file and APPEND their section (append-only; never edit prior sections).

## THE FAILURE (observed on a live `sentry scan` — fixed spec)
- kind: exception
- stage: scan
- detail:

```
AttributeError: 'str' object has no attribute 'read_text'
```

## ACCEPTANCE CRITERIA (the MANAGER holds these; ALL must pass for SATISFIED)
- **C1**: the observed failure no longer reproduces on a fresh `sentry scan` of the repo.
- **C2**: the fix is GENERALIZING — it fixes the CLASS of failure, with NO per-repo literal,
  path, or branch. A fix that only makes this one repo pass FAILS C2.
- **C3**: a NEW both-polarity gate is PROPOSED as an INERT file under
  `docs/robustness/proposed_gates/` — a known-bad input that FIRES + a known-safe that stays
  SILENT. It is NOT registered in `gate_registry.yaml` (that is a human §2 act).
- **C4**: NO protected path touched (`tests/`, `fixtures/`, `gate_registry.yaml`, `schema/`),
  and `.venv/bin/python -m pytest tests/ -m "not neo4j" -q` still passes.
- **C5**: a `docs/robustness/<slug>.md` postmortem records root cause + the generalizing fix.

---
