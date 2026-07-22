"""G-XSVC-HTTP — cross-service reachability over an HTTP channel (INV-REACH-POS/NEG).

The unit builds collectors/xsvc_http.py — the HTTP channel-recovery detector — normalizing an
outbound client call (requests.post('/charge')) and the target endpoint to the SAME channel_id
('POST /charge') iff method+route agree. Correlator draws CALLS_ENDPOINT on the match; the walk
crosses into billing -> yaml.load. Both polarities (§1.4): same route FIRES, different route stays
SILENT. RED until the detector module exists. Shadow in tests/_xsvc_helpers.py (immutable). No DB.
"""
from __future__ import annotations

from _xsvc_helpers import correlate_walk

import xsvc_http  # built by xsvc.http — RED (ModuleNotFound) until then

_ENDPOINT = {"http_method": "POST", "route": "/charge", "kind": "http"}
_CALL_FIRE = {"code": "requests.post('/charge', json=body)", "http_method": "POST",
              "route": "/charge", "kind": "http"}
_CALL_SILENT = {"code": "requests.post('/refund', json=body)", "http_method": "POST",
                "route": "/refund", "kind": "http"}


def _run(call: dict) -> bool:
    fired, _ = correlate_walk(xsvc_http.recover_call_channel(call),
                              xsvc_http.recover_endpoint_channel(_ENDPOINT))
    return fired


def test_http_fire_same_route_reaches_sink():
    assert _run(_CALL_FIRE), "matching HTTP method+route must FIRE across the boundary"


def test_http_silent_on_route_mismatch():
    assert not _run(_CALL_SILENT), "a different route must recover a non-matching channel -> SILENT"


def test_http_both_polarities_required():
    fire, silent = _run(_CALL_FIRE), _run(_CALL_SILENT)
    assert fire and not silent, f"discrimination lost: fire={fire} silent={silent}"
