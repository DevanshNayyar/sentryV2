"""G-CP-SINK-CATALOG — argument-sensitive sink decision (the Loader-kwarg discriminator).

The unit builds dispatch/sink_catalog.py::is_dangerous(sink) (arg-safety predicate) and
verdict/reachable_dangerous_sink.py::decide(sinks, reachable_methods) (registers into the hub).
The subtlety a naive build gets wrong (Doc 23 §4): yaml.load(Loader=FullLoader) is UNSAFE,
yaml.load(Loader=SafeLoader) is SAFE — BOTH call yaml.load. Two independent axes, both polarities:
  * arg axis: FullLoader dangerous, SafeLoader NOT dangerous (a symbol-only catalog fails this).
  * reachability axis: a dangerous+reachable sink FIRES; the SAME dangerous sink UNreachable is SILENT.
Falsify: drop the arg predicate (symbol-only) -> the SafeLoader assert goes RED; ignore
reachability -> the unreachable assert goes RED. No database.
RED until dispatch/sink_catalog.py + verdict/reachable_dangerous_sink.py exist.
"""
from __future__ import annotations

from dispatch import sink_catalog  # RED until built
import reachable_dangerous_sink as rds  # verdict/reachable_dangerous_sink.py — RED until built


def _sink(loader):
    return {"fqn": "yaml.load", "enclosing_method": "app.load_yaml",
            "args": [{"name": "Loader", "value": loader}]}


def test_catalog_arg_predicate_both_polarities():
    assert sink_catalog.is_dangerous(_sink("FullLoader")) is True
    assert sink_catalog.is_dangerous(_sink("SafeLoader")) is False


def test_fires_when_dangerous_and_reachable():
    r = rds.decide([_sink("FullLoader")], reachable_methods={"app.load_yaml"})
    assert r.fired, "FullLoader sink reachable from an exposed entry point must FIRE"


def test_silent_when_arg_is_safe():
    r = rds.decide([_sink("SafeLoader")], reachable_methods={"app.load_yaml"})
    assert not r.fired, "SafeLoader must stay SILENT even when reachable (arg predicate)"


def test_silent_when_unreachable():
    r = rds.decide([_sink("FullLoader")], reachable_methods=set())
    assert not r.fired, "an unreachable dangerous sink must stay SILENT"
