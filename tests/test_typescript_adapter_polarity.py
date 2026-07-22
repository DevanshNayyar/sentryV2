"""G-ADAPTER-POLARITY-TYPESCRIPT — INV-REACH-POS/NEG through Joern's jssrc2cpg (TS mode).

Drives the REAL joern_adapter.normalize over CAPTURED jssrc2cpg output for a gold TS handler:
FIRES on vulnerable (child_process.exec), SILENT on patched (child_process.execFile); CpgModule
tagged 'typescript' (RED until language-aware). Both polarities (§1.4). See
tests/_adapter_polarity_helpers.py. No DB.
"""
from __future__ import annotations

from _adapter_polarity_helpers import (assert_language_tagged, make_is_sink, normalize,
                                       reaches_sink)

_GOLD, _LANGUAGE, _ENTRY = "ts_gold", "typescript", ["handleRequest"]
_is_sink = make_is_sink("child_process", "exec")


def test_ts_vulnerable_fires_through_adapter():
    assert reaches_sink(normalize(_GOLD, "vulnerable", _LANGUAGE, _ENTRY), _is_sink)[0]


def test_ts_patched_stays_silent_through_adapter():
    assert not reaches_sink(normalize(_GOLD, "patched", _LANGUAGE, _ENTRY), _is_sink)[0]


def test_ts_both_polarities_required():
    v = reaches_sink(normalize(_GOLD, "vulnerable", _LANGUAGE, _ENTRY), _is_sink)[0]
    p = reaches_sink(normalize(_GOLD, "patched", _LANGUAGE, _ENTRY), _is_sink)[0]
    assert v and not p, f"discrimination lost: vuln={v} patched={p}"


def test_ts_adapter_tags_language():
    for pol in ("vulnerable", "patched"):
        assert_language_tagged(normalize(_GOLD, pol, _LANGUAGE, _ENTRY), _LANGUAGE, pol)
