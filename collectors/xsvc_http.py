"""
Doc 21 §7 L4 — HTTP cross-service channel-recovery detector (xsvc.http unit).

The client-SIDE counterpart to the route detectors. Where `route_<fw>.detect_routes`
recovers the channel_id an inbound HTTP route *exposes*, this recovers the channel_id an
outbound client CpgCall *targets* — the outbound `requests.post('/charge', ...)` in service A
matched, by the Correlator, to the `POST /charge` Endpoint service B exposes. The recovered
channel is the correlation key `collectors/correlate.py::correlate_calls` matches on to draw
the cross-service `CALLS_ENDPOINT` edge (Doc 21 §7), letting the flagship reachability walk
cross the boundary with no new traversal logic.

It is a pure detector — it returns inert channel strings and writes NOTHING (no node, no
edge, and NEVER a Finding — CLAUDE.md §0). The graph write is the Correlator's job, through
`framework.py` (normalize-before-write). Keeping recovery separate from emission is what lets
ONE Correlator stitch every protocol's channels with no per-protocol write logic (I4).

The HTTP channel_id is `"<METHOD> <route>"` — deliberately the SAME shape the verb-bearing
route detectors emit (route_flask/route_fastapi/route_spring/...), so a client call and an
endpoint correlate iff BOTH the HTTP method and the route path agree. Both sides are funneled
through the one `_http_channel` normalizer, so "same method+route" is guaranteed to produce
byte-equal channel strings and "different route" is guaranteed to produce a mismatch.

The two sides carry different signal, so they recover differently and honestly:
  * the OUTBOUND CALL is raw call source (a `CpgCall.code`): the verb and URL are RECOVERED by
    parsing the client-library call (`requests.post('/charge')`, `session.request('POST', url)`),
    never read off a pre-parsed field — exactly as the route detectors parse their `code`;
  * the ENDPOINT is already a structured, recovered fact (a route detector produced it), so its
    method+route are read from its canonical fields.
A call whose target is not a recognizable HTTP request, or whose URL is a non-literal (built
from a variable), recovers NO channel (returns None) — an honest absence that never matches,
rather than a guessed channel. `correlate_walk` treats a None channel as un-correlatable.

Both polarities (§1.4): a client call on the SAME method+route as the endpoint recovers the
matching channel and FIRES across the boundary to the sink; a call on a DIFFERENT route
recovers a non-matching channel and stays SILENT. A constant-channel cheat fails the SILENT
case (it would match everything), which is exactly what the G-XSVC-HTTP gate's mismatch
polarity guards against.
"""
from __future__ import annotations

import re

# The HTTP verb shortcuts a client library exposes as methods (`requests.post`, `session.get`,
# `httpx.delete`, `client.patch`, ...). The short func name IS the method. `request` is the
# generic form that names its verb as an argument and is handled separately.
_HTTP_METHODS = frozenset({"get", "post", "put", "delete", "patch", "head", "options"})
_GENERIC_REQUEST = "request"

# Every string literal in a fragment, in order. Tolerates the r/b/f/u prefixes and either quote
# style; `[^'"]*` stops at the closing quote so each literal is captured whole.
_STRING_LITERAL = re.compile(r"""[rbufRBUF]{0,2}['"]([^'"]*)['"]""")
# The method=/url= keyword forms of the generic `.request(...)` call, so a reordered-kwargs
# `request(url='/x', method='POST')` still recovers correctly rather than by argument position.
_METHOD_KWARG = re.compile(r"""method\s*=\s*[rbufRBUF]{0,2}['"]([^'"]*)['"]""")
_URL_KWARG = re.compile(r"""url\s*=\s*[rbufRBUF]{0,2}['"]([^'"]*)['"]""")


