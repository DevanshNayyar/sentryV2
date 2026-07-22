r"""
Doc 21 §7-8 L4 — Laravel route detector (route.laravel unit).

`detect_routes` recognises Laravel `Route` facade registrations in the canonical CpgCall stream
and recovers, for each one, the service-side Endpoint it declares: the route path plus the HTTP
method the verb call names. It is the service-SIDE counterpart to the per-protocol xsvc client
detectors — where those recover the channel_id an outbound CpgCall *targets*, this recovers the
channel_id an inbound route *exposes*, plus the handler the request routes to.

It is a pure detector — it returns inert endpoint dicts and writes NOTHING. The graph write is
the correlator's job (`collectors/correlate.py::correlate_routes` emits the ROUTES_TO edge through
`framework.py`, normalize-before-write). Keeping detection separate from emission is what lets ONE
correlator stitch every framework's routes with no per-framework write logic (I4 / CLAUDE.md §4).

Laravel dispatch shape (the fluent facade `Illuminate\Support\Facades\Route`; the PHP adapter
normalises `\` and `::` to `.`, so a verb call resolves to `Illuminate.Support.Facades.Route.post`
with the `Route::post(...)` source as its code):

    Route::post('/charge', [BillingController::class, 'charge'])   # verb method (verb == short name)
    Route::get('/user', [UserController::class, 'index'])          # the other HTTP verb methods, same shape
    Route::any('/webhook', WebhookController::class)               # matches EVERY verb -> route-only
    Route::match(['get', 'post'], '/foo', 'FooController@bar')     # general form; verbs are the FIRST arg

Like Flask/FastAPI/Spring/Express/Rails and unlike Django — whose function views dispatch the verb
*inside* the view, so a Django endpoint carries a route but NO method — a Laravel verb call NAMES the
verb in its short name. So a Laravel endpoint carries BOTH a route and an http_method, and the gate
asserts both. Laravel's HTTP verb methods are get/post/put/patch/delete/options (there is no
`Route::head` — `get` auto-registers HEAD); `any` answers every verb and `match` is the general form
(Laravel's analogue of Spring's @RequestMapping / Rails's `match`).

Two Laravel arg-shape footguns, handled specially so the route is never confused with another token:

  * `Route::match(['get', 'post'], '/foo', …)` — the FIRST positional arg is the verb ARRAY, and the
    route is the SECOND arg. Blindly taking "the first string literal" would read `'get'` (a verb) as
    the route. So for `match` we recover the verb(s) from the first arg's array and the route from the
    second arg. When the verb array is not recoverable (built from a variable) we answer every verb
    (http_method None, route-only), never a guessed verb.
  * `Route::any` / `Route::match(… no static verbs)` — a wildcard over every HTTP method. Like Rails's
    `match` with no `via:`, we leave http_method None (route-only) rather than invent a specific verb.

The recovered channel_id is the correlation key a cross-service CpgCall matches against via
CALLS_ENDPOINT (Doc 21 §7). For a verb-bearing route that key is method+route — the G-XSVC-HTTP
contract matches a client call on the same method AND route — so channel_id is `"<METHOD> <route>"`,
matching the Flask/FastAPI/Spring/Express/Rails siblings' HTTP key; for the method-less wildcard it is
the route alone (the Django route-only key). It is RECOVERED from the call's own source, never invented.

Both polarities (§1.4): a Laravel `Route::<verb>` registration -> exactly one endpoint per method at
its route; any non-route call (a logger call, a business call — present in every service) -> none.
Matching the RESOLVED receiver namespace (`Illuminate.Support.Facades.Route`, and the underlying
`Illuminate.Routing.Router` the facade proxies) rather than the bare short name `post`/`get` is what
keeps a same-named method on any other object (an HTTP client's `.post`, a collection's `.get`) out of
the route stream — the module-namespace discrimination the sibling detectors use — so the detector can
never fire on the non-route call.

Scope (CLAUDE.md §9 — prove narrow first): this handles the explicit verb calls, the `any` wildcard,
and the `match` general form, which are what a `routes/*.php` file overwhelmingly is. The RESTful
`Route::resource('photos', …)` / `apiResource` macros (a name arg that EXPANDS to up to seven derived
routes whose paths Laravel synthesises from the resource name) and `Route::group`/`prefix` path
prefixes (the route literal is assembled across enclosing group frames, needing cross-node recovery),
plus the `Route::view` / `Route::redirect` helpers, are different shapes and are left to future units
rather than guessed here.
"""
from __future__ import annotations

import re

# The Laravel routing facade resolves to Illuminate\Support\Facades\Route, which statically proxies
# the Illuminate\Routing\Router instance (adapter normalises `\`/`::` -> `.`). Matching the RESOLVED
# receiver namespace (post-adapter) rather than the bare `post`/`get` token is what keeps a same-named
# method on any other object out of the route stream — the module-namespace discrimination the
# Django/Flask/FastAPI/Spring/Express/Rails siblings use. Both the facade and the proxied Router are
# legitimate registrars (the latter appears as `$router->post(...)` inside a service provider).
_LARAVEL_ROUTE_RECEIVERS = ("Illuminate.Support.Facades.Route", "Illuminate.Routing.Router")

# The explicit HTTP verb methods: each names its verb in the short name itself. Laravel has no
# `Route::head` (its `get` auto-registers HEAD), so `head` is deliberately absent.
_LARAVEL_VERB_FUNCS = {
    "get": "GET",
    "post": "POST",
    "put": "PUT",
    "patch": "PATCH",
    "delete": "DELETE",
    "options": "OPTIONS",
}
# `any` matches EVERY HTTP verb -> route-only (http_method None), like Rails's via-less `match`.
_LARAVEL_ANY_FUNC = "any"
# `match(['get','post'], '/uri', …)` — the general form: verb(s) are the FIRST (array) arg, route is 2nd.
_LARAVEL_MATCH_FUNC = "match"
_LARAVEL_ROUTE_FUNCS = frozenset(_LARAVEL_VERB_FUNCS) | {_LARAVEL_ANY_FUNC, _LARAVEL_MATCH_FUNC}

