"""G-ADAPTER-POLARITY-JAVA — INV-REACH-POS / INV-REACH-NEG through Joern's javasrc2cpg.

Per-language twin of G-ADAPTER-POLARITY, driving the REAL collectors/joern_adapter.py normalize
over CAPTURED javasrc2cpg output for a gold Java handler. The vulnerable handler resolves
java.lang.Runtime.exec (short name 'exec' -> FIRE); the patched handler resolves
java.lang.Runtime.gc (short name 'gc' != 'exec', same class -> SILENT). Additionally the adapter
must tag the emitted CpgModule (java.io.IOException import) with 'java' (RED until spine.joern-adapter
is language-aware). Both polarities required (§1.4); inputs
(fixtures/java_gold/{vulnerable,patched}.graphson.json) + expectations are immutable to the builder.
See tests/_adapter_polarity_helpers.py. Runs without a database.
"""
from __future__ import annotations

from _adapter_polarity_helpers import (assert_language_tagged, make_is_sink, normalize,
                                       reaches_sink)

_GOLD = "java_gold"
_LANGUAGE = "java"
_ENTRY_FUNCS = ["handleRequest"]
_is_sink = make_is_sink("Runtime", "exec")


def test_java_vulnerable_fires_through_adapter():
    fired, sink = reaches_sink(normalize(_GOLD, "vulnerable", _LANGUAGE, _ENTRY_FUNCS), _is_sink)
    assert fired, "known-bad must FIRE: adapter dropped the path to java.lang.Runtime.exec"


def test_java_patched_stays_silent_through_adapter():
    fired, sink = reaches_sink(normalize(_GOLD, "patched", _LANGUAGE, _ENTRY_FUNCS), _is_sink)
    assert not fired, f"known-safe must stay SILENT, but reached sink {sink!r}"


def test_java_both_polarities_required():
    vuln, _ = reaches_sink(normalize(_GOLD, "vulnerable", _LANGUAGE, _ENTRY_FUNCS), _is_sink)
    patched, _ = reaches_sink(normalize(_GOLD, "patched", _LANGUAGE, _ENTRY_FUNCS), _is_sink)
    assert vuln and not patched, f"discrimination lost: vuln={vuln} patched={patched}"


def test_java_adapter_tags_language():
    for polarity in ("vulnerable", "patched"):
        assert_language_tagged(normalize(_GOLD, polarity, _LANGUAGE, _ENTRY_FUNCS),
                               _LANGUAGE, polarity)
