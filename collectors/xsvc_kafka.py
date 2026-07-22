"""
Doc 21 §7 L4 — Kafka cross-service channel-recovery detector (xsvc.kafka unit).

The message-broker twin of `xsvc_http` / `xsvc_grpc`. Where the HTTP detector recovers the
`"<METHOD> <route>"` channel a client call targets and the gRPC detector the
`"<package.Service>/<Method>"` rpc, this recovers the Kafka channel_id a producer `send`
targets — the TOPIC it publishes to. The Correlator
(`collectors/correlate.py::correlate_calls`) then draws the cross-service `CALLS_ENDPOINT`
edge iff a call's recovered channel equals an Endpoint's (Doc 21 §7), letting the flagship
reachability walk cross the producer→consumer boundary with no new traversal logic.

It is a pure detector — it returns inert channel strings and writes NOTHING (no node, no
edge, and NEVER a Finding — CLAUDE.md §0). The graph write is the Correlator's job, through
`framework.py` (normalize-before-write). Keeping recovery separate from emission is what lets
ONE Correlator stitch every protocol's channels with no per-protocol write logic (I4).

The two sides carry different signal, so they recover differently and honestly (the unit's
task, verbatim: "recover Kafka channel_id (topic) from producer send + consumer"):
  * the PRODUCER SIDE is raw call source (a `CpgCall.code`): the topic is RECOVERED by parsing
    the actual publish call (`producer.send('charges', payload)`,
    `producer.produce(topic='charges', value=v)`), never read off a pre-parsed field — exactly
    as `xsvc_http` parses the verb+URL and `xsvc_grpc` the method out of the call source rather
    than trusting a `topic` a caller might have pre-filled. The call source is authoritative:
    a stale `topic` field disagreeing with what the code actually publishes to is ignored in
    favour of the code (`send('refunds', ...)` recovers `refunds` regardless of a `topic` hint);
  * the CONSUMER SIDE is already a structured, recovered fact (a route/broker detector produced
    the Endpoint's subscription `topic`), so it reads the topic from its canonical field.
Both sides are funneled through the ONE `_kafka_channel` normalizer, so "same topic" always
produces byte-equal channel strings and "different topic" always produces a mismatch.

A call whose `code` is not a recognizable producer publish, or whose topic is a non-literal
(built from a variable), recovers NO channel (returns None) — an honest absence that never
matches, rather than a guessed channel. `correlate_walk` treats a None channel as
un-correlatable.

Both polarities (§1.4): a producer publishing to the SAME topic the consumer subscribes to
recovers the matching channel and FIRES across the boundary to the sink; a producer publishing
to a DIFFERENT topic recovers a non-matching channel and stays SILENT. A constant-channel
cheat fails the SILENT case (it would match everything), which is exactly what the G-XSVC-KAFKA
gate's topic-mismatch polarity guards against; sabotaging the topic-parse turns the SILENT case
into a false FIRE (RED), and dropping the recovery breaks the FIRE case (RED).
"""
from __future__ import annotations

import re

# Kafka producer publish methods across the common client libraries: `send` (kafka-python,
# aiokafka), `produce` (confluent-kafka), and `send_and_wait` (aiokafka). The topic is the
# first positional argument, or a `topic=` keyword. A non-producer callee (`logger.info(...)`,
# a business call) is not a publish and recovers no channel.
_PRODUCER_METHODS = frozenset({"send", "produce", "send_and_wait"})

# Every string literal in a fragment, in order. Tolerates the r/b/f/u prefixes and either quote
# style; `[^'"]*` stops at the closing quote so each literal is captured whole.
_STRING_LITERAL = re.compile(r"""[rbufRBUF]{0,2}['"]([^'"]*)['"]""")
# The `topic=` keyword form, so a `send(value=v, topic='charges')` still recovers correctly
# rather than by argument position.
_TOPIC_KWARG = re.compile(r"""topic\s*=\s*[rbufRBUF]{0,2}['"]([^'"]*)['"]""")

# Kafka channels a call/endpoint may be stamped with by the inventory. `kafka` is the concrete
# spelling; an absent kind is tolerated (single-protocol scans). A non-Kafka kind recovers none.
_KAFKA_KINDS = frozenset({"kafka"})


def _kafka_channel(topic: str | None) -> str | None:
    """The ONE Kafka channel_id builder used by BOTH sides: the normalized TOPIC name.

    Strips surrounding whitespace so a producer literal and a consumer subscription compare
    byte-equal iff they name the same topic. Returns None if the topic is missing/empty, so an
    incomplete signal recovers no channel (an honest non-match) rather than a partial one.
    Funneling both sides here is what guarantees format agreement on a true match."""
    if topic is None:
        return None
    t = topic.strip()
    return t or None


def _recover_topic(code: str | None) -> str | None:
    """Recover the published TOPIC from a producer publish call's source (a `CpgCall.code`).

    Handles the positional shape (`producer.send('charges', payload)` — the topic is the first
    string literal argument) and the keyword shape (`producer.send(value=v, topic='charges')` —
    the `topic=` kwarg, preferred when present so a reordered call still recovers correctly).
    Returns None when the callee is not a recognizable producer publish method (so a non-publish
    call recovers no channel), or when the topic is not a string literal (built from a variable
    — an honest absence rather than a guessed channel)."""
    if not code:
        return None
    open_paren = code.find("(")
    if open_paren == -1:
        return None
    func = code[:open_paren].rpartition(".")[2].strip()
    if func not in _PRODUCER_METHODS:
        return None
    kw = _TOPIC_KWARG.search(code)
    if kw:
        return kw.group(1)
    literals = _STRING_LITERAL.findall(code[open_paren + 1:])
    return literals[0] if literals else None


def recover_call_channel(call: dict) -> str | None:
    """Recover the Kafka channel_id an outbound producer CpgCall targets, from its `code`.

    call: a canonical CpgCall dict (a Kafka producer publish call), with `code` the call source,
          optionally `kind`.
    returns: the normalized TOPIC when the call is a recognizable producer publish with a
             literal topic; None otherwise (unrecognized callee, or a non-literal topic) — an
             honest absence that never correlates, never a guessed channel.
    """
    if call.get("kind") not in (None, *_KAFKA_KINDS):
        return None
    return _kafka_channel(_recover_topic(call.get("code", "")))


def recover_endpoint_channel(endpoint: dict) -> str | None:
    """Recover the Kafka channel_id an inbound (consumer) Endpoint exposes, from its fields.

    endpoint: a recovered/declared Kafka Endpoint dict (a broker/route detector already parsed
              the consumer subscription) with `topic`, optionally `kind`.
    returns: the normalized TOPIC — the SAME shape recover_call_channel produces, so a producer
             call and this consumer endpoint correlate iff they name the same topic. None for a
             non-Kafka endpoint or one missing a topic.
    """
    if endpoint.get("kind") not in (None, *_KAFKA_KINDS):
        return None
    return _kafka_channel(endpoint.get("topic"))
