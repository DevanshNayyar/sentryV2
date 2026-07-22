"""Shared, immutable helpers for the per-language G-ADAPTER-POLARITY-<LANG> gates.

NOT a test module: the leading underscore keeps pytest from collecting it (its
`python_files = test_*.py`). It lives in tests/ so it is immutable to the fleet builder,
exactly like each gate file — the builder-editable code in the loop is the adapter alone.

Every language gate is the SAME falsifiable shape (drives collectors/joern_adapter.py's real
`normalize` over a CAPTURED per-language Joern export), parameterized by the language, the
gold fixture dir, the entry function(s), and the discriminating sink (module + short name).
Two properties, both required (CLAUDE.md §1.4):

  * POLARITY (regression): the vulnerable capture RESOLVES the sink; the patched capture
    resolves a benign same-module function whose short name != the sink -> unreachable.
  * LANGUAGE (RED-until-built): the adapter must be constructed WITH its source language and
    tag emitted CpgModule nodes with it (today __init__ takes no `language` and hardcodes
    'python'). RED until spine.joern-adapter threads the language through.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from joern_adapter import JoernCpgAdapter

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def make_is_sink(sink_module: str, sink_function: str):
    """A format-robust sink predicate over a resolved method full_name. Joern's frontends
    name the same call differently — Go 'os/exec.Command', Java
    'java.lang.Runtime.exec:java.lang.Process(java.lang.String)', JS 'child_process:exec' —
    so split on any of . : / ( ) and require the sink's short name to be an exact token AND
    the module to appear in the full_name. Rejects the patched near-miss (execFile, LookPath,
    gc, safe_load) because its short name is a different token."""
    def _is(full_name: str | None) -> bool:
        toks = re.split(r"[.:/()]", full_name or "")
        return sink_function in toks and sink_module in (full_name or "")
    return _is


def reaches_sink(batch: dict, is_sink) -> tuple[bool, str | None]:
    """Walk EMITTED canonical edges from every EntryPoint; return (fired, sink_fullname).
    EntryPoint -ENTERS_AT-> CpgMethod -CONTAINS_CALL-> CpgCall -RESOLVES_TO-> CpgMethod ..."""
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
        if not m or m in seen:
            continue
        seen.add(m)
        if is_sink(m):
            return True, m
        for uid in contains.get(m, []):
            callee = resolves.get(uid)
            if callee:
                stack.append(callee)
    return False, None


def normalize(gold: str, polarity: str, language: str, entry_funcs: list[str]) -> dict:
    """Run the REAL adapter over the captured export, constructed WITH the source language
    (the interface the builder must provide -> RED until then)."""
    export = json.loads((_FIXTURES / gold / f"{polarity}.graphson.json").read_text())
    return JoernCpgAdapter(f"{gold}-{polarity}", "goldcommit", language=language).normalize(
        export, entry_funcs)


def assert_language_tagged(batch: dict, language: str, polarity: str) -> None:
    """CpgModule nodes must carry the source language, not a hardcoded 'python'."""
    mods = [n for n in batch["nodes"] if n.label == "CpgModule"]
    assert mods, f"{polarity}: expected CpgModule nodes from the imports"
    bad = [m.props.get("language") for m in mods if m.props.get("language") != language]
    assert not bad, (
        f"{polarity}: CpgModule nodes must be tagged language={language!r}, got {bad!r} "
        "(adapter is not language-aware yet)"
    )
