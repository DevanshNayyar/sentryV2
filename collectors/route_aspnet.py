"""
Doc 21 §7-8 L4 — ASP.NET Core route detector (route.aspnet unit).

`detect_routes` recognises ASP.NET Core MVC/Web-API routing *attributes* in the canonical CpgCall
stream and recovers, for each one, the service-side Endpoint it declares: the route template plus
the HTTP method(s) the attribute names. It is the service-SIDE counterpart to the per-protocol xsvc
client detectors — where those recover the channel_id an outbound CpgCall *targets*, this recovers
the channel_id an inbound route *exposes*, plus the handler the request routes to.

It is a pure detector — it returns inert endpoint dicts and writes NOTHING. The graph write is the
correlator's job (`collectors/correlate.py::correlate_routes` emits the ROUTES_TO edge through
`framework.py`, normalize-before-write). Keeping detection separate from emission is what lets ONE
correlator stitch every framework's routes with no per-framework write logic (I4 / CLAUDE.md §4).

ASP.NET dispatch shape (Microsoft.AspNetCore.Mvc.* attributes on a controller action method; the C#
adapter normalises each attribute to a CpgCall whose method_full_name is the attribute TYPE's FQN
and whose code is the attribute source. C# resolves `[HttpPost]` to the CLR type `HttpPostAttribute`,
so the resolved short name carries the conventional `Attribute` suffix):

    [HttpPost("/charge")]                     # verb attribute (verb == attribute name)
    [HttpGet("{id}")]                         # the other HTTP verb attributes, identical shape
    [HttpGet(Name = "GetTodo")]               # named property only, NO route template -> route-only, skipped
    [Route("api/[controller]")]               # general form; names a template but NO verb

Like Spring's @RequestMapping and unlike the verb shortcuts, `[Route(...)]` is the general form
(ASP.NET's route-only attribute): it names a template but NOT a verb, so with `[Route]` we leave
http_method None (route-only, exactly like a Django function view), never a guessed verb. The
verb attributes (`[HttpGet]`…`[HttpOptions]`) NAME the verb in the attribute itself, so those
endpoints carry BOTH a route and an http_method, and the gate asserts both.

The route template is the FIRST positional string argument of the attribute; ASP.NET named
properties (`Name = "…"`, `Order = …`) follow it and are NOT the template — so a `Name = "…"` string
is skipped rather than mistaken for the route (mirroring Spring's value/path vs produces/consumes
discrimination). When no positional template literal is present (a bare `[HttpPost]`, or only a
`Name =` property), there is no channel_id to correlate on, so we emit no endpoint rather than a
guessed one.

The recovered channel_id is the correlation key a cross-service CpgCall matches against via
CALLS_ENDPOINT (Doc 21 §7). For a verb-bearing route that key is method+route — the G-XSVC-HTTP
contract matches a client call on the same method AND route — so channel_id is `"<METHOD> <route>"`,
matching the Spring/Flask/FastAPI siblings' HTTP key; for the verb-less `[Route(...)]` it is the
route alone (the Django route-only key). It is RECOVERED from the attribute's own source, never
invented.

Both polarities (§1.4): an ASP.NET routing attribute -> exactly one endpoint per verb at its
template; any non-route call (a logger call, a business call — present in every service) -> none.
Matching the RESOLVED attribute namespace (Microsoft.AspNetCore.Mvc) rather than the bare short name
is what keeps a same-named attribute from any other package silent, so the detector can never fire
on the non-route call.

Scope (CLAUDE.md §9 — prove narrow first): this handles ASP.NET attribute routing (`[HttpVerb(...)]`
+ `[Route(...)]`), which is what the gate exercises. Minimal-API endpoint registration
(`app.MapGet("/charge", handler)` — the verb is in a method call, not an attribute) and conventional
routing (`MapControllerRoute` in Startup) are different shapes and are left to future units rather
than guessed here.
"""
from __future__ import annotations

import re

# The ASP.NET Core MVC routing attributes live in this namespace. Matching the RESOLVED attribute
# type namespace (post-adapter) rather than the bare `[HttpPost]` token is what keeps a same-named
# attribute from any other library out of the route stream — the module-namespace discrimination the
# Spring/Django/Flask siblings use.
_ASPNET_ATTRIBUTE_MODULE = "Microsoft.AspNetCore.Mvc"

# The dedicated verb attributes: each attribute names its HTTP method in the attribute name itself.
_ASPNET_VERB_ATTRIBUTES = {
    "HttpGet": "GET",
    "HttpPost": "POST",
    "HttpPut": "PUT",
    "HttpDelete": "DELETE",
    "HttpPatch": "PATCH",
    "HttpHead": "HEAD",
    "HttpOptions": "OPTIONS",
}
# The general form: `[Route("…")]` names a template but no verb; it answers whatever verb attributes
# sit alongside it (or every verb) — so http_method is left None (route-only, like a Django view).
_ASPNET_ROUTE_ATTRIBUTE = "Route"
_ASPNET_ROUTE_ATTRIBUTES = frozenset(_ASPNET_VERB_ATTRIBUTES) | {_ASPNET_ROUTE_ATTRIBUTE}

