"""
Doc 21 §7-8 L4 — Express route detector (route.express unit).

`detect_routes` recognises Express route registrations in the canonical CpgCall stream and
recovers, for each one, the service-side Endpoint it declares: the route path plus the HTTP
method the registrar names. It is the service-SIDE counterpart to the per-protocol xsvc client
detectors — where those recover the channel_id an outbound CpgCall *targets*, this recovers the
channel_id an inbound route *exposes*, plus the handler the request routes to.

It is a pure detector — it returns inert endpoint dicts and writes NOTHING. The graph write is
the correlator's job (`collectors/correlate.py::correlate_routes` emits the ROUTES_TO edge
through `framework.py`, normalize-before-write). Keeping detection separate from emission is
what lets ONE correlator stitch every framework's routes with no per-framework write logic
(I4 / CLAUDE.md §4).

Express dispatch shape (express.Application / express.Router method calls — NOT decorators):

    app.post('/charge', chargeHandler)       # verb method (verb == short name), handler is arg 2
    app.get('/charge', handler)              # the other HTTP verb methods, identical shape
    router.put('/charge', handler)           # express.Router() modular router, identical shape
    app.all('/webhook', handler)             # matches EVERY verb -> method 'ALL'

Like Flask/FastAPI and unlike Django — whose function views dispatch the verb *inside* the view,
so a Django endpoint carries a route but NO method — the Express verb method NAMES the verb in
its short name. So an Express endpoint carries BOTH a route and an http_method, and the gate
asserts both. Express has no `methods=[...]` kwarg form (each verb is its own method call), so —
unlike Flask's `route`/FastAPI's `api_route` — there is no kwarg list to unpack; `all` is the
"every verb" registrar and maps to method `ALL`.

The Express `get` footgun: `app.get(name)` with a SINGLE string argument is the application
*settings getter* (`app.get('view engine')`), NOT a route — the route form always passes a
handler as arg 2. We recover a route from a `get` call ONLY when a second (handler) argument is
present, so the settings getter stays SILENT. No other verb method is overloaded this way.

The recovered channel_id is the correlation key a cross-service CpgCall matches against via
CALLS_ENDPOINT (Doc 21 §7). For an HTTP verb-bearing route that key is method+route — the
G-XSVC-HTTP contract matches a client call on the same method AND route — so channel_id is
`"<METHOD> <route>"`, matching the Flask/FastAPI siblings' HTTP key. It is RECOVERED from the
call's own source, never invented.

Both polarities (§1.4): an Express route registration -> exactly one endpoint at its route with
its verb; any non-route call (a logger call, a business call — present in every service) -> none.
A detector keyed on the Express route registrars alone can never fire on the latter — and
matching the RESOLVED receiver class (express.Application / express.Router) rather than the
surface token `app`/`router` is what keeps Flask's `flask.Flask.post` or any other object's
same-named `.post()` from being read as an Express route.

Scope (CLAUDE.md §9 — prove narrow first): this handles the Express verb-method call form
(`app.<verb>(path, handler)`), which is what the gate exercises. The chained `app.route(path)
.get(h).post(h)` form (route literal lives on `.route()`, not on the verb call) and NestJS's
`@Get()`/`@Post()` controller-method decorators (path is Controller-prefix + method-path, needs
cross-node recovery) are different shapes and are left to future units rather than guessed here.
"""
from __future__ import annotations

import re

# Express receivers whose verb methods register routes: the application object
# (express.Application, from `express()`) and modular routers (express.Router, from
# `express.Router()`). Matching the RESOLVED receiver class (post-adapter) rather than the
# surface token `app`/`router` is what keeps an unrelated object's `.post()`/`.get()` — or
# Flask's `flask.Flask.post` — from being read as an Express route.
_EXPRESS_RECEIVERS = ("express.Application", "express.Router")

# Route registrars. Each HTTP verb method names its verb in the short name itself; `all`
# registers the handler for EVERY verb (mapped to method 'ALL'). `use` (middleware), `set`
# (settings setter), `param`, `listen`, etc. are deliberately excluded — they are not route
# registrations, so keying on this set alone keeps them SILENT.
_EXPRESS_VERB_FUNCS = frozenset({"get", "post", "put", "delete", "patch", "head", "options"})
_EXPRESS_ROUTE_FUNCS = _EXPRESS_VERB_FUNCS | {"all"}

# `get` is the one verb method overloaded as the application settings getter (`app.get(name)`);
# we require a handler arg before treating a `get` call as a route (see module docstring).
_OVERLOADED_GETTER = "get"

