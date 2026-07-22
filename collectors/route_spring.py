"""
Doc 21 §7-8 L4 — Spring MVC route detector (route.spring unit).

`detect_routes` recognises Spring MVC request-mapping annotations in the canonical CpgCall
stream and recovers, for each one, the service-side Endpoint it declares: the route path plus
the HTTP method(s) the annotation names. It is the service-SIDE counterpart to the per-protocol
xsvc client detectors — where those recover the channel_id an outbound CpgCall *targets*, this
recovers the channel_id an inbound route *exposes*, plus the handler the request routes to.

It is a pure detector — it returns inert endpoint dicts and writes NOTHING. The graph write is
the correlator's job (`collectors/correlate.py::correlate_routes` emits the ROUTES_TO edge through
`framework.py`, normalize-before-write). Keeping detection separate from emission is what lets ONE
correlator stitch every framework's routes with no per-framework write logic (I4 / CLAUDE.md §4).

Spring dispatch shape (org.springframework.web.bind.annotation.* annotations on a @Controller
handler method; the Java adapter normalises each annotation to a CpgCall whose method_full_name
is the annotation's FQN and whose code is the annotation source):

    @PostMapping("/charge")                                   # verb shortcut (verb == annotation)
    @GetMapping(value = "/charge")                            # value= alias for the route
    @RequestMapping(path = "/charge", method = RequestMethod.POST)   # general form; verb via method=
    @RequestMapping("/charge")                               # general form, no method -> answers all verbs

Like Flask/FastAPI and unlike Django, the dedicated @{Get,Post,Put,Delete,Patch}Mapping annotation
NAMES the verb in the annotation itself, so a Spring endpoint carries BOTH a route and an
http_method, and the gate asserts both. `@RequestMapping` is the general form (Spring's analogue of
Flask's `route`): it names its verb(s) via the `method = RequestMethod.X` attribute and, when that
attribute is absent, matches EVERY HTTP method — so with no `method=` we leave http_method None
(route-only, exactly like a Django function view), never a guessed verb. A `method = {…}` set with
several verbs registers ONE handler for several methods; each (method, route) pair is a distinct
cross-service channel, so we emit one endpoint per method.

The recovered channel_id is the correlation key a cross-service CpgCall matches against via
CALLS_ENDPOINT (Doc 21 §7). For a verb-bearing route that key is method+route — the G-XSVC-HTTP
contract matches a client call on the same method AND route — so channel_id is `"<METHOD> <route>"`,
matching the Flask/FastAPI siblings' HTTP key; for the method-less @RequestMapping it is the route
alone (the Django route-only key). It is RECOVERED from the annotation's own source, never invented.

Both polarities (§1.4): a Spring mapping annotation -> exactly one endpoint per method at its route;
any non-route call (a logger call, a business call — present in every service) -> none. Matching the
RESOLVED annotation namespace (org.springframework.web.bind.annotation) rather than the bare short
name is what keeps a same-named symbol from any other package silent, so the detector can never fire
on the non-route call.
"""
from __future__ import annotations

import re

# The Spring MVC mapping annotations live in this package. Matching the RESOLVED annotation FQN
# (post-adapter) rather than the bare `@PostMapping` token is what keeps a same-named annotation
# from any other library out of the route stream — the module-namespace discrimination the
# Django/Flask/FastAPI siblings use.
_SPRING_ANNOTATION_MODULE = "org.springframework.web.bind.annotation"

# The dedicated verb shortcuts: each annotation names its HTTP method in the annotation itself.
_SPRING_VERB_ANNOTATIONS = {
    "GetMapping": "GET",
    "PostMapping": "POST",
    "PutMapping": "PUT",
    "DeleteMapping": "DELETE",
    "PatchMapping": "PATCH",
}
# The general form: names its verb(s) via a `method = RequestMethod.X` attribute; with none, it
# answers every HTTP method (http_method left None — route-only, like a Django view).
_SPRING_GENERAL_ANNOTATION = "RequestMapping"
_SPRING_ROUTE_ANNOTATIONS = frozenset(_SPRING_VERB_ANNOTATIONS) | {_SPRING_GENERAL_ANNOTATION}

# A double-quoted Java string literal (routes are always string literals in an annotation). Capturing
# with position lets us tell a POSITIONAL route (the @PostMapping("/charge") shorthand) from a NAMED
# attribute value, so a produces=/consumes= string is never mistaken for the route.
_STRING_LITERAL = re.compile(r'"([^"]*)"')
# A trailing identifier — the attribute name immediately before a `name = "..."` assignment.
_TRAILING_IDENT = re.compile(r"([A-Za-z_]\w*)\s*$")
# The verb(s) named by a `method = RequestMethod.POST` / `method = {RequestMethod.GET, ...}` attribute.
_REQUEST_METHOD = re.compile(r"RequestMethod\.([A-Za-z_]+)")

