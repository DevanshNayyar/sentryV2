"""
Doc 21 §7-8 L4 — Rails route detector (route.rails unit).

`detect_routes` recognises Rails routing-DSL registrations (the `config/routes.rb`
`Rails.application.routes.draw do … end` block) in the canonical CpgCall stream and recovers,
for each one, the service-side Endpoint it declares: the route path plus the HTTP method the
verb call names. It is the service-SIDE counterpart to the per-protocol xsvc client detectors —
where those recover the channel_id an outbound CpgCall *targets*, this recovers the channel_id an
inbound route *exposes*, plus the handler the request routes to.

It is a pure detector — it returns inert endpoint dicts and writes NOTHING. The graph write is
the correlator's job (`collectors/correlate.py::correlate_routes` emits the ROUTES_TO edge through
`framework.py`, normalize-before-write). Keeping detection separate from emission is what lets ONE
correlator stitch every framework's routes with no per-framework write logic (I4 / CLAUDE.md §4).

Rails dispatch shape (the routing DSL runs against ActionDispatch::Routing::Mapper; the Ruby
adapter normalises `::` to `.`, so a verb call resolves to `ActionDispatch.Routing.Mapper.post`
with the DSL source as its code):

    post '/charge', to: 'billing#charge'          # verb method (verb == short name), handler via to:
    get '/charge' => 'billing#charge'             # hash-rocket handler shorthand, same route shape
    match '/charge', to: 'billing#charge', via: [:get, :post]   # general form; verb(s) via via:
    root 'welcome#index'                          # the site root -> GET / (no route literal of its own)

Like Flask/FastAPI/Spring and unlike Django — whose function views dispatch the verb *inside* the
view, so a Django endpoint carries a route but NO method — a Rails verb call NAMES the verb in its
short name. So a Rails endpoint carries BOTH a route and an http_method, and the gate asserts both.
`match` is the general form (Rails's analogue of Spring's @RequestMapping): it names its verb(s) via
the `via:` option and, when `via:` is absent or `via: :all`, answers EVERY HTTP method — so we leave
http_method None (route-only, exactly like a Django view), never a guessed verb. A `via: [:get, :post]`
list registers ONE handler for several methods; each (method, route) pair is a distinct cross-service
channel, so we emit one endpoint per method.

The recovered channel_id is the correlation key a cross-service CpgCall matches against via
CALLS_ENDPOINT (Doc 21 §7). For a verb-bearing route that key is method+route — the G-XSVC-HTTP
contract matches a client call on the same method AND route — so channel_id is `"<METHOD> <route>"`,
matching the Flask/FastAPI/Spring siblings' HTTP key; for the method-less `match` it is the route
alone (the Django route-only key). It is RECOVERED from the DSL call's own source, never invented.

The `root` footgun: `root 'welcome#index'` / `root to: 'welcome#index'` declares the site root, which
is always `GET /` — its ONE string literal is the *handler*, not a route path. Recovering "the first
string literal" here would mistake the handler for the route, so `root` is handled specially (route
`/`, method GET), exactly as Express's `app.get(name)` settings-getter is special-cased in its sibling.

Both polarities (§1.4): a Rails routing-DSL registration -> exactly one endpoint per method at its
route; any non-route call (a logger call, a business call — present in every service) -> none.
Matching the RESOLVED receiver namespace (ActionDispatch.Routing.Mapper) rather than the bare short
name `post`/`get` is what keeps a same-named method on any other object (a Struct's `.get`, an HTTP
client's `.post`) out of the route stream — the module-namespace discrimination the sibling detectors
use — so the detector can never fire on the non-route call.

Scope (CLAUDE.md §9 — prove narrow first): this handles the explicit verb calls (get/post/put/patch/
delete), the `match … via:` general form, and `root`, which are what a routes.rb overwhelmingly is.
The RESTful `resources :photos` collection macro (a symbol arg that EXPANDS to seven derived routes
whose paths Rails synthesises from the resource name) and nested `namespace`/`scope`/`resources` path
prefixes (the route literal is assembled across enclosing block frames, needing cross-node recovery)
are different shapes and are left to future units rather than guessed here.
"""
from __future__ import annotations

import re

# The Rails routing DSL runs against ActionDispatch::Routing::Mapper (adapter normalises `::`->`.`).
# Matching the RESOLVED receiver namespace (post-adapter) rather than the bare `post`/`get` token is
# what keeps a same-named method on any other object out of the route stream — the module-namespace
# discrimination the Django/Flask/FastAPI/Spring siblings use. The verb helpers live on the mapper's
# HttpHelpers mixin and match/root on its Base mixin, so we match the namespace by prefix.
_RAILS_ROUTING_NAMESPACE = "ActionDispatch.Routing.Mapper"

# The explicit HTTP verb methods: each names its verb in the short name itself.
_RAILS_VERB_FUNCS = {
    "get": "GET",
    "post": "POST",
    "put": "PUT",
    "patch": "PATCH",
    "delete": "DELETE",
}
# The general form: names its verb(s) via a `via:` option; with none (or `via: :all`) it answers every
# HTTP method (http_method left None — route-only, like a Django view).
_RAILS_MATCH_FUNC = "match"
# The site root: always GET / — its lone string literal is the handler, not a route (see docstring).
_RAILS_ROOT_FUNC = "root"
_RAILS_ROUTE_FUNCS = frozenset(_RAILS_VERB_FUNCS) | {_RAILS_MATCH_FUNC, _RAILS_ROOT_FUNC}

