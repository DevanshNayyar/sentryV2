"""
Doc 21 §7-8 L4 — FastAPI route detector (route.fastapi unit).

`detect_routes` recognises FastAPI route registrations in the canonical CpgCall stream and
recovers, for each one, the service-side Endpoint it declares: the route path plus the HTTP
method(s) the decorator names. It is the service-SIDE counterpart to the per-protocol xsvc
client detectors — where those recover the channel_id an outbound CpgCall *targets*, this
recovers the channel_id an inbound route *exposes*, plus the handler the request routes to.

It is a pure detector — it returns inert endpoint dicts and writes NOTHING. The graph write
is the correlator's job (`collectors/correlate.py::correlate_routes` emits the ROUTES_TO edge
through `framework.py`, normalize-before-write). Keeping detection separate from emission is
what lets ONE correlator stitch every framework's routes with no per-framework write logic
(I4 / CLAUDE.md §4).

FastAPI dispatch shape (fastapi.FastAPI / fastapi.APIRouter decorators):

    @app.post('/charge')                          # verb shortcut (verb == short name)
    @app.get('/charge')                           # the other HTTP verb shortcuts, identical shape
    @router.put('/charge')                        # APIRouter decorator, identical shape
    @app.api_route('/charge', methods=['POST'])   # the general form — verb(s) via methods= kwarg

Like Flask and unlike Django — whose function views dispatch the verb *inside* the view, so a
Django endpoint carries a route but NO method — the FastAPI decorator NAMES the verb. So a
FastAPI endpoint carries BOTH a route and an http_method, and the gate asserts both. An
`api_route(..., methods=[...])` list with several verbs registers ONE handler for several
methods; each (method, route) pair is a distinct cross-service channel, so we emit one
endpoint per method.

The recovered channel_id is the correlation key a cross-service CpgCall matches against via
CALLS_ENDPOINT (Doc 21 §7). For an HTTP verb-bearing route that key is method+route — the
G-XSVC-HTTP contract matches a client call on the same method AND route — so channel_id is
`"<METHOD> <route>"`, matching the Flask sibling's HTTP key. It is RECOVERED from the call's
own source, never invented.

Both polarities (§1.4): a FastAPI route registration -> exactly one endpoint per method at its
route; any non-route call (a logger call, a business call — present in every service) -> none.
A detector keyed on the FastAPI route registrars alone can never fire on the latter — and
matching the RESOLVED receiver class (fastapi.FastAPI / fastapi.APIRouter) rather than the
surface token `app`/`router` is what keeps Flask's `flask.Flask.post` or any other object's
same-named `.post()` from being read as a FastAPI route.
"""
from __future__ import annotations

import re

# FastAPI receivers whose decorator methods register routes: the application object
# (fastapi.FastAPI) and modular routers (fastapi.APIRouter). Matching the RESOLVED receiver
# class (post-adapter) rather than the surface token `app`/`router` is what keeps an unrelated
# object's `.post()`/`.get()` — or Flask's `flask.Flask.post` — from being read as a FastAPI route.
_FASTAPI_RECEIVERS = ("fastapi.FastAPI", "fastapi.APIRouter")

# Route registrars. The HTTP verb shortcuts name their verb in the short name itself; `api_route`
# is the general form that names its verb(s) via a methods= kwarg (FastAPI's analogue of Flask's
# `route`). `websocket` is deliberately excluded — a WS route is a different channel type handled
# by the websocket xsvc detector, not an HTTP endpoint.
_FASTAPI_VERB_FUNCS = frozenset({"get", "post", "put", "delete", "patch", "head", "options", "trace"})
_FASTAPI_ROUTE_FUNCS = frozenset({"api_route"}) | _FASTAPI_VERB_FUNCS

_DEFAULT_METHOD = "GET"  # fallback verb when @app.api_route carries no recoverable methods= kwarg.

# First string literal in a fragment — the route path is FastAPI's first positional arg. Tolerates
# the r/b/f/u string prefixes and either quote style; `.*?` is non-greedy so it stops at the
# closing quote of the FIRST literal.
_FIRST_STRING_LITERAL = re.compile(r"""[rbufRBUF]{0,2}(['"])(.*?)\1""")
# The methods= keyword's list/tuple body, e.g. methods=['GET', 'POST'] -> "'GET', 'POST'".
_METHODS_KWARG = re.compile(r"""methods\s*=\s*[\[(]([^\])]*)[\])]""")
# Every string literal inside such a body — used to pull the verbs out of the methods= list.
_STRING_LITERAL = re.compile(r"""[rbufRBUF]{0,2}['"]([^'"]*)['"]""")


