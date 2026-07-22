"""G-XSVC-RABBITMQ — cross-service reachability over a RabbitMQ queue (INV-REACH-POS/NEG).

The unit builds collectors/xsvc_rabbitmq.py — normalizing a publisher's basic_publish(routing_key)
and a consumer endpoint's queue binding to the SAME channel_id iff the queue/routing key matches.
Correlator draws CALLS_ENDPOINT on the match; the walk crosses publisher -> consumer handler ->
yaml.load. Both polarities (§1.4): same queue FIRES, different queue stays SILENT. RED until the
detector module exists. Shadow in tests/_xsvc_helpers.py (immutable). No DB.
"""
from __future__ import annotations

from _xsvc_helpers import correlate_walk

import xsvc_rabbitmq  # built by xsvc.rabbitmq — RED (ModuleNotFound) until then

_ENDPOINT = {"queue": "charge.q", "kind": "rabbitmq"}
_CALL_FIRE = {"code": "channel.basic_publish(routing_key='charge.q')", "queue": "charge.q",
              "kind": "rabbitmq"}
_CALL_SILENT = {"code": "channel.basic_publish(routing_key='refund.q')", "queue": "refund.q",
                "kind": "rabbitmq"}


def _run(call: dict) -> bool:
    fired, _ = correlate_walk(xsvc_rabbitmq.recover_call_channel(call),
                              xsvc_rabbitmq.recover_endpoint_channel(_ENDPOINT))
    return fired


def test_rabbitmq_fire_same_queue_reaches_sink():
    assert _run(_CALL_FIRE), "publishing to the consumed queue must FIRE across the boundary"


def test_rabbitmq_silent_on_queue_mismatch():
    assert not _run(_CALL_SILENT), "a different queue must recover a non-matching channel -> SILENT"


def test_rabbitmq_both_polarities_required():
    fire, silent = _run(_CALL_FIRE), _run(_CALL_SILENT)
    assert fire and not silent, f"discrimination lost: fire={fire} silent={silent}"