# The annotation attributes that carry the route path. `value` is @RequestMapping's default attribute
# (so the shorthand @PostMapping("/charge") == value="/charge") and `path` is its documented alias.
_ROUTE_ATTRS = ("value", "path")


def _split(method_full_name: str) -> tuple[str, str]:
    """Split a resolved annotation FQN into (module, short_name) — e.g.
    'org.springframework.web.bind.annotation.PostMapping' -> (module, 'PostMapping')."""
    module, _, short = method_full_name.rpartition(".")
    return module, short


def _is_spring_mapping(module: str, short: str) -> bool:
    """True iff a resolved symbol is a Spring MVC mapping annotation: the short name is a mapping
    annotation AND the module is org.springframework.web.bind.annotation. Requiring BOTH keeps a
    same-named annotation from any other package (or a non-route call like logging.Logger.info)
    silent — the module-namespace discrimination the sibling detectors use."""
    if short not in _SPRING_ROUTE_ANNOTATIONS:
        return False
    return module == _SPRING_ANNOTATION_MODULE or module.startswith(_SPRING_ANNOTATION_MODULE + ".")


def _recover_route(code: str) -> str | None:
    """Recover the route path from an annotation's attribute list. A positional string literal (the
    @PostMapping("/charge") shorthand) IS the route; a named string is the route only when its
    attribute is `value` or `path` — so a produces=/consumes= string is skipped rather than mistaken
    for the route. Returns None when no route literal is present (e.g. a class-level @RequestMapping
    with only produces=): no literal means no channel_id to correlate on, so we emit no endpoint."""
    if not code:
        return None
    open_paren = code.find("(")
    if open_paren == -1:
        return None  # a bare @PostMapping with no attributes declares no route of its own.
    body = code[open_paren + 1:]
    for m in _STRING_LITERAL.finditer(body):
        before = body[:m.start()].rstrip()
        # Positional value: the string is the first thing inside `(`, or an element of a `{…}`
        # value array, or after a top-level comma -> it is the route (the shorthand form).
        if not before or before[-1] in "(,{":
            return m.group(1)
        # Named attribute `ident = "..."`: it is the route only when the attribute is value/path.
        if before.endswith("="):
            ident = _TRAILING_IDENT.search(before[:-1])
            if ident and ident.group(1) in _ROUTE_ATTRS:
                return m.group(1)
    return None


def _recover_methods(short: str, code: str) -> list[str | None]:
    """Recover the HTTP verb(s) this annotation answers. A verb shortcut (@PostMapping) names its
    method in the annotation name; @RequestMapping reads its `method = RequestMethod.X` attribute(s)
    and, when that attribute is absent, answers every verb -> [None] (route-only, http_method None).
    De-duplicated, order-preserving."""
    verb = _SPRING_VERB_ANNOTATIONS.get(short)
    if verb is not None:
        return [verb]
    seen: list[str | None] = []
    for name in _REQUEST_METHOD.findall(code or ""):
        v = name.upper()
        if v and v not in seen:
            seen.append(v)
    return seen or [None]


def detect_routes(calls: list[dict]) -> list[dict]:
    """Recover Spring-declared Endpoints from a canonical CpgCall stream.

    calls: canonical CpgCall dicts (post-adapter form), each with `method_full_name` (the resolved
           annotation FQN), `code` (the annotation source), and `handler_full_name`.
    returns: one endpoint dict {channel_id, http_method, route, handler_full_name} per (method, route)
             a Spring mapping annotation declares. channel_id == "<METHOD> <route>" for a verb-bearing
             annotation (the HTTP correlation key, Doc 21 §7), or the route alone for a method-less
             @RequestMapping. Non-route calls yield nothing.
    """
    endpoints: list[dict] = []
    for call in calls:
        module, short = _split(call.get("method_full_name", ""))
        if not _is_spring_mapping(module, short):
            continue
        code = call.get("code", "")
        route = _recover_route(code)
        if route is None:
            continue
        for method in _recover_methods(short, code):
            channel_id = f"{method} {route}" if method is not None else route
            endpoints.append({
                "channel_id": channel_id,
                "http_method": method,
                "route": route,
                "handler_full_name": call.get("handler_full_name"),
            })
    return endpoints
