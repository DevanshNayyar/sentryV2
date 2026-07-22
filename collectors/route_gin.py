"""
Doc 21 §7-8 L4 — Go gin route detector (route.gin unit).

`detect_routes` recognises gin router registrations in the canonical CpgCall stream and recovers,
for each one, the service-side Endpoint it declares: the route path plus the HTTP method the
registrar names. It is the service-SIDE counterpart to the per-protocol xsvc client detectors —
where those recover the channel_id an outbound CpgCall *targets*, this recovers the channel_id an
inbound route *exposes*, plus the handler the request routes to.

It is a pure detector — it returns inert endpoint dicts and writes NOTHING. The graph write is the
correlator's job (`collectors/correlate.py::correlate_routes` emits the ROUTES_TO edge through
`framework.py`, normalize-before-write). Keeping detection separate from emission is what lets ONE
correlator stitch every framework's routes with no per-framework write logic (I4 / CLAUDE.md §4).

gin dispatch shape (github.com/gin-gonic/gin.RouterGroup verb methods — gin's `*Engine` embeds
`RouterGroup`, and `Group(...)` / the `IRoutes`/`IRouter` interfaces expose the same verb methods,
so gosrc2cpg resolves every verb call to `...gin.RouterGroup.<VERB>`; NOT decorators):

    r.POST("/charge", chargeHandler)     # verb method (verb == short name, UPPER-case in Go)
    r.GET("/charge", handler)            # the other HTTP verb methods, identical shape
    v1.PUT("/charge", handler)           # a sub-group from r.Group("/v1") — still RouterGroup.PUT
    r.Any("/webhook", handler)           # matches EVERY verb -> method 'ALL'

Like Express/Flask/FastAPI and unlike Django — whose function views dispatch the verb *inside* the
view, so a Django endpoint carries a route but NO method — the gin verb method NAMES the verb in
its short name. So a gin endpoint carries BOTH a route and an http_method, and the gate asserts
both. gin's verb methods are UPPER-case Go exported identifiers (`GET`, `POST`, …); `Any` is the
"every verb" registrar and maps to method `ALL` (the sibling of Express's `all`).

The recovered channel_id is the correlation key a cross-service CpgCall matches against via
CALLS_ENDPOINT (Doc 21 §7). For an HTTP verb-bearing route that key is method+route — the
G-XSVC-HTTP contract matches a client call on the same method AND route — so channel_id is
`"<METHOD> <route>"`, matching the Express/Flask/FastAPI siblings' HTTP key. It is RECOVERED from
the call's own source, never invented.

Both polarities (§1.4): a gin route registration -> exactly one endpoint at its route with its
verb; any non-route call (a logger call, a business call — present in every service) -> none. A
detector keyed on the gin route registrars alone can never fire on the latter — and matching the
RESOLVED receiver class (a gin package router type) plus the exact, case-sensitive verb short name
is what keeps `gin.Context.Get`/`c.GetHeader` (short name != the UPPER-case `GET`) or any other
object's same-named method from being read as a gin route.

Scope (CLAUDE.md §9 — prove narrow first): this handles the gin verb-method call form
(`r.<VERB>(path, handler)` + `Any`), which is what the gate exercises. `Handle(method, path, h)`
(the verb is a *string argument*, not the func name), `Match([]string{...}, path, h)`, and the
static-file registrars (`Static`/`StaticFile`/`StaticFS`) are different shapes and are left to
future units rather than guessed here.
"""
from __future__ import annotations

import re

# gin's router types whose verb methods register routes. `*Engine` embeds `RouterGroup`, `Group(...)`
# returns `*RouterGroup`, and the `IRoutes`/`IRouter` interfaces declare the same verb methods — so a
# verb call resolves to one of these gin-package types. Matching the RESOLVED receiver class
# (post-adapter) rather than the surface token `r`/`router` is what keeps an unrelated object's
# same-named method — or a gin.Context call — from being read as a gin route.
_GIN_RECEIVERS = (
    "github.com/gin-gonic/gin.RouterGroup",
    "github.com/gin-gonic/gin.Engine",
    "github.com/gin-gonic/gin.IRoutes",
    "github.com/gin-gonic/gin.IRouter",
)

