"""G-VERDICT-SECRET — leaked secret reachable from an exposed entry point (INV-REACH-POS/NEG).

The unit builds verdict/secret_reachable.py::decide — a deterministic query that FIRES iff a Secret
FACT's containing method is reachable from an exposed EntryPoint (the Wall: the collector records the
Secret fact; the verdict decides reachability). Both polarities (§1.4): a secret in a method reached
from the entry point FIRES; the SAME secret in an isolated (unreached) method stays SILENT — so a
decide() that ignored reachability and fired on any secret would fail the SILENT case.

Shadow is built through collectors/framework.py (schema-valid facts, below the Wall); the gate
imports the verdict (RED = ModuleNotFound until built). Runs without a database.
"""
from __future__ import annotations

import framework as fw

import secret_reachable  # built by verdict.secret-reachable — RED (ModuleNotFound) until then

_SCAN, _COMMIT = "secret-scan", "deadbeef"
_LEAK_METHOD = "app.config.load_creds"     # the method that holds the leaked secret


def _shadow(reachable: bool) -> dict:
    """One service: an exposed handler; the secret-bearing method is CONTAINS_CALL/RESOLVES_TO
    reachable from it (FIRE) or a disconnected island (SILENT). Only the one edge differs."""
    c = fw.Collector(_SCAN, _COMMIT, service_id="svc-api")
    c.emit_node("Service", {"name": "api", "primary_language": "python",
                            "framework": "flask", "root_path": "services/api",
                            "provenance": "declared"})
    c.emit_node("CpgMethod", {"full_name": "app.handler", "name": "handler",
                              "cpg_type": "METHOD", "is_external": False, "provenance": "proven"})
    c.emit_node("CpgMethod", {"full_name": _LEAK_METHOD, "name": "load_creds",
                              "cpg_type": "METHOD", "is_external": False, "provenance": "proven"})
    ep = f"{_SCAN}|ENTRYPOINT|app.handler"
    c.emit_node("EntryPoint", {"uid": ep, "kind": "http", "method_full_name": "app.handler",
                               "exposure": "exposed", "provenance": "declared"})
    c.emit_node("Secret", {"fingerprint": "sha256:deadbeef", "location": "app/config.py:5",
                           "kind": "aws_access_key", "provenance": "proven"})
    c.emit_edge("ENTERS_AT", "EntryPoint", {"scan_id": _SCAN, "uid": ep},
                "CpgMethod", {"scan_id": _SCAN, "full_name": "app.handler"},
                {"provenance": "declared"})
    call = f"{_SCAN}|CALL|app.py|9|4"
    c.emit_node("CpgCall", {"uid": call, "cpg_type": "CALL", "method_full_name": _LEAK_METHOD,
                            "dispatch": "STATIC_DISPATCH", "line": 9, "column": 4,
                            "code": "load_creds()", "provenance": "proven"})
    if reachable:
        c.emit_edge("CONTAINS_CALL", "CpgMethod", {"scan_id": _SCAN, "full_name": "app.handler"},
                    "CpgCall", {"scan_id": _SCAN, "uid": call}, {"provenance": "proven"})
        c.emit_edge("RESOLVES_TO", "CpgCall", {"scan_id": _SCAN, "uid": call},
                    "CpgMethod", {"scan_id": _SCAN, "full_name": _LEAK_METHOD},
                    {"provenance": "proven"})
    # secrets carry the method that holds them (from the Secret location -> enclosing method)
    return {"edges": c.edges, "secrets": [{"location": "app/config.py:5",
                                           "method_full_name": _LEAK_METHOD}]}


def test_secret_fires_when_reachable():
    b = _shadow(reachable=True)
    r = secret_reachable.decide(b["edges"], b["secrets"])
    assert r.fired, "a secret in a method reachable from an exposed entry point must FIRE"


def test_secret_silent_when_isolated():
    b = _shadow(reachable=False)
    r = secret_reachable.decide(b["edges"], b["secrets"])
    assert not r.fired, "the same secret in an unreachable method must stay SILENT"


def test_secret_both_polarities_required():
    fire = secret_reachable.decide(_shadow(True)["edges"], _shadow(True)["secrets"]).fired
    silent = secret_reachable.decide(_shadow(False)["edges"], _shadow(False)["secrets"]).fired
    assert fire and not silent, f"discrimination lost: fire={fire} silent={silent}"
