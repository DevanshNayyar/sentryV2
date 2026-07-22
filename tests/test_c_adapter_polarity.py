"""G-ADAPTER-POLARITY-C — INV-REACH-POS/NEG through Joern's c2cpg.

Drives the REAL joern_adapter.normalize over CAPTURED c2cpg output for a gold C handler: FIRES on
vulnerable (system()), SILENT on patched (puts()); CpgModule (the #include) tagged 'c' (RED until
language-aware). C stdlib calls resolve with no module qualifier, so the sink match is by short name
only. Both polarities (§1.4). See tests/_adapter_polarity_helpers.py. No DB.
"""
from __future__ import annotations

from _adapter_polarity_helpers import (assert_language_tagged, make_is_sink, normalize,
                                       reaches_sink)

_GOLD, _LANGUAGE, _ENTRY = "c_gold", "c", ["handle_request"]
_is_sink = make_is_sink("", "system")   # C: bare 'system', no module qualifier


def test_c_vulnerable_fires_through_adapter():
    assert reaches_sink(normalize(_GOLD, "vulnerable", _LANGUAGE, _ENTRY), _is_sink)[0]


def test_c_patched_stays_silent_through_adapter():
    assert not reaches_sink(normalize(_GOLD, "patched", _LANGUAGE, _ENTRY), _is_sink)[0]


def test_c_both_polarities_required():
    v = reaches_sink(normalize(_GOLD, "vulnerable", _LANGUAGE, _ENTRY), _is_sink)[0]
    p = reaches_sink(normalize(_GOLD, "patched", _LANGUAGE, _ENTRY), _is_sink)[0]
    assert v and not p, f"discrimination lost: vuln={v} patched={p}"


def test_c_adapter_tags_language():
    for pol in ("vulnerable", "patched"):
        assert_language_tagged(normalize(_GOLD, pol, _LANGUAGE, _ENTRY), _LANGUAGE, pol)