def _split(method_full_name: str) -> tuple[str, str]:
    """Split a resolved full name into (receiver_class, short_func) — e.g.
    'fastapi.FastAPI.post' -> ('fastapi.FastAPI', 'post')."""
    receiver, _, func = method_full_name.rpartition(".")
    return receiver, func


def _is_fastapi_route(receiver: str, func: str) -> bool:
    """True iff a FastAPI app/router decorator registers a route: the short name is a route
    registrar AND the receiver class is fastapi.FastAPI / fastapi.APIRouter. Requiring BOTH is
    what keeps a same-named call on any other object (Flask's flask.Flask.post, a shadowed local
    `post()`) silent — the module-namespace discrimination the Flask/Django siblings use."""
    if func not in _FASTAPI_ROUTE_FUNCS:
        return False
    return any(receiver == r or receiver.startswith(r + ".") for r in _FASTAPI_RECEIVERS)


def _first_arg(args: str) -> str:
    """The first positional argument's source: the substring up to the first top-level comma
    or the closing paren. Bracket- and quote-aware so a comma inside the route literal or a
    nested methods=[...] does not split it early. This confines route recovery to arg 1 — a
    FastAPI route is the first positional, so a non-literal first arg (route built from a
    variable) yields NO literal and thus no endpoint, never a verb string from methods=[...]
    mistaken for a route."""
    depth = 0
    quote = ""
    for i, ch in enumerate(args):
        if quote:
            if ch == quote:
                quote = ""
            continue
        if ch in "'\"":
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            if depth == 0:
                return args[:i]
            depth -= 1
        elif ch == "," and depth == 0:
            return args[:i]
    return args


def _recover_route(code: str) -> str | None:
    """Recover the route path: the first string literal of the call's FIRST positional arg.
    Returns None when that arg is not a literal (route built from a variable) — no literal
    means no channel_id to correlate on, so we emit no endpoint rather than a guessed one."""
    if not code:
        return None
    open_paren = code.find("(")
    if open_paren == -1:
        return None
    m = _FIRST_STRING_LITERAL.search(_first_arg(code[open_paren + 1:]))
    return m.group(2) if m else None


def _recover_methods(func: str, code: str) -> list[str]:
    """Recover the HTTP verb(s) this registration answers. A verb shortcut (@app.post) names
    its method in the short name itself; @app.api_route reads its methods= kwarg and falls back
    to GET when the kwarg is absent. De-duplicated, order-preserving."""
    if func in _FASTAPI_VERB_FUNCS:
        return [func.upper()]
    m = _METHODS_KWARG.search(code or "")
    if not m:
        return [_DEFAULT_METHOD]
    seen: list[str] = []
    for verb in _STRING_LITERAL.findall(m.group(1)):
        v = verb.upper()
        if v and v not in seen:
            seen.append(v)
    return seen or [_DEFAULT_METHOD]


def detect_routes(calls: list[dict]) -> list[dict]:
    """Recover FastAPI-declared Endpoints from a canonical CpgCall stream.

    calls: canonical CpgCall dicts (post-adapter form), each with `method_full_name`, `code`,
           and `handler_full_name`.
    returns: one endpoint dict {channel_id, http_method, route, handler_full_name} per
             (method, route) a FastAPI route registration declares. channel_id == "<METHOD>
             <route>" (the HTTP correlation key, Doc 21 §7). Non-route calls yield nothing.
    """
    endpoints: list[dict] = []
    for call in calls:
        receiver, func = _split(call.get("method_full_name", ""))
        if not _is_fastapi_route(receiver, func):
            continue
        code = call.get("code", "")
        route = _recover_route(code)
        if route is None:
            continue
        for method in _recover_methods(func, code):
            endpoints.append({
                "channel_id": f"{method} {route}",
                "http_method": method,
                "route": route,
                "handler_full_name": call.get("handler_full_name"),
            })
    return endpoints