# First string literal in a fragment — the route path is the verb call's first positional arg.
# Tolerates either PHP quote style; `.*?` is non-greedy so it stops at the closing quote of the FIRST
# literal (the route), not a later one such as a 'Controller@action' handler string.
_FIRST_STRING_LITERAL = re.compile(r"""(['"])(.*?)\1""")
# A verb string literal inside the `match([...])` array — the same quoted-token shape.
_STRING_LITERAL = re.compile(r"""(['"])([A-Za-z]+)\1""")


def _split(method_full_name: str) -> tuple[str, str]:
    """Split a resolved full name into (receiver_namespace, short_func) — e.g.
    'Illuminate.Support.Facades.Route.post' -> ('Illuminate.Support.Facades.Route', 'post')."""
    receiver, _, func = method_full_name.rpartition(".")
    return receiver, func


def _is_laravel_route(receiver: str, func: str) -> bool:
    """True iff a resolved call is a Laravel `Route` registration: the short name is a route registrar
    AND the receiver resolves into the Route facade / Router namespace. Requiring BOTH keeps a
    same-named method on any other object (an HTTP client's `.post`, a collection's `.get`) or a
    non-route call (logging.Logger.info) silent — the module-namespace discrimination the siblings use."""
    if func not in _LARAVEL_ROUTE_FUNCS:
        return False
    return any(receiver == r or receiver.startswith(r + ".") for r in _LARAVEL_ROUTE_RECEIVERS)


def _arglist(code: str) -> str | None:
    """The argument-list body between the first `(` and the end of the fragment, or None when the call
    has no paren. Laravel facade calls are always parenthesised (`Route::post('/x', …)`). Route/verb
    recovery both read from here."""
    open_paren = code.find("(")
    if open_paren == -1:
        return None
    return code[open_paren + 1:]


def _first_arg(args: str) -> str:
    """The first positional argument's source: the substring up to the first top-level comma or the
    closing paren. Bracket- and quote-aware so a comma inside the route literal, a `[Class::class, 'm']`
    handler array, or a `match([...])` verb array does not split it early. This confines route recovery
    to the intended positional — a non-literal first arg (route built from a variable) yields NO literal
    and thus no endpoint, never a stray token mistaken for a route."""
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


def _second_arg(arglist: str) -> str:
    """The second positional argument's source, bracket/quote-aware. Used only by `match`, whose route
    is the arg AFTER the verb array. Empty when there is no second argument."""
    first = _first_arg(arglist)
    rest = arglist[len(first):]
    if not rest.startswith(","):
        return ""
    return _first_arg(rest[1:])


def _recover_route(func: str, arglist: str) -> str | None:
    """Recover the route path: the first string literal of the arg that holds it — the FIRST positional
    for verb/`any` calls, the SECOND for `match` (whose first arg is the verb array). Returns None when
    that arg is not a literal (route built from a variable / a `resource` name symbol) — no literal means
    no channel_id to correlate on, so we emit no endpoint rather than a guessed one."""
    arg = _second_arg(arglist) if func == _LARAVEL_MATCH_FUNC else _first_arg(arglist)
    m = _FIRST_STRING_LITERAL.search(arg)
    return m.group(2) if m else None


def _recover_methods(func: str, arglist: str) -> list[str | None]:
    """Recover the HTTP verb(s) this registration answers. A verb call (post/get/…) names its method in
    the short name; `any` answers every verb -> [None] (route-only, http_method None); `match` reads the
    verb strings out of its first (array) arg, and with none statically recoverable answers every verb
    -> [None]. De-duplicated, order-preserving."""
    verb = _LARAVEL_VERB_FUNCS.get(func)
    if verb is not None:
        return [verb]
    if func == _LARAVEL_ANY_FUNC:
        return [None]
    # match: pull the verb string literals out of the first (array) positional arg.
    seen: list[str | None] = []
    for _, sym in _STRING_LITERAL.findall(_first_arg(arglist)):
        v = sym.upper()
        if v not in seen:
            seen.append(v)
    return seen or [None]


def detect_routes(calls: list[dict]) -> list[dict]:
    """Recover Laravel-declared Endpoints from a canonical CpgCall stream.

    calls: canonical CpgCall dicts (post-adapter form), each with `method_full_name` (the resolved
           facade method, e.g. 'Illuminate.Support.Facades.Route.post'), `code` (the `Route::<verb>(…)`
           source), and `handler_full_name` (the resolved controller action the route dispatches to).
    returns: one endpoint dict {channel_id, http_method, route, handler_full_name} per (method, route)
             a Laravel `Route` call declares. channel_id == "<METHOD> <route>" for a verb-bearing call
             (the HTTP correlation key, Doc 21 §7), or the route alone for a method-less wildcard.
             Non-route calls yield nothing.
    """
    endpoints: list[dict] = []
    for call in calls:
        receiver, func = _split(call.get("method_full_name", ""))
        if not _is_laravel_route(receiver, func):
            continue
        arglist = _arglist(call.get("code", ""))
        if arglist is None:
            continue
        route = _recover_route(func, arglist)
        if route is None:
            continue
        for method in _recover_methods(func, arglist):
            channel_id = f"{method} {route}" if method is not None else route
            endpoints.append({
                "channel_id": channel_id,
                "http_method": method,
                "route": route,
                "handler_full_name": call.get("handler_full_name"),
            })
    return endpoints