# Route registrars. Each HTTP verb method names its verb in the short name itself (UPPER-case Go
# exported identifiers); `Any` registers the handler for EVERY verb (mapped to method 'ALL'). The
# match is case-SENSITIVE: gin.Context's `Get`/`GetHeader` (mixed case) are NOT the route verb
# `GET`, so keying on this exact set keeps them silent.
_GIN_VERB_FUNCS = frozenset({"GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"})
_GIN_ANY_FUNC = "Any"
_GIN_ROUTE_FUNCS = _GIN_VERB_FUNCS | {_GIN_ANY_FUNC}

# First string literal in a fragment — the route path is gin's first positional arg. Go strings are
# double-quoted (`"/charge"`) or backtick raw strings; `.*?` is non-greedy so it stops at the closing
# delimiter of the FIRST literal.
_FIRST_STRING_LITERAL = re.compile(r"""(["`])(.*?)\1""")


def _split(method_full_name: str) -> tuple[str, str]:
    """Split a resolved full name into (receiver_class, short_func) — e.g.
    'github.com/gin-gonic/gin.RouterGroup.POST' -> ('github.com/gin-gonic/gin.RouterGroup', 'POST').
    Go package paths contain '/' but the receiver.method boundary is the final '.', so rpartition
    on '.' isolates the short func without splitting the package path."""
    receiver, _, func = method_full_name.rpartition(".")
    return receiver, func


def _is_gin_route(receiver: str, func: str) -> bool:
    """True iff a gin router verb method registers a route: the short name is a route registrar AND
    the receiver class is a gin package router type. Requiring BOTH is what keeps a same-named call
    on any other object (or the non-route `logging.Logger.info`) silent — the module-namespace
    discrimination the Express/Spring siblings use."""
    if func not in _GIN_ROUTE_FUNCS:
        return False
    return any(receiver == r or receiver.startswith(r + ".") for r in _GIN_RECEIVERS)


def _arglist(code: str) -> str | None:
    """The argument-list body between the first `(` and the end of the fragment, or None when the
    call has no paren. Route recovery reads from here."""
    open_paren = code.find("(")
    if open_paren == -1:
        return None
    return code[open_paren + 1:]


def _first_arg(args: str) -> str:
    """The first positional argument's source: the substring up to the first top-level comma or the
    closing paren. Bracket- and quote-aware so a comma inside the route literal (or a nested handler
    arg list) does not split it early. This confines route recovery to arg 1 — a gin route is the
    first positional, so a non-literal first arg (route built from a variable) yields NO literal and
    thus no endpoint, never a stray token mistaken for a route."""
    depth = 0
    quote = ""
    for i, ch in enumerate(args):
        if quote:
            if ch == quote:
                quote = ""
            continue
        if ch in "\"`":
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


def _recover_route(arglist: str) -> str | None:
    """Recover the route path: the first string literal of the call's FIRST positional arg. Returns
    None when that arg is not a literal (route built from a variable) — no literal means no
    channel_id to correlate on, so we emit no endpoint rather than a guessed one."""
    m = _FIRST_STRING_LITERAL.search(_first_arg(arglist))
    return m.group(2) if m else None


def _recover_method(func: str) -> str:
    """The HTTP verb this registration answers. Every gin verb method already names its verb in the
    UPPER-case short name; `Any` matches every verb and maps to the 'ALL' marker."""
    return "ALL" if func == _GIN_ANY_FUNC else func.upper()


def detect_routes(calls: list[dict]) -> list[dict]:
    """Recover gin-declared Endpoints from a canonical CpgCall stream.

    calls: canonical CpgCall dicts (post-adapter form), each with `method_full_name`, `code`, and
           `handler_full_name`.
    returns: one endpoint dict {channel_id, http_method, route, handler_full_name} per gin route
             registration. channel_id == "<METHOD> <route>" (the HTTP correlation key, Doc 21 §7).
             Non-route calls yield nothing.
    """
    endpoints: list[dict] = []
    for call in calls:
        receiver, func = _split(call.get("method_full_name", ""))
        if not _is_gin_route(receiver, func):
            continue
        arglist = _arglist(call.get("code", ""))
        if arglist is None:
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