# First string literal in a DSL fragment — the route path is the verb call's first positional arg.
# Tolerates either Ruby quote style; `.*?` is non-greedy so it stops at the closing quote of the
# FIRST literal (the route), not a later one such as the to:'billing#charge' handler string.
_FIRST_STRING_LITERAL = re.compile(r"""(['"])(.*?)\1""")
# The verb symbol(s) named by a `via: :post` / `via: [:get, :post]` option — Ruby symbols `:verb`.
_VIA_OPTION = re.compile(r"via:\s*(\[[^\]]*\]|:[A-Za-z_]\w*)")
_SYMBOL = re.compile(r":([A-Za-z_]\w*)")


def _split(method_full_name: str) -> tuple[str, str]:
    """Split a resolved full name into (receiver_namespace, short_func) — e.g.
    'ActionDispatch.Routing.Mapper.post' -> ('ActionDispatch.Routing.Mapper', 'post')."""
    receiver, _, func = method_full_name.rpartition(".")
    return receiver, func


def _is_rails_route(receiver: str, func: str) -> bool:
    """True iff a resolved call is a Rails routing-DSL registration: the short name is a route
    registrar AND the receiver resolves into the ActionDispatch::Routing::Mapper namespace. Requiring
    BOTH keeps a same-named method on any other object (an HTTP client's `.post`, a hash's `.delete`)
    or a non-route call (logging.Logger.info) silent — the module-namespace discrimination the sibling
    detectors use."""
    if func not in _RAILS_ROUTE_FUNCS:
        return False
    return receiver == _RAILS_ROUTING_NAMESPACE or receiver.startswith(_RAILS_ROUTING_NAMESPACE + ".")


def _arglist(code: str) -> str:
    """The argument-list body after the DSL method name (everything past the first space or `(`).
    Rails routes are written paren-less (`post '/charge', to: '…'`) but the paren form is legal too;
    slicing past whichever opener appears first reads both. Route/verb recovery both read from here."""
    open_paren = code.find("(")
    open_space = code.find(" ")
    starts = [i for i in (open_paren, open_space) if i != -1]
    return code[min(starts) + 1:] if starts else ""


def _recover_route(func: str, code: str) -> str | None:
    """Recover the route path. `root` is always `/` (its lone literal is the handler, not a route).
    Every other registrar's route is the first string literal of its argument list; returns None when
    that arg is not a literal (route built from a variable / a bare `resources :photos` symbol) — no
    literal means no channel_id to correlate on, so we emit no endpoint rather than a guessed one."""
    if func == _RAILS_ROOT_FUNC:
        return "/"
    m = _FIRST_STRING_LITERAL.search(_arglist(code))
    return m.group(2) if m else None


def _recover_methods(func: str, code: str) -> list[str | None]:
    """Recover the HTTP verb(s) this registration answers. A verb call (post/get/…) names its method
    in the short name; `root` is GET; `match` reads its `via:` symbol(s), and with none — or `via: :all`
    — answers every verb -> [None] (route-only, http_method None). De-duplicated, order-preserving."""
    verb = _RAILS_VERB_FUNCS.get(func)
    if verb is not None:
        return [verb]
    if func == _RAILS_ROOT_FUNC:
        return ["GET"]
    # match: pull the symbols out of the via: option.
    seen: list[str | None] = []
    for group in _VIA_OPTION.findall(code or ""):
        for sym in _SYMBOL.findall(group):
            v = sym.upper()
            if v == "ALL":          # `via: :all` matches every verb -> route-only
                return [None]
            if v not in seen:
                seen.append(v)
    return seen or [None]


def detect_routes(calls: list[dict]) -> list[dict]:
    """Recover Rails-declared Endpoints from a canonical CpgCall stream.

    calls: canonical CpgCall dicts (post-adapter form), each with `method_full_name` (the resolved
           DSL method, e.g. 'ActionDispatch.Routing.Mapper.post'), `code` (the routes.rb DSL source),
           and `handler_full_name` (the resolved 'controller#action' the route dispatches to).
    returns: one endpoint dict {channel_id, http_method, route, handler_full_name} per (method, route)
             a Rails routing-DSL call declares. channel_id == "<METHOD> <route>" for a verb-bearing
             call (the HTTP correlation key, Doc 21 §7), or the route alone for a method-less `match`.
             Non-route calls yield nothing.
    """
    endpoints: list[dict] = []
    for call in calls:
        receiver, func = _split(call.get("method_full_name", ""))
        if not _is_rails_route(receiver, func):
            continue
        code = call.get("code", "")
        route = _recover_route(func, code)
        if route is None:
            continue
        for method in _recover_methods(func, code):
            channel_id = f"{method} {route}" if method is not None else route
            endpoints.append({
                "channel_id": channel_id,
                "http_method": method,
                "route": route,
                "handler_full_name": call.get("handler_full_name"),
            })
    return endpoints