# C# resolves `[HttpPost]` to the CLR type `HttpPostAttribute`; the source may also write the suffix
# explicitly (`[HttpPostAttribute]`). Both name the same type, so we strip a trailing `Attribute`
# before matching to canonicalise the resolved short name.
_ATTRIBUTE_SUFFIX = "Attribute"

# A double-quoted C# string literal (route templates are always string literals in an attribute).
_STRING_LITERAL = re.compile(r'"([^"]*)"')


def _split(method_full_name: str) -> tuple[str, str]:
    """Split a resolved attribute-type FQN into (module, short_name) — e.g.
    'Microsoft.AspNetCore.Mvc.HttpPostAttribute' -> (module, 'HttpPostAttribute')."""
    module, _, short = method_full_name.rpartition(".")
    return module, short


def _canonical_attr(short: str) -> str:
    """Drop the conventional CLR `Attribute` suffix so 'HttpPostAttribute' and 'HttpPost' both key on
    'HttpPost'."""
    if short.endswith(_ATTRIBUTE_SUFFIX) and short != _ATTRIBUTE_SUFFIX:
        return short[: -len(_ATTRIBUTE_SUFFIX)]
    return short


def _is_aspnet_route(module: str, short: str) -> bool:
    """True iff a resolved symbol is an ASP.NET routing attribute: the (suffix-stripped) short name is
    a routing attribute AND the module is Microsoft.AspNetCore.Mvc. Requiring BOTH keeps a same-named
    attribute from any other package (or a non-route call like logging.Logger.info) silent — the
    module-namespace discrimination the sibling detectors use."""
    if _canonical_attr(short) not in _ASPNET_ROUTE_ATTRIBUTES:
        return False
    return module == _ASPNET_ATTRIBUTE_MODULE or module.startswith(_ASPNET_ATTRIBUTE_MODULE + ".")


def _recover_route(code: str) -> str | None:
    """Recover the route template from an attribute's argument list: the FIRST positional string
    literal. ASP.NET named properties (`Name = "…"`) follow the positional template and are NOT the
    route, so a named string is skipped rather than mistaken for it. Returns None when no positional
    template literal is present (a bare `[HttpPost]`, or only a `Name =` property): no literal means
    no channel_id to correlate on, so we emit no endpoint."""
    if not code:
        return None
    open_paren = code.find("(")
    if open_paren == -1:
        return None  # a bare [HttpPost] with no arguments declares no route of its own.
    body = code[open_paren + 1:]
    for m in _STRING_LITERAL.finditer(body):
        before = body[: m.start()].rstrip()
        # Positional: the string is the first thing inside `(` or the first thing after a top-level
        # comma -> it is the route template (the `[HttpPost("/charge")]` shorthand).
        if not before or before[-1] in "(,":
            return m.group(1)
        # Named property `Ident = "…"` (e.g. Name = "GetTodo"): not the route template, skip.
    return None


def _recover_method(short: str) -> str | None:
    """The HTTP verb this attribute answers. A verb attribute (`[HttpPost]`) names its method in the
    attribute name; the general `[Route(...)]` names no verb -> None (route-only, http_method None)."""
    return _ASPNET_VERB_ATTRIBUTES.get(_canonical_attr(short))


def detect_routes(calls: list[dict]) -> list[dict]:
    """Recover ASP.NET-declared Endpoints from a canonical CpgCall stream.

    calls: canonical CpgCall dicts (post-adapter form), each with `method_full_name` (the resolved
           attribute-type FQN), `code` (the attribute source), and `handler_full_name`.
    returns: one endpoint dict {channel_id, http_method, route, handler_full_name} per routing
             attribute. channel_id == "<METHOD> <route>" for a verb attribute (the HTTP correlation
             key, Doc 21 §7), or the route alone for a verb-less `[Route(...)]`. Non-route calls
             yield nothing.
    """
    endpoints: list[dict] = []
    for call in calls:
        module, short = _split(call.get("method_full_name", ""))
        if not _is_aspnet_route(module, short):
            continue
        route = _recover_route(call.get("code", ""))
        if route is None:
            continue
        method = _recover_method(short)
        channel_id = f"{method} {route}" if method is not None else route
        endpoints.append({
            "channel_id": channel_id,
            "http_method": method,
            "route": route,
            "handler_full_name": call.get("handler_full_name"),
        })
    return endpoints
