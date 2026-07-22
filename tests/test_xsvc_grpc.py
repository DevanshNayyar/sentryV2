"""G-XSVC-GRPC — cross-service reachability over a gRPC channel (INV-REACH-POS/NEG).

Per-protocol twin of the spine HTTP proof. The unit builds collectors/xsvc_grpc.py — the gRPC
channel-RECOVERY detector — which normalizes an outbound stub call AND a target endpoint to the
SAME channel_id iff they name the same fully-qualified rpc (package.Service/Method). The generic
Correlator (collectors/correlate.py) then draws CALLS_ENDPOINT on the match, and the walk crosses
into billing's handler -> yaml.load.

Both polarities (§1.4): a call to the SAME rpc as the endpoint FIRES across the boundary; a call
to a DIFFERENT rpc recovers a different channel -> no match -> SILENT. RED until the detector
module exists (ModuleNotFound), then the recovery must be REAL: a detector that returned a
constant channel would FIRE but also wrongly fire the mismatch (fails SILENT). Shadow + walk in
tests/_xsvc_helpers.py are immutable to the builder. Runs without a database.
"""
from __future__ import annotations

from _xsvc_helpers import correlate_walk

import xsvc_grpc  # built by xsvc.grpc — RED (ModuleNotFound) until then

# billing exposes rpc billing.Billing/Charge; web calls it (FIRE) or billing.Billing/Refund (SILENT)
_ENDPOINT = {"service": "billing.Billing", "method": "Charge", "kind": "grpc"}
_CALL_FIRE = {"code": "stub.Charge(req)", "target": "billing.Billing/Charge", "kind": "grpc"}
_CALL_SILENT = {"code": "stub.Refund(req)", "target": "billing.Billing/Refund", "kind": "grpc"}


def _run(call: dict) -> bool:
    call_ch = xsvc_grpc.recover_call_channel(call)
    ep_ch = xsvc_grpc.recover_endpoint_channel(_ENDPOINT)
    fired, _counts = correlate_walk(call_ch, ep_ch)
    return fired


def test_grpc_fire_same_rpc_reaches_sink():
    assert _run(_CALL_FIRE), "matching gRPC rpc must FIRE across the service boundary"


def test_grpc_silent_on_rpc_mismatch():
    assert not _run(_CALL_SILENT), "a different rpc must recover a non-matching channel -> SILENT"


def test_grpc_both_polarities_required():
    fire, silent = _run(_CALL_FIRE), _run(_CALL_SILENT)
    assert fire and not silent, f"discrimination lost: fire={fire} silent={silent}"