# First string literal in a fragment — the route path is Express's first positional arg.
# Tolerates the r/u string prefixes and either quote or backtick (template) style; `.*?` is
# non-greedy so it stops at the closing delimiter of the FIRST literal.
_FIRST_STRING_LITERAL = re.compile(r"""[ru]{0,2}(['"`])(.*?)\1""")


def _split(method_full_name: str) -> tuple[str, str]:
    """Split a resolved full name into (receiver_class, short_func) — e.g.
    'express.Application.post' -> ('express.Application', 'post')."""
    receiver, _, func = method_full_name.rpartition(".")
    return receiver, func


def _is_express_route(receiver: str, func: str) -> bool:
    """True iff an Express app/router verb method registers a route: the short name is a route
    registrar AND the receiver class is express.Application / express.Router. Requiring BOTH is
    what keeps a same-named call on any other object (Flask's flask.Flask.post, a shadowed local
    `post()`) silent — the module-namespace discrimination the Flask/FastAPI siblings use."""
    if func not in _EXPRESS_ROUTE_FUNCS:
        return False
    return any(receiver == r or receiver.startswith(r + ".") for r in _EXPRESS_RECEIVERS)


def _first_arg(args: str) -> str:
    """The first positional argument's source: the substring up to the first top-level comma
    or the closing paren. Bracket- and quote-aware so a comma inside the route literal (or a
    nested handler arg list) does not split it early. This confines route recovery to arg 1 — an
    Express route is the first positional, so a non-literal first arg (route built from a
    variable) yields NO literal and thus no endpoint, never a stray token mistaken for a route."""
    depth = 0
    quote = ""
    for i, ch in enumerate(args):
        if quote:
            if ch == quote:
                quote = ""
            continue
        if ch in "'\"`":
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


def _arglist(code: str) -> str | None:
    """The argument-list body between the first `(` and the end of the fragment, or None when
    the call has no paren. Route/handler recovery both read from here."""
    open_paren = code.find("(")
    if open_paren == -1:
        return None
    return code[open_paren + 1:]


def _recover_route(arglist: str) -> str | None:
    """Recover the route path: the first string literal of the call's FIRST positional arg.
    Returns None when that arg is not a literal (route built from a variable) — no literal
    means no channel_id to correlate on, so we emit no endpoint rather than a guessed one."""
    m = _FIRST_STRING_LITERAL.search(_first_arg(arglist))
    return m.group(2) if m else None


def _has_handler_arg(arglist: str) -> bool:
    """True iff the call passes a second positional argument after the route (the handler). Used
    only to disambiguate Express's overloaded `app.get(name)` settings getter (single arg -> not
    a route) from `app.get(path, handler)` (route). Bracket/quote-aware: a top-level comma after
    the first arg marks a real second argument, never a comma inside the route literal."""
    first = _first_arg(arglist)
    rest = arglist[len(first):]
    if not rest.startswith(","):
        return False
    return bool(_first_arg(rest[1:]).strip())


def _recover_method(func: str) -> str:
    """The HTTP verb this registration answers. Every Express verb method names its verb in the
    short name; `all` matches every verb and maps to the 'ALL' marker."""
    return "ALL" if func == "all" else func.upper()


def detect_routes(calls: list[dict]) -> list[dict]:
    """Recover Express-declared Endpoints from a canonical CpgCall stream.

    calls: canonical CpgCall dicts (post-adapter form), each with `method_full_name`, `code`,
           and `handler_full_name`.
    returns: one endpoint dict {channel_id, http_method, route, handler_full_name} per Express
             route registration. channel_id == "<METHOD> <route>" (the HTTP correlation key,
             Doc 21 §7). Non-route calls — and the `app.get(name)` settings getter — yield nothing.
    """
    endpoints: list[dict] = []
    for call in calls:
        receiver, func = _split(call.get("method_full_name", ""))
        if not _is_express_route(receiver, func):
            continue
        arglist = _arglist(call.get("code", ""))
        if arglist is None:
            continue
        # The `get` settings-getter footgun: `app.get('view engine')` is not a route.
        if func == _OVERLOADED_GETTER and not _has_handler_arg(arglist):
            continue
        route = _recover_route(arglist)
        if route is None:
            continue
        method = _recover_method(func)
        endpoints.append({
            "channel_id": f"{method} {route}",
            "http_method": method,
            "route": route,
            "handler_full_name": call.get("handler_full_name"),
        })
    return endpoints
