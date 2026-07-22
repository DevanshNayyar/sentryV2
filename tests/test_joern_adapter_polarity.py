"""G-ADAPTER-POLARITY — INV-REACH-POS / INV-REACH-NEG through the Joern-backed CPG adapter.

This is the immutable, falsifiable gate for `spine.joern-adapter`. It is the counterpart
to G-FIXTURE-POLARITY (which exercises the AST `reachability_oracle`), but it drives the
REAL code under test: `collectors/joern_adapter.py`'s deterministic Joern->canonical
`normalize`. Sabotaging the adapter (drop RESOLVES_TO, mis-name the sink hop, etc.) turns
this RED — which is exactly what G-FIXTURE-POLARITY could NOT do (the reviewer's REJECT of
2026-07-01: the assigned gate never ran this unit's code).

Immutability (CLAUDE.md §1.5, Doc 12): the discriminating inputs are the CAPTURED Joern
exports in fixtures/pyyaml_gold/{vulnerable,patched}.graphson.json (real `joern-parse` +
`joern-export` output for the gold PyYAML fixtures), and the reachability walk + polarity
expectations live HERE in tests/ — a directory the builder may not edit. The only
builder-editable thing in the loop is the adapter itself, the code this gate certifies.

JVM-free: the exports are captured, so the load-bearing normalize is exercised anywhere.
The end-to-end live-Joern drive is proven separately in the unit build log.

Both polarities are required (§1.4). The ONLY difference between the two captured graphs is
one hop: vulnerable resolves `yaml.load` (short name `load` -> FIRE); patched resolves
`yaml.safe_load` (short name `safe_load` != `load` -> SILENT). The SILENT case is what
proves the normalizer preserves the discriminating hop — a walk that always fires would
pass the FIRE case alone. Runs without a database.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from joern_adapter import JoernCpgAdapter

_GOLD = Path(__file__).resolve().parents[1] / "fixtures" / "pyyaml_gold"

# Gold-case sink and entry (fixtures/pyyaml_gold/expected.json). Held here, immutable to
# the builder: a reached CpgMethod whose short name is `load` resolved in module `yaml`.
_SINK_MODULE = "yaml"
_SINK_FUNCTION = "load"
_ENTRY_FUNCS = ["handle_request"]


def _reaches_sink(batch: dict) -> tuple[bool, str | None]:
    """Walk the EMITTED canonical edges from every EntryPoint; return (fired, sink_fullname).

    EntryPoint -ENTERS_AT-> CpgMethod -CONTAINS_CALL-> CpgCall -RESOLVES_TO-> CpgMethod ...
    Sink = a reached CpgMethod with short name == _SINK_FUNCTION resolved in _SINK_MODULE.
    """
    enters: set[str] = set()
    contains: dict[str, list[str]] = {}
    resolves: dict[str, str] = {}
    for e in batch["edges"]:
        if e.rtype == "ENTERS_AT":
            enters.add(e.to_key["full_name"])
        elif e.rtype == "CONTAINS_CALL":
            contains.setdefault(e.from_key["full_name"], []).append(e.to_key["uid"])
        elif e.rtype == "RESOLVES_TO":
            resolves[e.from_key["uid"]] = e.to_key["full_name"]
    seen: set[str] = set()
    stack = list(enters)
    while stack:
        m = stack.pop()
        if m in seen:
            continue
        seen.add(m)
        if m.rsplit(".", 1)[-1] == _SINK_FUNCTION and _SINK_MODULE in m:
            return True, m
        for uid in contains.get(m, []):
            callee = resolves.get(uid)
            if callee:
                stack.append(callee)
    return False, None


def _normalize(polarity: str) -> dict:
    export = json.loads((_GOLD / f"{polarity}.graphson.json").read_text())
    return JoernCpgAdapter(f"joern-{polarity}", "goldcommit").normalize(export, _ENTRY_FUNCS)


def test_vulnerable_fires_through_adapter():
    """Known-bad: the adapter's normalize preserves the yaml.load hop -> sink reached (TP)."""
    fired, sink = _reaches_sink(_normalize("vulnerable"))
    assert fired, "known-bad must FIRE: adapter dropped the path to yaml.load"
    assert sink is not None and sink.rsplit(".", 1)[-1] == _SINK_FUNCTION and _SINK_MODULE in sink


def test_patched_stays_silent_through_adapter():
    """Known-safe: patched resolves yaml.safe_load, not load -> no path to sink (TN)."""
    fired, sink = _reaches_sink(_normalize("patched"))
    assert not fired, f"known-safe must stay SILENT, but reached sink {sink!r}"


def test_both_polarities_required():
    """Both sides together — a positive-only pass is a fail (§1.4)."""
    vuln_fired, _ = _reaches_sink(_normalize("vulnerable"))
    patched_fired, _ = _reaches_sink(_normalize("patched"))
    assert vuln_fired and not patched_fired, (
        "both-polarity discrimination lost: "
        f"vulnerable_fired={vuln_fired} patched_fired={patched_fired}"
    )
