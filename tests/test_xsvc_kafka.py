"""G-XSVC-KAFKA — cross-service reachability over a Kafka topic (INV-REACH-POS/NEG).

The unit builds collectors/xsvc_kafka.py — the Kafka channel-recovery detector — normalizing a
producer's send(topic) and a consumer endpoint's subscription to the SAME channel_id iff the topic
matches. Correlator draws CALLS_ENDPOINT on the match; the walk crosses producer -> consumer handler
-> yaml.load. Both polarities (§1.4): same topic FIRES, different topic stays SILENT. RED until the
detector module exists. Shadow in tests/_xsvc_helpers.py (immutable). No DB.
"""
from __future__ import annotations

from _xsvc_helpers import correlate_walk

import xsvc_kafka  # built by xsvc.kafka — RED (ModuleNotFound) until then

_ENDPOINT = {"topic": "charges", "kind": "kafka"}
_CALL_FIRE = {"code": "producer.send('charges', payload)", "topic": "charges", "kind": "kafka"}
_CALL_SILENT = {"code": "producer.send('refunds', payload)", "topic": "refunds", "kind": "kafka"}


def _run(call: dict) -> bool:
    fired, _ = correlate_walk(xsvc_kafka.recover_call_channel(call),
                              xsvc_kafka.recover_endpoint_channel(_ENDPOINT))
    return fired


def test_kafka_fire_same_topic_reaches_sink():
    assert _run(_CALL_FIRE), "producing to the consumed topic must FIRE across the boundary"


def test_kafka_silent_on_topic_mismatch():
    assert not _run(_CALL_SILENT), "a different topic must recover a non-matching channel -> SILENT"


def test_kafka_both_polarities_required():
    fire, silent = _run(_CALL_FIRE), _run(_CALL_SILENT)
    assert fire and not silent, f"discrimination lost: fire={fire} silent={silent}"
