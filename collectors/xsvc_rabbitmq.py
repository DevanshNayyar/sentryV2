"""
Doc 21 §7 L4 — RabbitMQ cross-service channel-recovery detector (xsvc.rabbitmq unit).

The AMQP twin of `xsvc_kafka` (the other message-broker detector). Where the Kafka
detector recovers the TOPIC a producer `send` publishes to, this recovers the RabbitMQ
channel_id a publisher `basic_publish` targets — the ROUTING KEY it publishes with. The
Correlator (`collectors/correlate.py::correlate_calls`) then draws the cross-service
`CALLS_ENDPOINT` edge iff a call's recovered channel equals an Endpoint's (Doc 21 §7),
letting the flagship reachability walk cross the publisher→consumer boundary with no new
traversal logic.

It is a pure detector — it returns inert channel strings and writes NOTHING (no node, no
edge, and NEVER a Finding — CLAUDE.md §0). The graph write is the Correlator's job, through
`framework.py` (normalize-before-write). Keeping recovery separate from emission is what lets
ONE Correlator stitch every protocol's channels with no per-protocol write logic (I4).

Why the channel is the routing key ↔ queue name. RabbitMQ's default (nameless) direct
exchange routes a message published with `routing_key='charge.q'` to the queue *named*
`charge.q` — the direct-to-queue convention nearly every service-to-service AMQP flow uses.
So the correlation-stable destination is that string: the publisher's routing key and the
consumer's bound queue name are the SAME token when — and only when — they refer to the same
destination. (A message published through a *named* exchange whose binding key differs from
the queue name is an indirect topology that cannot be recovered from the publish call alone;
we honestly recover the routing-key literal the code publishes with, and the Correlator's
string match decides correlation — an unmatched routing key stays SILENT rather than being
guessed into a queue.)

The two sides carry different signal, so they recover differently and honestly (the unit's
task, verbatim: "recover RabbitMQ channel_id (queue/routing key) from publish + consumer"):
  * the PUBLISHER SIDE is raw call source (a `CpgCall.code`): the routing key is RECOVERED by
    PARSING the actual publish call (`channel.basic_publish(routing_key='charge.q', body=b)`,
    `producer.publish(payload, routing_key='charge.q')`), never read off a pre-parsed field —
    exactly as `xsvc_kafka` parses the topic out of the call source rather than trusting a
    `queue` a caller might have pre-filled. The call source is authoritative: a stale `queue`
    field disagreeing with what the code actually publishes to is ignored in favour of the
    parsed `routing_key` (`basic_publish(routing_key='refund.q')` recovers `refund.q`
    regardless of a `queue='charge.q'` hint);
  * the CONSUMER SIDE is already a structured, recovered fact (a route/broker detector produced
    the Endpoint's bound `queue`), so it reads the queue name from its canonical field.
Both sides are funneled through the ONE `_rabbitmq_channel` normalizer, so "same queue" always
produces byte-equal channel strings and "different queue" always produces a mismatch.

A call whose `code` is not a recognizable publish, or whose routing key is a non-literal (built
from a variable), recovers NO channel (returns None) — an honest absence that never matches,
rather than a guessed channel. `correlate_walk` treats a None channel as un-correlatable.

Both polarities (§1.4): a publisher whose routing key names the SAME queue the consumer binds
recovers the matching channel and FIRES across the boundary to the sink; a publisher whose
routing key names a DIFFERENT queue recovers a non-matching channel and stays SILENT. A
constant-channel cheat fails the SILENT case (it would match everything), which is exactly what
the G-XSVC-RABBITMQ gate's queue-mismatch polarity guards against; sabotaging the routing-key
parse turns the SILENT case into a false FIRE (RED), and dropping the recovery breaks the FIRE
case (RED) — the routing-key parse is load-bearing.
"""
from __future__ import annotations

import re

