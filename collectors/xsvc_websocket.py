"""
Doc 21 §7 L4 — WebSocket cross-service channel-recovery detector (xsvc.websocket unit).

The WebSocket twin of `xsvc_http` / `xsvc_grpc` / `xsvc_kafka` / `xsvc_graphql`. Where the
HTTP detector recovers the `"<METHOD> <route>"` a client call targets, the gRPC detector the
`"<package.Service>/<Method>"` rpc, the Kafka detector the topic, and the GraphQL detector the
`"<operation>.<field>"` pair, this recovers the WebSocket channel_id a client connection
targets — the ws **path** (e.g. `/ws/charge`). The Correlator
(`collectors/correlate.py::correlate_calls`) then draws the cross-service `CALLS_ENDPOINT` edge
iff a call's recovered channel equals an Endpoint's (Doc 21 §7), letting the flagship
reachability walk cross the client→handler boundary with no new traversal logic.

It is a pure detector — it returns inert channel strings and writes NOTHING (no node, no edge,
and NEVER a Finding — CLAUDE.md §0). The graph write is the Correlator's job, through
`framework.py` (normalize-before-write). Keeping recovery separate from emission is what lets
ONE Correlator stitch every protocol's channels with no per-protocol write logic (I4).

Why the channel is the PATH alone. A WebSocket destination is identified by the URL path the
connection is opened against — the handshake verb is always GET and there is no per-message
method, so unlike HTTP there is no verb to co-discriminate. A client and a handler correlate
iff they refer to the same ws path. Both sides are funneled through the ONE `_websocket_channel`
normalizer, so "same path" always produces byte-equal channel strings and "different path"
always produces a mismatch.

The two sides carry different signal, so they recover differently and honestly (the unit's task,
verbatim: "recover WebSocket channel_id (path) from connect + handler"):
  * the CLIENT SIDE is raw call source (a `CpgCall.code`): the path is RECOVERED by PARSING the
    ws URL the client connects to (`websocket.connect('ws://billing/ws/charge')`,
    `websockets.connect(url)`, `session.ws_connect('wss://host/ws/charge')`), never read off a
    pre-parsed field — exactly as `xsvc_http` parses the verb+URL out of the call source rather
    than trusting a field a caller might have pre-filled. The connect URL is authoritative: a
    stale `path` hint disagreeing with what the code actually connects to is ignored in favour of
    the parsed URL (`connect('ws://h/ws/refund')` recovers `/ws/refund` regardless of a
    `path="/ws/charge"` hint) — the honest reading of what is invoked;
  * the HANDLER SIDE is already a structured, recovered fact (a route/handler detector produced
    the Endpoint's `path`), so it reads it from its canonical field.
Both sides funnel through the ONE `_websocket_channel` normalizer, so "same path" always produces
byte-equal channel strings and "different path" always produces a mismatch.

A call whose `code` carries no recognizable ws connection target, or a URL built from a variable
(no literal), recovers NO channel (returns None) — an honest absence that never matches, rather
than a guessed channel. `correlate_walk` treats a None channel as un-correlatable.

Both polarities (§1.4): a client connecting on the SAME path the handler exposes recovers the
matching channel and FIRES across the boundary to the sink; a client connecting on a DIFFERENT
path recovers a non-matching channel and stays SILENT. A constant-channel cheat fails the SILENT
case (it would match everything), which is exactly what the G-XSVC-WEBSOCKET gate's path-mismatch
polarity guards against; sabotaging the path-parse turns the SILENT case into a false FIRE (RED),
and dropping the recovery breaks the FIRE case (RED) — the URL parse is load-bearing.
"""
from __future__ import annotations

import re

# WebSocket channels a call/endpoint may be stamped with by the inventory. `websocket` is the
# concrete spelling, `ws` a common alias; an absent kind is tolerated (single-protocol scans).
# A non-WebSocket kind recovers no channel.
_WEBSOCKET_KINDS = frozenset({"websocket", "ws"})

# The client-library callees that OPEN a ws connection: websocket-client (`websocket.connect`,
# `create_connection`), the `websockets` lib and aiohttp (`connect`, `ws_connect`), and the JS
# `new WebSocket(url)` constructor. When the callee is one of these its first string literal is
# taken as the connection target even if it is a bare path (a relative `/ws/charge`).
_WS_CONNECT_CALLEES = frozenset(
    {"connect", "ws_connect", "create_connection", "websocket_connect", "websocket", "WebSocket"}
)

# The URL schemes a ws connection literal may carry. `ws`/`wss` are the WebSocket schemes; a
# `http`/`https` upgrade URL is also accepted (some clients/tests pass the http origin). The
# scheme is stripped down to the path by `_normalize_ws_path`.
_WS_SCHEMES = ("ws://", "wss://", "http://", "https://")

