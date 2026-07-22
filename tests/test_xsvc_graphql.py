"""G-XSVC-GRAPHQL — cross-service reachability over a GraphQL operation (INV-REACH-POS/NEG).

The unit builds collectors/xsvc_graphql.py — normalizing a client operation (mutation charge) and a
resolver endpoint to the SAME channel_id iff the operation/field matches. Correlator draws
CALLS_ENDPOINT on the match; the walk crosses into the resolver -> yaml.load. Both polarities (§1.4):
same operation FIRES, different operation stays SILENT. RED until the detector module exists. Shadow
in tests/_xsvc_helpers.py (immutable). No DB.
"""
from __future__ import annotations

from _xsvc_helpers import correlate_walk

import xsvc_graphql  # built by xsvc.graphql — RED (ModuleNotFound) until then

_ENDPOINT = {"operation": "mutation", "field": "charge", "kind": "graphql"}
_CALL_FIRE = {"code": "client.execute('mutation { charge(...) }')", "operation": "mutation",
              "field": "charge", "kind": "graphql"}
_CALL_SILENT = {"code": "client.execute('mutation { refund(...) }')", "operation": "mutation",
                "field": "refund", "kind": "graphql"}


def _run(call: dict) -> bool:
    fired, _ = correlate_walk(xsvc_graphql.recover_call_channel(call),
                              xsvc_graphql.recover_endpoint_channel(_ENDPOINT))
    return fired


def test_graphql_fire_same_operation_reaches_sink():
    assert _run(_CALL_FIRE), "matching GraphQL operation/field must FIRE across the boundary"


def test_graphql_silent_on_operation_mismatch():
    assert not _run(_CALL_SILENT), "a different field must recover a non-matching channel -> SILENT"


def test_graphql_both_polarities_required():
    fire, silent = _run(_CALL_FIRE), _run(_CALL_SILENT)
    assert fire and not silent, f"discrimination lost: fire={fire} silent={silent}"
