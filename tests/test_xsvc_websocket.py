"""G-XSVC-WEBSOCKET — cross-service reachability over a WebSocket path (INV-REACH-POS/NEG).

The unit builds collectors/xsvc_websocket.py — normalizing a client connection (ws:///ws/charge) and
the server handler endpoint to the SAME channel_id iff the ws path matches. Correlator draws
CALLS_ENDPOINT on the match; the walk crosses into the handler -> yaml.load. Both polarities (§1.4):
same path FIRES, different path stays SILENT. RED until the detector module exists. Shadow in
tests/_xsvc_helpers.py (immutable). No DB.
"""
from __future__ import annotations

from _xsvc_helpers import correlate_walk

import xsvc_websocket  # built by xsvc.websocket — RED (ModuleNotFound) until then

_ENDPOINT = {"path": "/ws/charge", "kind": "websocket"}
_CALL_FIRE = {"code": "websocket.connect('ws://billing/ws/charge')", "path": "/ws/charge",
              "kind": "websocket"}
_CALL_SILENT = {"code": "websocket.connect('ws://billing/ws/refund')", "path": "/ws/refund",
                "kind": "websocket"}


def _run(call: dict) -> bool:
    fired, _ = correlate_walk(xsvc_websocket.recover_call_channel(call),
                              xsvc_websocket.recover_endpoint_channel(_ENDPOINT))
    return fired


def test_websocket_fire_same_path_reaches_sink():
    assert _run(_CALL_FIRE), "matching WebSocket path must FIRE across the boundary"


def test_websocket_silent_on_path_mismatch():
    assert not _run(_CALL_SILENT), "a different ws path must recover a non-matching channel -> SILENT"


def test_websocket_both_polarities_required():
    fire, silent = _run(_CALL_FIRE), _run(_CALL_SILENT)
    assert fire and not silent, f"discrimination lost: fire={fire} silent={silent}"