# Every string literal in a fragment, in order. Tolerates the r/b/f/u prefixes and either quote
# style; `[^'"]*` stops at the closing quote so each literal is captured whole. (Same shape as
# the sibling detectors' `_STRING_LITERAL`.)
_STRING_LITERAL = re.compile(r"""[rbufRBUF]{0,2}['"]([^'"]*)['"]""")


def _normalize_ws_path(target: str | None) -> str | None:
    """Normalize a ws connection target to its PATH — the correlation-stable part.

    Drops any `?query`/`#fragment`, strips a `scheme://host` prefix down to the path (so a
    client's absolute `ws://billing/ws/charge` matches the handler's declared `/ws/charge`), and
    strips a single trailing slash (except root `/`) so `/ws/charge/` == `/ws/charge`. Requires
    the result to be an absolute path (`/...`): a literal that is not path-shaped (e.g. a bare
    token, a query-map value) is NOT a ws path and yields None — the protocol guard that keeps a
    non-ws string literal from being read as a channel. Both call and handler sides run through
    this SAME normalizer, so an equal path always produces byte-equal channels."""
    if not target:
        return None
    t = target.split("#", 1)[0].split("?", 1)[0]
    low = t.lower()
    for scheme in _WS_SCHEMES:
        if low.startswith(scheme):
            rest = t[len(scheme):]
            slash = rest.find("/")
            t = rest[slash:] if slash != -1 else "/"
            break
    if not t.startswith("/"):
        return None
    if len(t) > 1:
        t = t.rstrip("/") or "/"
    return t


def _websocket_channel(path: str | None) -> str | None:
    """The ONE WebSocket channel_id builder used by BOTH sides: the normalized ws path. Returns
    None if the path is missing or not path-shaped, so an incomplete or non-ws signal recovers no
    channel (an honest non-match) rather than a partial one. Funneling both sides here is what
    guarantees format agreement on a true match."""
    return _normalize_ws_path(path)


def _recover_connect_target(code: str) -> str | None:
    """Recover the ws connection target literal from a client connect call's source.

    A ws URL literal (`ws://`/`wss://`, or an `http(s)://` upgrade origin) anywhere in the call
    is authoritative — it is taken regardless of the callee, since the scheme alone identifies a
    ws connection. Failing that, when the callee is a recognized ws-connect verb
    (`websocket.connect`, `session.ws_connect`, `create_connection`, `new WebSocket(...)`) its
    first string literal is taken as the target (handling a bare relative `/ws/charge`). A call
    that is neither (`logger.info('/x')`, a business call with no ws URL) recovers None — so a
    non-ws call yields no channel."""
    if not code:
        return None
    literals = _STRING_LITERAL.findall(code)
    for lit in literals:
        if lit.strip().lower().startswith(_WS_SCHEMES[:2]):  # ws:// / wss:// — authoritative
            return lit
    open_paren = code.find("(")
    if open_paren == -1:
        return None
    # the callee is the token just before the `(` (`websocket.connect` -> `connect`,
    # `new WebSocket(` -> `WebSocket`); strip a `new ` constructor prefix and any dotted prefix).
    callee = code[:open_paren].replace("new ", " ").strip().rpartition(".")[2].strip()
    if callee in _WS_CONNECT_CALLEES and literals:
        return literals[0]
    return None


def recover_call_channel(call: dict) -> str | None:
    """Recover the WebSocket channel_id an outbound client CpgCall targets, from its `code`.

    call: a canonical CpgCall dict (a ws client connect), with `code` the call source (carrying
          the ws URL the client connects to), optionally `kind`.
    returns: the normalized ws path when the call carries a recognizable ws connection target (the
             path PARSED from the connect URL); None otherwise (no ws target, or a non-literal
             URL) — an honest absence that never correlates, never a guessed channel.
    """
    if call.get("kind") not in (None, *_WEBSOCKET_KINDS):
        return None
    return _websocket_channel(_recover_connect_target(call.get("code", "")))


def recover_endpoint_channel(endpoint: dict) -> str | None:
    """Recover the WebSocket channel_id an inbound (handler) Endpoint exposes, from its fields.

    endpoint: a recovered/declared WebSocket Endpoint dict (a route/handler detector already
              parsed which path it serves) with `path`, optionally `kind`.
    returns: the normalized ws path — the SAME shape recover_call_channel produces, so a client
             connection and this handler correlate iff their ws path agrees. None for a
             non-WebSocket endpoint or one missing a path.
    """
    if endpoint.get("kind") not in (None, *_WEBSOCKET_KINDS):
        return None
    return _websocket_channel(endpoint.get("path"))
