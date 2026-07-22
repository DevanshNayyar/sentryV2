"""G-ADAPTER-POLARITY-CSHARP — INV-REACH-POS/NEG through Joern's csharpsrc2cpg.

Drives the REAL joern_adapter.normalize over CAPTURED csharpsrc2cpg output for a gold C# handler:
FIRES on vulnerable (Process.Start -> resolves to a call named 'Start'), SILENT on patched
(Debug.WriteLine); CpgModule (System.Diagnostics) tagged 'csharp' (RED until language-aware).
csharpsrc2cpg leaves the namespace unresolved, so the sink match is by short name 'Start'. Both
polarities (§1.4). See tests/_adapter_polarity_helpers.py. No DB.
"""
from __future__ import annotations

from _adapter_polarity_helpers import (assert_language_tagged, make_is_sink, normalize,
                                       reaches_sink)

_GOLD, _LANGUAGE, _ENTRY = "csharp_gold", "csharp", ["HandleRequest"]
_is_sink = make_is_sink("", "Start")   # Process.Start -> <unresolvedNamespace>.Start


def test_csharp_vulnerable_fires_through_adapter():
    assert reaches_sink(normalize(_GOLD, "vulnerable", _LANGUAGE, _ENTRY), _is_sink)[0]


def test_csharp_patched_stays_silent_through_adapter():
    assert not reaches_sink(normalize(_GOLD, "patched", _LANGUAGE, _ENTRY), _is_sink)[0]


def test_csharp_both_polarities_required():
    v = reaches_sink(normalize(_GOLD, "vulnerable", _LANGUAGE, _ENTRY), _is_sink)[0]
    p = reaches_sink(normalize(_GOLD, "patched", _LANGUAGE, _ENTRY), _is_sink)[0]
    assert v and not p, f"discrimination lost: vuln={v} patched={p}"


def test_csharp_adapter_tags_language():
    for pol in ("vulnerable", "patched"):
        assert_language_tagged(normalize(_GOLD, pol, _LANGUAGE, _ENTRY), _LANGUAGE, pol)