# RabbitMQ publish methods across the common client libraries: `basic_publish` (pika),
# `publish` (kombu Producer.publish, aio-pika Exchange.publish). The routing key is carried as
# the `routing_key=` keyword. A non-publish callee (`logger.info(...)`, a business call) is not
# a publish and recovers no channel.
_PUBLISH_METHODS = frozenset({"basic_publish", "publish"})

# The `routing_key=` keyword form — the authoritative AMQP publish destination. Handles the
# r/b/f/u literal prefixes and either quote style; `[^'"]*` stops at the closing quote so the
# routing key is captured whole. (Analogue of `xsvc_kafka`'s `_TOPIC_KWARG`.)
_ROUTING_KEY_KWARG = re.compile(r"""routing_key\s*=\s*[rbufRBUF]{0,2}['"]([^'"]*)['"]""")

# RabbitMQ channels a call/endpoint may be stamped with by the inventory. `rabbitmq` is the
# concrete spelling, `amqp` a common alias; an absent kind is tolerated (single-protocol scans).
# A non-RabbitMQ kind recovers none.
_RABBITMQ_KINDS = frozenset({"rabbitmq", "amqp"})


def _rabbitmq_channel(name: str | None) -> str | None:
    """The ONE RabbitMQ channel_id builder used by BOTH sides: the normalized queue/routing-key
    name.

    Strips surrounding whitespace so a publisher's routing key and a consumer's queue compare
    byte-equal iff they name the same destination. Queue names are case-sensitive in RabbitMQ, so
    the case is preserved (never lower-cased). Returns None if the name is missing/empty, so an
    incomplete signal recovers no channel (an honest non-match) rather than a partial one.
    Funneling both sides here is what guarantees format agreement on a true match."""
    if name is None:
        return None
    n = name.strip()
    return n or None


def _recover_routing_key(code: str | None) -> str | None:
    """Recover the ROUTING KEY from a publisher call's source (a `CpgCall.code`).

    Requires a recognizable AMQP publish callee (`basic_publish` / `publish`), so a non-publish
    call recovers no channel, then reads the `routing_key=` keyword literal — the authoritative
    destination the code publishes to. Returns None when the callee is not a publish method, or
    when the routing key is not a string literal (built from a variable — an honest absence rather
    than a guessed channel)."""
    if not code:
        return None
    open_paren = code.find("(")
    if open_paren == -1:
        return None
    func = code[:open_paren].rpartition(".")[2].strip()
    if func not in _PUBLISH_METHODS:
        return None
    kw = _ROUTING_KEY_KWARG.search(code[open_paren + 1:])
    return kw.group(1) if kw else None


def recover_call_channel(call: dict) -> str | None:
    """Recover the RabbitMQ channel_id an outbound publisher CpgCall targets, from its `code`.

    call: a canonical CpgCall dict (a RabbitMQ publish call), with `code` the call source,
          optionally `kind`.
    returns: the normalized routing key when the call is a recognizable publish with a literal
             `routing_key`; None otherwise (unrecognized callee, or a non-literal routing key) —
             an honest absence that never correlates, never a guessed channel.
    """
    if call.get("kind") not in (None, *_RABBITMQ_KINDS):
        return None
    return _rabbitmq_channel(_recover_routing_key(call.get("code", "")))


def recover_endpoint_channel(endpoint: dict) -> str | None:
    """Recover the RabbitMQ channel_id an inbound (consumer) Endpoint exposes, from its fields.

    endpoint: a recovered/declared RabbitMQ Endpoint dict (a broker/route detector already parsed
              the consumer's binding) with `queue`, optionally `kind`.
    returns: the normalized queue name — the SAME shape recover_call_channel produces, so a
             publisher call and this consumer endpoint correlate iff the routing key names this
             queue. None for a non-RabbitMQ endpoint or one missing a queue.
    """
    if endpoint.get("kind") not in (None, *_RABBITMQ_KINDS):
        return None
    return _rabbitmq_channel(endpoint.get("queue"))
