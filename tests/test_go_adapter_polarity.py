"""G-ADAPTER-POLARITY-GO — INV-REACH-POS / INV-REACH-NEG through Joern's gosrc2cpg.

Per-language twin of G-ADAPTER-POLARITY, driving the REAL collectors/joern_adapter.py normalize
over CAPTURED gosrc2cpg output for a gold Go service. The vulnerable handler resolves
os/exec.Command (short name 'Command' -> FIRE); the patched handler resolves os/exec.LookPath
(short name 'LookPath' != 'Command', same module -> SILENT). Additionally the adapter must tag
emitted CpgModule nodes with 'go' (RED until spine.joern-adapter is language-aware). Both polarities
required (§1.4); inputs (fixtures/go_gold/{vulnerable,patched}.graphson.json, real
joern-parse --language golang) + expectations are immutable to the builder.
See tests/_adapter_polarity_helpers.py. Runs without a database.
"""
from __future__ import annotations

from _adapter_polarity_helpers import (assert_language_tagged, make_is_sink, normalize,
                                       reaches_sink)

_GOLD = "go_gold"
_LANGUAGE = "go"
_ENTRY_FUNCS = ["handleRequest"]
_is_sink = make_is_sink("exec", "Command")


def test_go_vulnerable_fires_through_adapter():
    fired, sink = reaches_sink(normalize(_GOLD, "vulnerable", _LANGUAGE, _ENTRY_FUNCS), _is_sink)
    assert fired, "known-bad must FIRE: adapter dropped the path to os/exec.Command"


def test_go_patched_stays_silent_through_adapter():
    fired, sink = reaches_sink(normalize(_GOLD, "patched", _LANGUAGE, _ENTRY_FUNCS), _is_sink)
    assert not fired, f"known-safe must stay SILENT, but reached sink {sink!r}"


def test_go_both_polarities_required():
    vuln, _ = reaches_sink(normalize(_GOLD, "vulnerable", _LANGUAGE, _ENTRY_FUNCS), _is_sink)
    patched, _ = reaches_sink(normalize(_GOLD, "patched", _LANGUAGE, _ENTRY_FUNCS), _is_sink)
    assert vuln and not patched, f"discrimination lost: vuln={vuln} patched={patched}"


def test_go_adapter_tags_language():
    for polarity in ("vulnerable", "patched"):
        assert_language_tagged(normalize(_GOLD, polarity, _LANGUAGE, _ENTRY_FUNCS),
                               _LANGUAGE, polarity)