def _normalize_route(route: str | None) -> str | None:
    """Normalize a URL literal to its route PATH — the correlation-stable part.

    Drops any `?query`/`#fragment`, strips a `scheme://host` prefix down to the path (so a
    client's absolute `http://billing/charge` matches the endpoint's declared `/charge`), and
    strips a single trailing slash (except root `/`) so `/charge/` == `/charge`. Requires the
    result to be an absolute path (`/...`): a literal that is not path-shaped (e.g. `'POST'`,
    a bare token) is NOT an HTTP route and yields None — the protocol guard that keeps a
    non-HTTP string literal from being read as a channel. Both call and endpoint sides run
    through this SAME normalizer, so equal method+route always produce byte-equal channels."""
    if not route:
        return None
    r = route.split("#", 1)[0].split("?", 1)[0]
    if "://" in r:
        rest = r.split("://", 1)[1]
        slash = rest.find("/")
        r = rest[slash:] if slash != -1 else "/"
    if not r.startswith("/"):
        return None
    if len(r) > 1:
        r = r.rstrip("/") or "/"
    return r


def _http_channel(method: str | None, route: str | None) -> str | None:
    """The one HTTP channel_id builder used by BOTH sides: `"<METHOD> <route>"` with the verb
    upper-cased and the route path-normalized. Returns None if either half is missing/invalid,
    so an incomplete signal recovers no channel (an honest non-match) rather than a partial
    one. Funneling both sides here is what guarantees format agreement on a true match."""
    norm = _normalize_route(route)
    if not method or norm is None:
        return None
    return f"{method.upper()} {norm}"


def _recover_client(code: str) -> tuple[str | None, str | None] | None:
    """Recover (method, url-literal) from an outbound HTTP client call's source.

    Handles the two client shapes: the verb shortcut (`requests.post('/charge', json=body)` —
    the short func name is the method, the URL is the first string literal) and the generic
    form (`requests.request('POST', '/charge')` / `session.request(method='POST', url='/x')` —
    the method and URL are arguments). Returns None when the callee is not an HTTP request verb
    (`logger.info(...)`, a business call), so a non-HTTP call recovers no channel."""
    if not code:
        return None
    open_paren = code.find("(")
    if open_paren == -1:
        return None
    func = code[:open_paren].rpartition(".")[2].strip().lower()
    literals = _STRING_LITERAL.findall(code[open_paren + 1:])
    if func in _HTTP_METHODS:
        return func, (literals[0] if literals else None)
    if func == _GENERIC_REQUEST:
        m = _METHOD_KWARG.search(code)
        method = m.group(1) if m else (literals[0] if literals else None)
        u = _URL_KWARG.search(code)
        route = u.group(1) if u else (literals[1] if len(literals) > 1 else None)
        return method, route
    return None


def recover_call_channel(call: dict) -> str | None:
    """Recover the HTTP channel_id an outbound client CpgCall targets, from its `code`.

    call: a canonical CpgCall dict (an outbound HTTP client call), with `code` the call source.
    returns: `"<METHOD> <route>"` when the call is a recognizable HTTP request with a literal
             URL; None otherwise (unrecognized callee, or a non-literal URL) — an honest
             absence that never correlates, never a guessed channel.
    """
    recovered = _recover_client(call.get("code", ""))
    if recovered is None:
        return None
    method, route = recovered
    return _http_channel(method, route)


def recover_endpoint_channel(endpoint: dict) -> str | None:
    """Recover the HTTP channel_id an inbound Endpoint exposes, from its structured fields.

    endpoint: a recovered/declared Endpoint dict (a route detector already parsed it), with
              `http_method`, `route`, and optionally `kind`.
    returns: `"<METHOD> <route>"` — the SAME shape recover_call_channel produces, so a client
             call and this endpoint correlate iff their method AND route agree. None for a
             non-HTTP endpoint or one missing a method/route.
    """
    if endpoint.get("kind") not in (None, "http"):
        return None
    return _http_channel(endpoint.get("http_method"), endpoint.get("route"))
